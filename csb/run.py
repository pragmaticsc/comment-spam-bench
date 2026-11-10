"""Eval harness CLI.

    python -m csb.run --provider rules --provider mock            # offline, free
    python -m csb.run --provider haiku-5.5 --allow-paid --limit 20 # real API call, costs money

Trained providers (bow-logreg, embed-*) fit on dev and are scored on test only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

from . import __version__
from .leaderboard import write_leaderboard
from .metrics import classification, judge_reasons, reason_format_checks, usage
from .prompt import PROMPT_VERSION
from .providers import ROOT, OFFLINE, MissingKey, Provider, load_models, make_provider
from .schema import load_jsonl, validate_items

DEFAULT_DATA = os.path.join(ROOT, "data", "v0", "seed.jsonl")
DEFAULT_OUT = os.path.join(ROOT, "results")


def load_prices() -> dict:
    with open(os.path.join(ROOT, "config", "prices.json"), encoding="utf-8") as f:
        return json.load(f)


def evaluate(provider: Provider, run_id: str, items: list[dict], split: str, price: dict | None,
             dataset: str = "", limit: int | None = None) -> dict:
    if provider.needs_training:
        if split == "all":
            raise ValueError("trained providers are fit on dev; evaluate them on --split test")
        provider.fit([i for i in items if i["split"] == "dev"])
    gold = [i for i in items if split == "all" or i["split"] == split]
    if limit:
        gold = gold[:limit]
    preds = [provider.predict(i) for i in gold]
    return {
        "run_id": run_id,
        "provider": provider.name,
        "kind": provider.kind,
        "model": provider.model,
        "split": split,
        "dataset": dataset,
        "prompt_version": PROMPT_VERSION if provider.kind == "llm" else None,
        "harness_version": __version__,
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "trained_on": "dev" if provider.needs_training else None,
        "limit": limit,
        "metrics": classification(gold, preds),
        "usage": usage(preds, price),
        "price": price,
        "reasons": {"format": reason_format_checks(gold, preds), "judge": judge_reasons(gold, preds)},
        "predictions": [{"id": g["id"], **p} for g, p in zip(gold, preds)],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="csb.run")
    ap.add_argument("--provider", action="append", required=True, help="run id: rules, mock, bow-logreg, or a key in config/models.json")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--allow-paid", action="store_true", help="required for any provider that calls a paid API")
    a = ap.parse_args(argv)

    items, parse_errs = load_jsonl(a.data)
    rep = validate_items(items)
    if parse_errs or not rep.ok:
        print("dataset failed validation; run scripts/validate.py", file=sys.stderr)
        return 2
    prices = load_prices()["prices"]
    models = load_models()
    os.makedirs(a.out, exist_ok=True)
    for run_id in a.provider:
        paid = run_id not in OFFLINE
        if paid and not a.allow_paid:
            print(f"{run_id}: calls a paid API; pass --allow-paid to run it", file=sys.stderr)
            return 3
        if paid:
            missing = [e for e in models.get(run_id, {}).get("env", []) if not os.environ.get(e)]
            if missing:
                print(f"{run_id}: missing env {', '.join(missing)}", file=sys.stderr)
                return 4
        prov = make_provider(run_id)
        split = "test" if prov.needs_training and a.split == "all" else a.split
        try:
            res = evaluate(prov, run_id, items, split, prices.get(run_id), dataset=os.path.relpath(a.data, ROOT), limit=a.limit)
        except MissingKey as ex:
            print(f"{run_id}: {ex}", file=sys.stderr)
            return 4
        path = os.path.join(a.out, f"{run_id}__{split}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, ensure_ascii=False)
            f.write("\n")
        m = res["metrics"]
        fmt = lambda x: "n/a" if x is None else f"{x:.3f}"
        print(f"{run_id} [{split}] n={m['n']} P={fmt(m['precision'])} R={fmt(m['recall'])} F1={fmt(m['f1'])} FPR(ham)={fmt(m['fpr_ham'])} -> {os.path.relpath(path, ROOT)}")
    write_leaderboard(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
