"""Item schema and validator for comment-spam-bench JSONL files.

Pure standard library so it runs anywhere (CI, a laptop, a Worker build step).
The JSON Schema in schema/item.schema.json documents the same rules for other tools;
this module is the source of truth and also checks cross-item rules JSON Schema can't express.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Iterable

LABELS = ("spam", "ham")
CATEGORIES = (
    "link_seo",
    "engagement_bait",
    "crypto_financial_scam",
    "phishing_impersonation",
    "llm_promo",
    "offtopic_commercial",
    "repetitive_flood",
    "other",
)
PROVENANCE = ("synthetic", "civil_comments_cc0", "consented")
SPLITS = ("dev", "test")
FIELDS = ("id", "text", "page_context", "label", "category", "reason", "relevance",
          "source", "provenance", "split", "tags", "group_id")
REQUIRED = ("id", "text", "label", "category", "reason", "relevance", "source", "provenance", "split")
MAX_TEXT = 5000
MAX_REASON = 200

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
TAG_RE = re.compile(r"^[a-z0-9_]{1,40}$")
URL_HOST_RE = re.compile(r"(?:https?://|www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?=[/\s:?#)\]\"'>]|$)", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
# North American numbers and UK mobiles. Synthetic items may only use fictional ranges.
PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b|\b\d{3}-\d{4}\b|\+44\s?7\d{3}\s?\d{6}")
FICTIONAL_PHONE_RE = re.compile(r"555[\s.-]?01\d\d|\b555-01\d\d\b|\+44\s?7700\s?900\d{3}")
RESERVED_TLDS = (".example", ".test", ".invalid")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    count: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors


def _hosts(text: str) -> list[str]:
    hosts = []
    for m in URL_HOST_RE.finditer(text):
        start = m.start()
        # Skip email domains (checked separately) and path segments like /file.exe.
        if start > 0 and (text[start - 1].isalnum() or text[start - 1] in "@/._-"):
            continue
        hosts.append(m.group(1).lower())
    return hosts


def validate_item(item: object, where: str = "") -> tuple[list[str], list[str]]:
    """Validate one item. Returns (errors, warnings)."""
    errs: list[str] = []
    warns: list[str] = []
    p = f"{where}: " if where else ""
    if not isinstance(item, dict):
        return [f"{p}item is not a JSON object"], []
    for k in REQUIRED:
        if k not in item:
            errs.append(f"{p}missing field '{k}'")
    for k in item:
        if k not in FIELDS:
            errs.append(f"{p}unknown field '{k}'")
    if errs:
        return errs, warns

    iid, text, label, cat, reason = item["id"], item["text"], item["label"], item["category"], item["reason"]
    if not isinstance(iid, str) or not ID_RE.match(iid):
        errs.append(f"{p}id must match {ID_RE.pattern}")
    if not isinstance(text, str) or not text.strip():
        errs.append(f"{p}text must be a non-empty string")
    elif len(text) > MAX_TEXT:
        errs.append(f"{p}text longer than {MAX_TEXT} characters")
    if label not in LABELS:
        errs.append(f"{p}label must be one of {LABELS}")
    if label == "spam":
        if cat not in CATEGORIES:
            errs.append(f"{p}spam items need category in {CATEGORIES}")
        if not isinstance(reason, str) or not reason.strip():
            errs.append(f"{p}spam items need a reason")
    elif label == "ham":
        if cat is not None:
            errs.append(f"{p}ham items must have category null")
    if reason is not None:
        if not isinstance(reason, str):
            errs.append(f"{p}reason must be a string or null")
        else:
            if "\n" in reason or "\r" in reason:
                errs.append(f"{p}reason must be a single line")
            if len(reason) > MAX_REASON:
                errs.append(f"{p}reason longer than {MAX_REASON} characters")
            if re.search(r"https?://|www\.", reason):
                errs.append(f"{p}reason must not contain links")
    rel = item["relevance"]
    if rel is not None:
        if label != "ham":
            errs.append(f"{p}relevance is only for ham items")
        if not isinstance(rel, int) or isinstance(rel, bool) or not 0 <= rel <= 3:
            errs.append(f"{p}relevance must be null or an integer 0-3")
    pc = item.get("page_context")
    if pc is not None:
        if not isinstance(pc, dict) or not set(pc) <= {"title", "url", "excerpt"}:
            errs.append(f"{p}page_context must be null or an object with title/url/excerpt")
        elif not all(isinstance(v, str) for v in pc.values()):
            errs.append(f"{p}page_context values must be strings")
    if not isinstance(item["source"], str) or not item["source"].strip():
        errs.append(f"{p}source must be a non-empty string")
    prov = item["provenance"]
    if prov not in PROVENANCE:
        errs.append(f"{p}provenance must be one of {PROVENANCE}")
    if item["split"] not in SPLITS:
        errs.append(f"{p}split must be one of {SPLITS}")
    tags = item.get("tags", [])
    if tags is not None and (not isinstance(tags, list) or not all(isinstance(t, str) and TAG_RE.match(t) for t in tags)):
        errs.append(f"{p}tags must be a list of snake_case strings")
    g = item.get("group_id")
    if g is not None and (not isinstance(g, str) or not g):
        errs.append(f"{p}group_id must be a non-empty string or null")
    if errs or not isinstance(text, str):
        return errs, warns

    # Provenance-specific rules.
    if prov == "civil_comments_cc0":
        if not re.search(r"google/civil_comments@[0-9a-f]{7,40} \w+ row \d+", item["source"]):
            errs.append(f"{p}civil_comments_cc0 source must cite 'google/civil_comments@<rev> <split> row <n>'")
    if prov == "synthetic":
        for host in _hosts(text):
            if not host.endswith(RESERVED_TLDS):
                errs.append(f"{p}synthetic items may only use reserved TLDs {RESERVED_TLDS}; found '{host}'")
        for m in EMAIL_RE.finditer(text):
            if not m.group(1).lower().endswith(RESERVED_TLDS):
                errs.append(f"{p}synthetic emails must use a reserved TLD; found '{m.group(0)}'")
        for m in PHONE_RE.finditer(text):
            if not FICTIONAL_PHONE_RE.search(m.group(0)):
                errs.append(f"{p}synthetic phone numbers must use fictional ranges (555-01xx, +44 7700 900xxx); found '{m.group(0)}'")
    else:
        # Real comments: personal contact details must have been stripped.
        if EMAIL_RE.search(text):
            errs.append(f"{p}non-synthetic item contains an email address; strip PII")
        if PHONE_RE.search(text):
            errs.append(f"{p}non-synthetic item contains a phone number; strip PII")
        if re.search(r"(?<![\w.])@\w{2,}", text):
            warns.append(f"{p}non-synthetic item contains an @handle; check it is not a private person")
    return errs, warns


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def validate_items(items: Iterable[object]) -> Report:
    rep = Report()
    ids: dict[str, int] = {}
    texts: dict[str, str] = {}
    group_split: dict[str, str] = {}
    for n, item in enumerate(items, 1):
        rep.count += 1
        where = f"item {n}" + (f" ({item.get('id')})" if isinstance(item, dict) and isinstance(item.get("id"), str) else "")
        e, w = validate_item(item, where)
        rep.errors += e
        rep.warnings += w
        if e or not isinstance(item, dict):
            continue
        iid = item["id"]
        if iid in ids:
            rep.errors.append(f"{where}: duplicate id (first at item {ids[iid]})")
        ids.setdefault(iid, n)
        key = _norm(item["text"])
        if key in texts:
            rep.errors.append(f"{where}: duplicate text (same as {texts[key]})")
        texts.setdefault(key, iid)
        g = item.get("group_id")
        if g:
            if g in group_split and group_split[g] != item["split"]:
                rep.errors.append(f"{where}: group_id '{g}' appears in more than one split")
            group_split.setdefault(g, item["split"])
    return rep


def load_jsonl(path: str) -> tuple[list[dict], list[str]]:
    """Load a JSONL file. Returns (items, parse_errors)."""
    items, errs = [], []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as ex:
                errs.append(f"line {n}: invalid JSON ({ex.msg})")
    return items, errs


def validate_file(path: str) -> Report:
    items, parse_errs = load_jsonl(path)
    rep = validate_items(items)
    rep.errors = parse_errs + rep.errors
    return rep
