"""Eval harness CLI.

    python -m csb.run --provider rules --provider mock            # offline, free
    python -m csb.run --provider haiku-5.5 --allow-paid --limit 20 # real API call, costs money
    python -m csb.run --suite openrouter --allow-paid --split all --max-spend 2
    python -m csb.run --provider or-gemma-4-26b --prompt v3 --split dev --allow-paid  # prompt iteration
    python -m csb.run --provider or-haiku-5.5 --prompt v4 --split test --allow-paid --cache --max-spend 1.5


LLM results are written to results/<run>__<split>__<prompt>.json; baselines to results/<run>__<split>.json.

Trained providers (bow-logreg, embed-*) fit on dev and are scored on test only.
Paid OpenRouter runs resume completed items, retry 429s, and abort if estimated spend exceeds --max-spend.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from . import __version__
from .leaderboard import write_leaderboard
from .metrics import classification, judge_reasons, reason_format_checks, usage
from .prompt import DEFAULT_PROMPT, available_prompts
from .providers import (
    ROOT, OFFLINE, FatalProviderError, MissingKey, Provider,
    cost_from_price, load_models, load_openrouter_config, make_provider,
)
from .schema import load_jsonl, validate_items

DEFAULT_DATA = os.path.join(ROOT, "data", "v0", "seed.jsonl")
DEFAULT_OUT = os.path.join(ROOT, "results")
DEFAULT_EST_INPUT = 400
DEFAULT_EST_OUTPUT = 40
# A single comment should cost a fraction of a cent at the suite's prices. If a reported
# cost exceeds this, stop — usage.cost may not be USD, or the model may have run away.
UNUSUAL_ITEM_COST_USD = 0.05


class SpendLimitExceeded(RuntimeError):
    def __init__(self, projected: float, cap: float):
        self.projected = projected
        self.cap = cap
        super().__init__(f"estimated cumulative cost ${projected:.4f} exceeds cap ${cap:.2f}")


class UnusualCostError(RuntimeError):
    pass


def load_prices() -> dict:
    with open(os.path.join(ROOT, "config", "prices.json"), encoding="utf-8") as f:
        data = json.load(f)
    or_cfg = load_openrouter_config()
    for run_id, m in or_cfg["models"].items():
        data["prices"].setdefault(run_id, {
            "input": m["input"],
            "output": m["output"],
            "source": or_cfg["source"],
            "checked": or_cfg["checked"],
            "pinned_provider": m.get("pinned_provider"),
        })
    return data


def pred_cost(pred: dict, price: dict | None) -> float:
    if pred.get("cost_usd") is not None:
        return float(pred["cost_usd"])
    return cost_from_price(pred.get("input_tokens", 0), pred.get("output_tokens", 0), price) or 0.0


class SpendTracker:
    """Thread-safe running spend total. reserve() before a call, settle() after."""

    def __init__(self, cap: float | None, est_in: float = DEFAULT_EST_INPUT, est_out: float = DEFAULT_EST_OUTPUT):
        self.cap = cap
        self.spent = 0.0
        self.reserved = 0.0
        self.lock = threading.Lock()
        self.est_in = float(est_in)
        self.est_out = float(est_out)
        self._in_sum = 0
        self._out_sum = 0
        self._n = 0

    def already(self, amount: float) -> None:
        with self.lock:
            self.spent += amount

    def reserve(self, price: dict | None) -> float:
        est = cost_from_price(int(self.est_in), int(self.est_out), price) or 0.0
        with self.lock:
            projected = self.spent + self.reserved + est
            if self.cap is not None and projected > self.cap:
                raise SpendLimitExceeded(projected, self.cap)
            self.reserved += est
        return est

    def settle(self, reserved: float, actual: float, inp: int, out: int, item_id: str = "") -> None:
        if actual > UNUSUAL_ITEM_COST_USD:
            raise UnusualCostError(
                f"item {item_id} cost ${actual:.4f}, far above the expected per-comment price "
                f"(threshold ${UNUSUAL_ITEM_COST_USD:.2f}). Stopping in case usage.cost is not USD "
                "or the model ran away."
            )
        with self.lock:
            self.reserved = max(0.0, self.reserved - reserved)
            self.spent += actual
            self._n += 1
            self._in_sum += inp
            self._out_sum += out
            if self._n:
                self.est_in = max(1.0, self._in_sum / self._n)
                self.est_out = max(1.0, self._out_sum / self._n)
            projected = self.spent + self.reserved
            if self.cap is not None and projected > self.cap:
                raise SpendLimitExceeded(projected, self.cap)


SETTINGS_KEYS = ("model", "prompt_version", "max_tokens", "reasoning", "cache")


def existing_predictions(path: str | None, expect: dict | None = None) -> dict[str, dict]:
    """Predictions already in a result file. If `expect` is given and the file was produced with
    different settings (model, prompt, max_tokens, reasoning), nothing is reused."""
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if expect:
        stale = {k: (data[k], v) for k, v in expect.items() if k in data and data[k] != v}
        if stale:
            print(f"{os.path.basename(path)}: settings changed {stale}; not resuming", file=sys.stderr)
            return {}
    out: dict[str, dict] = {}
    for p in data.get("predictions") or []:
        iid = p.get("id")
        if (p.get("error") or "").startswith("request_failed"):
            continue  # transport failure (rate limit, outage), not a model answer: retry it
        if iid:
            out[iid] = {k: v for k, v in p.items() if k != "id"}
    return out


def _result_dict(provider, run_id, split, dataset, limit, gold, preds, price, extra=None) -> dict:
    rec = {
        "run_id": run_id,
        "provider": provider.name,
        "kind": provider.kind,
        "model": provider.model,
        "split": split,
        "dataset": dataset,
        "prompt_version": getattr(provider, "prompt_version", None) if provider.kind == "llm" else None,
        "max_tokens": getattr(provider, "max_tokens", None) if provider.kind == "llm" else None,
        "reasoning": getattr(provider, "reasoning", None) if provider.kind == "llm" else None,
        "cache": bool(getattr(provider, "cache", False)) if provider.kind == "llm" else None,
        "pinned_provider": getattr(provider, "pinned_provider", None),
        "harness_version": __version__,
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "trained_on": "dev" if provider.needs_training else None,
        "limit": limit,
        "metrics": classification(gold, preds) if gold else classification([], []),
        "usage": usage(preds, price),
        "price": price,
        "reasons": {"format": reason_format_checks(gold, preds), "judge": judge_reasons(gold, preds)},
        "predictions": [{"id": g["id"], **p} for g, p in zip(gold, preds)],
    }
    if extra:
        rec.update(extra)
    return rec


def _write_result(path: str | None, rec: dict) -> None:
    if not path:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def evaluate(provider: Provider, run_id: str, items: list[dict], split: str, price: dict | None,
             dataset: str = "", limit: int | None = None, concurrency: int = 1,
             spend_tracker: SpendTracker | None = None, resume: bool = False,
             write_path: str | None = None) -> dict:
    if provider.needs_training:
        if split == "all":
            raise ValueError("trained providers are fit on dev; evaluate them on --split test")
        provider.fit([i for i in items if i["split"] == "dev"])
    gold = [i for i in items if split == "all" or i["split"] == split]
    if limit:
        gold = gold[:limit]

    expect = None
    if provider.kind == "llm":
        expect = {"model": provider.model, "prompt_version": getattr(provider, "prompt_version", None),
                  "max_tokens": getattr(provider, "max_tokens", None), "reasoning": getattr(provider, "reasoning", None),
                  "cache": bool(getattr(provider, "cache", False))}
    preds_map: dict[str, dict] = existing_predictions(write_path, expect) if resume else {}
    n_resumed = 0
    for g in gold:
        if g["id"] in preds_map:
            n_resumed += 1
            if spend_tracker:
                spend_tracker.already(pred_cost(preds_map[g["id"]], price))
    todo = [g for g in gold if g["id"] not in preds_map]
    write_lock = threading.Lock()
    aborted = None

    def snapshot(extra=None):
        done_gold = [g for g in gold if g["id"] in preds_map]
        preds = [preds_map[g["id"]] for g in done_gold]
        rec = _result_dict(provider, run_id, split, dataset, limit, done_gold, preds, price, extra=extra)
        rec["n_requested"] = len(gold)
        rec["n_resumed"] = n_resumed
        rec["n_completed"] = len(done_gold)
        return rec

    def record(iid: str, pred: dict) -> None:
        with write_lock:
            preds_map[iid] = pred
            _write_result(write_path, snapshot())

    def run_one(item: dict, reserved: float) -> tuple[str, dict]:
        pred = provider.predict(item)
        if spend_tracker:
            spend_tracker.settle(
                reserved, pred_cost(pred, price),
                int(pred.get("input_tokens") or 0), int(pred.get("output_tokens") or 0),
                item["id"],
            )
        return item["id"], pred

    try:
        if getattr(provider, "cache", False) and todo and concurrency > 1:
            # Warm-up: one request alone so the cache is written before parallel requests read it.
            first = todo.pop(0)
            reserved = spend_tracker.reserve(price) if spend_tracker else 0.0
            iid, pred = run_one(first, reserved)
            record(iid, pred)
        if concurrency <= 1:
            for item in todo:
                reserved = spend_tracker.reserve(price) if spend_tracker else 0.0
                iid, pred = run_one(item, reserved)
                record(iid, pred)
        else:
            pending = iter(todo)
            inflight = {}
            with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
                def submit_next() -> None:
                    nonlocal aborted
                    if aborted is not None:
                        return
                    try:
                        item = next(pending)
                    except StopIteration:
                        return
                    try:
                        reserved = spend_tracker.reserve(price) if spend_tracker else 0.0
                    except SpendLimitExceeded as ex:
                        aborted = ex
                        return
                    inflight[pool.submit(run_one, item, reserved)] = item["id"]

                for _ in range(min(max(1, concurrency), len(todo))):
                    submit_next()
                    if aborted is not None:
                        break
                while inflight:
                    finished, _ = wait(inflight, return_when=FIRST_COMPLETED)
                    for fut in finished:
                        inflight.pop(fut, None)
                        try:
                            iid, pred = fut.result()
                        except (SpendLimitExceeded, UnusualCostError, FatalProviderError) as ex:
                            aborted = ex
                            continue
                        record(iid, pred)
                    if aborted is None:
                        submit_next()
                # inflight drained
    except (SpendLimitExceeded, UnusualCostError, FatalProviderError) as ex:
        aborted = ex

    extra = {"aborted": str(aborted)} if aborted is not None else {"aborted": None}
    rec = snapshot(extra=extra)
    _write_result(write_path, rec)
    if aborted is not None:
        rec["_abort_exc"] = aborted
    return rec


def _print_summary(run_id: str, split: str, res: dict, path: str) -> None:
    m = res["metrics"]
    fmt = lambda x: "n/a" if x is None else f"{x:.3f}"
    pv = f" {res['prompt_version']}" if res.get("prompt_version") else ""
    bits = [f"{run_id}{pv} [{split}] n={m['n']} P={fmt(m['precision'])} R={fmt(m['recall'])} F1={fmt(m['f1'])} FPR(ham)={fmt(m['fpr_ham'])} err={m.get('n_errors', 0)}"]
    u = res["usage"]
    if u.get("usd_total") is not None:
        bits.append(f"spent=${u['usd_total']:.4f} (${u['usd_per_1k_comments']:.4f}/1k)")
    c = u.get("cache") or {}
    if res.get("cache") and c.get("request_hit_rate") is not None:
        bits.append(f"cache_hit={c['request_hit_rate']:.0%} token_hit={c['token_hit_rate'] or 0:.0%}")
    if res.get("aborted"):
        bits.append(f"ABORTED: {res['aborted']}")
    bits.append(f"-> {path}")
    print(" ".join(bits))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="csb.run")
    ap.add_argument("--provider", action="append", default=None,
                    help="run id: rules, mock, bow-logreg, a key in config/models.json, or or-* for OpenRouter")
    ap.add_argument("--suite", choices=["openrouter"], default=None,
                    help="run every model in config/openrouter_models.json (OpenRouter, paid)")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--prompt", action="append", default=None,
                    help=f"prompt version(s) from prompts/ for LLM providers (default {DEFAULT_PROMPT}); repeatable")
    ap.add_argument("--allow-paid", action="store_true", help="required for any provider that calls a paid API")
    ap.add_argument("--concurrency", type=int, default=4,
                    help="max in-flight paid API calls (default 4; offline providers run sequentially)")
    ap.add_argument("--max-spend", type=float, default=2.0,
                    help="abort when estimated cumulative USD cost exceeds this (default 2). 0 disables the cap.")
    ap.add_argument("--cache", action="store_true",
                    help="enable prompt caching: session_id for sticky routing, plus cache_control for models whose "
                         "config has a cache block (Anthropic). Results go to <run>__<split>__<prompt>__cache.json")
    ap.add_argument("--resume", action=argparse.BooleanOptionalAction, default=True,
                    help="skip items already present in the result file (default: on). Use --no-resume to start over.")
    a = ap.parse_args(argv)

    if not a.provider and not a.suite:
        ap.error("pass --provider and/or --suite")
    if a.concurrency < 1:
        ap.error("--concurrency must be >= 1")
    if a.max_spend < 0:
        ap.error("--max-spend must be >= 0")

    run_ids: list[str] = list(a.provider or [])
    if a.suite == "openrouter":
        for rid in load_openrouter_config()["models"]:
            if rid not in run_ids:
                run_ids.append(rid)

    prompts: list[str] = list(a.prompt or [DEFAULT_PROMPT])
    unknown = [pv for pv in prompts if pv not in available_prompts()]
    if unknown:
        ap.error(f"unknown --prompt {unknown}; known: {available_prompts()}")

    items, parse_errs = load_jsonl(a.data)
    rep = validate_items(items)
    if parse_errs or not rep.ok:
        print("dataset failed validation; run scripts/validate.py", file=sys.stderr)
        return 2
    prices = load_prices()["prices"]
    models = load_models()
    os.makedirs(a.out, exist_ok=True)

    # One spend cap covers the whole invocation (all models in the suite).
    paid_any = any(run_id not in OFFLINE for run_id in run_ids)
    cap = None if (not paid_any or a.max_spend == 0) else a.max_spend
    tracker = SpendTracker(cap) if cap is not None else None
    exit_code = 0

    for run_id in run_ids:
        paid = run_id not in OFFLINE
        if paid and not a.allow_paid:
            print(f"{run_id}: calls a paid API; pass --allow-paid to run it", file=sys.stderr)
            return 3
        if paid:
            missing = [e for e in models.get(run_id, {}).get("env", []) if not os.environ.get(e)]
            if missing:
                print(f"{run_id}: missing env {', '.join(missing)}", file=sys.stderr)
                return 4
        for pv in prompts:
            prov = make_provider(run_id, prompt_version=pv, cache=a.cache)
            if prov.kind != "llm" and pv != prompts[0]:
                continue  # baselines ignore the prompt; run them once
            split = "test" if prov.needs_training and a.split == "all" else a.split
            suffix = f"__{pv}" if prov.kind == "llm" else ""
            if prov.kind == "llm" and a.cache:
                suffix += "__cache"
            path = os.path.join(a.out, f"{run_id}__{split}{suffix}.json")
            concurrency = 1 if not paid else a.concurrency
            try:
                res = evaluate(
                    prov, run_id, items, split, prices.get(run_id),
                    dataset=os.path.relpath(a.data, ROOT), limit=a.limit,
                    concurrency=concurrency, spend_tracker=tracker,
                    resume=a.resume, write_path=path,
                )
            except MissingKey as ex:
                print(f"{run_id}: {ex}", file=sys.stderr)
                return 4
            abort_exc = res.pop("_abort_exc", None)
            _print_summary(run_id, split, res, os.path.relpath(path, ROOT))
            if abort_exc is not None:
                print(f"{run_id}: {abort_exc}", file=sys.stderr)
                write_leaderboard(a.out)
                if isinstance(abort_exc, SpendLimitExceeded):
                    return 5
                if isinstance(abort_exc, UnusualCostError):
                    return 6
                return 7

    write_leaderboard(a.out)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
