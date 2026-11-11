"""Recompute metrics and usage for existing result files from their stored predictions.

    python scripts/rescore.py results/*.json

Use after a metrics change so old runs get the new fields without calling any API again.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from csb.leaderboard import write_leaderboard  # noqa: E402
from csb.metrics import classification, reason_format_checks, usage  # noqa: E402
from csb.schema import load_jsonl  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rescore(path: str, gold_by_id: dict) -> None:
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    preds = r.get("predictions") or []
    gold = [gold_by_id[p["id"]] for p in preds]
    plist = [{k: v for k, v in p.items() if k != "id"} for p in preds]
    r["metrics"] = classification(gold, plist)
    r["usage"] = usage(plist, r.get("price"))
    r.setdefault("reasons", {})["format"] = reason_format_checks(gold, plist)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main(paths: list[str]) -> int:
    items, _ = load_jsonl(os.path.join(ROOT, "data", "v0", "seed.jsonl"))
    by_id = {i["id"]: i for i in items}
    dirs = set()
    for p in paths:
        if os.path.basename(p) == "LEADERBOARD.md":
            continue
        rescore(p, by_id)
        dirs.add(os.path.dirname(p))
    for d in dirs:
        if os.path.basename(d) == "results":
            write_leaderboard(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
