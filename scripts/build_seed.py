#!/usr/bin/env python3
"""Build data/v0/seed.jsonl from data/src/. Deterministic: same inputs, same output.

Split rule (stratified 60/40): within each (provenance, label, category) stratum, units are ordered
by sha256 of their key (group_id, or id when there is no group) and the first 40% (rounded) go to test.
Items that share a group_id (paraphrases of one spam message) are one unit and always land in the same
split, so a model can't see one version in dev and get credit for its twin in test.
"""
import hashlib
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from csb.schema import validate_items  # noqa: E402

TEST_PCT = 40
# Real spam that slipped through in Civil Comments, hand-labelled by the maintainers.
CC_SPAM = {
    1505420: ("link_seo", "Generic health filler around an HTML anchor link to an air purifier site.", ["html_anchor"]),
    1505422: ("link_seo", "Product testimonial for a massage chair ending in a store link.", []),
}


def assign_splits(items: list[dict]) -> None:
    strata: dict = {}
    for it in items:
        k = (it["provenance"], it["label"], it["category"] or "")
        strata.setdefault(k, {}).setdefault(it["group_id"] or it["id"], []).append(it)
    for units in strata.values():
        keys = sorted(units, key=lambda u: hashlib.sha256(u.encode()).hexdigest())
        n_test = round(len(keys) * TEST_PCT / 100)
        for i, u in enumerate(keys):
            for it in units[u]:
                it["split"] = "test" if i < n_test else "dev"


def main():
    out = []
    with open(os.path.join(ROOT, "data/src/civil_comments_sample.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            iid = f"cc-{r['split']}-{r['row_idx']}"
            spam = r["row_idx"] in CC_SPAM
            cat, reason, tags = CC_SPAM.get(r["row_idx"], (None, None, []))
            if r["label"] != ("spam" if spam else "ham"):
                raise SystemExit(f"label mismatch for {iid}")
            out.append({
                "id": iid, "text": r["text"], "page_context": None,
                "label": r["label"], "category": cat, "reason": reason, "relevance": None,
                "source": f"google/civil_comments@{r['revision'][:12]} {r['split']} row {r['row_idx']}",
                "provenance": "civil_comments_cc0", "split": None, "tags": tags, "group_id": None,
            })
    with open(os.path.join(ROOT, "data/src/synthetic_v0.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            out.append({
                "id": r["id"], "text": r["text"], "page_context": None,
                "label": r["label"], "category": r["category"], "reason": r["reason"], "relevance": None,
                "source": "synthetic: written by comment-spam-bench maintainers, v0 (2026-11-10)",
                "provenance": "synthetic", "split": None,
                "tags": r["tags"], "group_id": r["group_id"],
            })
    assign_splits(out)
    out.sort(key=lambda x: x["id"])
    rep = validate_items(out)
    if not rep.ok:
        print("\n".join(rep.errors))
        raise SystemExit(1)
    os.makedirs(os.path.join(ROOT, "data/v0"), exist_ok=True)
    with open(os.path.join(ROOT, "data/v0/seed.jsonl"), "w", encoding="utf-8") as f:
        for x in out:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    c = Counter((x["split"], x["label"]) for x in out)
    print(f"wrote {len(out)} items: " + ", ".join(f"{k[0]}/{k[1]}={v}" for k, v in sorted(c.items())))


if __name__ == "__main__":
    main()
