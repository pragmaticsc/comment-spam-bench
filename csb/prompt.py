"""Versioned prompts. Each version is a system prompt in prompts/<version>.txt.

Every LLM provider gets the same prompt for a given version, and every result file records the version.
To try a new prompt: add prompts/vN.txt, run it on the dev split only, and keep the test split for the
final comparison (see README "Prompt iteration").

`{categories}` in a prompt file is replaced by the category list. The user message format is shared by
all versions: the comment is passed as a JSON string so it cannot close a delimiter or fake a section.
"""
from __future__ import annotations

import functools
import json
import os
import re

from .schema import CATEGORIES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPTS_DIR = os.path.join(ROOT, "prompts")
DEFAULT_PROMPT = "v1"
PROMPT_VERSION = DEFAULT_PROMPT  # back-compat alias; v1 is the original "v0.1" prompt, byte for byte
REASON_MAX_CHARS = 280


def available_prompts() -> list[str]:
    names = [f[:-4] for f in os.listdir(PROMPTS_DIR) if re.fullmatch(r"v\d+\.txt", f)]
    return sorted(names, key=lambda n: int(n[1:]))


@functools.lru_cache(maxsize=None)
def system_prompt(version: str = DEFAULT_PROMPT) -> str:
    if not re.fullmatch(r"v\d+", version or ""):
        raise KeyError(f"bad prompt version {version!r}")
    path = os.path.join(PROMPTS_DIR, f"{version}.txt")
    if not os.path.exists(path):
        raise KeyError(f"unknown prompt version {version!r}. Known: {available_prompts()}")
    with open(path, encoding="utf-8") as f:
        text = f.read().rstrip("\n")
    return text.replace("{categories}", ", ".join(CATEGORIES))


SYSTEM_PROMPT = system_prompt(DEFAULT_PROMPT)


def user_message(text: str, page_context: dict | None = None) -> str:
    # JSON-encoding means the comment cannot close a delimiter or fake a new section.
    ctx = json.dumps(page_context or {}, ensure_ascii=False)
    return f"Page context (untrusted, JSON): {ctx}\nReader comment (untrusted, JSON string): {json.dumps(text, ensure_ascii=False)}"


class ParseError(ValueError):
    pass


def parse_output(raw: str) -> dict:
    """Parse and validate model output. Raises ParseError.

    Required: label. Optional: category, reason, score (0-100 spam likelihood; prompts v2+ ask for it).
    """
    body = (raw or "").strip()
    body = re.sub(r"^```(?:json)?\s*", "", body, flags=re.I)
    body = re.sub(r"\s*```$", "", body)
    obj = None
    try:
        obj = json.loads(body)
    except json.JSONDecodeError as ex:
        first_err = ex.msg
        # Prose before/after the object, a second object, or braces in an explanation (e.g. quoted
        # spintax "{Great|Awesome}"): take the first decodable object that has a "label".
        dec = json.JSONDecoder()
        for m in re.finditer(r"\{", body):
            try:
                cand, _ = dec.raw_decode(body, m.start())
            except json.JSONDecodeError:
                continue
            if isinstance(cand, dict) and "label" in cand:
                obj = cand
                break
        if obj is None:
            if "{" not in body:
                raise ParseError("no JSON object in output") from None
            raise ParseError(f"invalid JSON: {first_err}") from None
    if not isinstance(obj, dict):
        raise ParseError("output is not an object")
    label = str(obj.get("label", "")).strip().lower()
    if label not in ("spam", "ham"):
        raise ParseError("label must be spam or ham")
    cat = obj.get("category")
    if label == "spam":
        cat = cat if cat in CATEGORIES else "other"
    else:
        cat = None
    reason = obj.get("reason")
    reason = re.sub(r"\s+", " ", reason).strip()[:REASON_MAX_CHARS] if isinstance(reason, str) and reason.strip() else None
    score = obj.get("score")
    try:
        score = None if score is None or isinstance(score, bool) else max(0, min(100, int(round(float(score)))))
    except (TypeError, ValueError):
        score = None
    return {"label": label, "category": cat, "reason": reason, "score": score}
