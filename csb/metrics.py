"""Metrics. The headline number is the false-positive rate on ham: a spam filter that hides real
readers' comments does more damage to a comment section than one that lets some spam through."""
from __future__ import annotations

import re
from collections import defaultdict

from .schema import CATEGORIES


def _div(a: float, b: float) -> float | None:
    return a / b if b else None


def percentile(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def classification(gold: list[dict], preds: list[dict]) -> dict:
    """Scores with errors counted as ham (fail-open, as deployed), plus the error rate and the same
    core scores on answered items only, so a model that errors a lot can't hide behind either view."""
    assert len(gold) == len(preds)
    rec = _classification(gold, preds)
    answered = [(g, p) for g, p in zip(gold, preds) if not p.get("error")]
    n_err = len(gold) - len(answered)
    rec["n_errors"] = n_err
    rec["error_rate"] = _div(n_err, len(gold))
    ag = [g for g, _ in answered]
    ap = [p for _, p in answered]
    sub = _classification(ag, ap)
    rec["answered"] = {k: sub[k] for k in ("n", "n_spam", "n_ham", "tp", "fp", "fn", "tn", "precision",
                                             "recall", "f1", "fpr_ham", "fpr_ham_real", "fpr_ham_hard_negatives")}
    return rec


def _classification(gold: list[dict], preds: list[dict]) -> dict:
    tp = fp = fn = tn = 0
    cat_total: dict[str, int] = defaultdict(int)
    cat_hit: dict[str, int] = defaultdict(int)
    cat_correct = 0
    for g, p in zip(gold, preds):
        gs, ps = g["label"] == "spam", p["label"] == "spam"
        if gs and ps:
            tp += 1
            if p.get("category") == g["category"]:
                cat_correct += 1
        elif ps:
            fp += 1
        elif gs:
            fn += 1
        else:
            tn += 1
        if gs:
            cat_total[g["category"]] += 1
            cat_hit[g["category"]] += int(ps)
    precision, recall = _div(tp, tp + fp), _div(tp, tp + fn)
    f1 = _div(2 * precision * recall, precision + recall) if precision is not None and recall is not None else None
    return {
        "n": len(gold), "n_spam": tp + fn, "n_ham": tn + fp,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall, "f1": f1,
        "fpr_ham": _div(fp, fp + tn),
        "accuracy": _div(tp + tn, len(gold)),
        "per_category_recall": {c: {"n": cat_total[c], "recall": _div(cat_hit[c], cat_total[c])} for c in CATEGORIES if cat_total[c]},
        "category_accuracy_on_tp": _div(cat_correct, tp),
        "fpr_ham_by_provenance": _fpr_by(gold, preds, lambda g: g.get("provenance", "unknown")),
        "fpr_ham_hard_negatives": _fpr_by(gold, preds, lambda g: "hard_negative" if "hard_negative" in (g.get("tags") or []) else None).get("hard_negative"),
        # Real reader comments (Civil Comments), excluding the hand-written tricky hard negatives.
        "fpr_ham_real": _fpr_by(gold, preds, lambda g: "real" if g.get("provenance") == "civil_comments_cc0" and "hard_negative" not in (g.get("tags") or []) else None).get("real"),
    }


def _fpr_by(gold, preds, key) -> dict:
    tot: dict = defaultdict(int)
    fp: dict = defaultdict(int)
    for g, p in zip(gold, preds):
        if g["label"] != "ham":
            continue
        k = key(g)
        if k is None:
            continue
        tot[k] += 1
        fp[k] += int(p["label"] == "spam")
    return {k: {"n": tot[k], "fpr": _div(fp[k], tot[k])} for k in sorted(tot)}


def usage(preds: list[dict], price: dict | None) -> dict:
    n = len(preds)
    inp = [p.get("input_tokens", 0) for p in preds]
    out = [p.get("output_tokens", 0) for p in preds]
    lat = [p.get("latency_ms", 0.0) for p in preds if not p.get("error")]
    errors = sum(1 for p in preds if p.get("error"))
    truncated = sum(1 for p in preds if (p.get("error") or "").startswith("truncated") or p.get("finish_reason") in ("length", "max_tokens"))
    reasoning = [int(p.get("reasoning_tokens") or 0) for p in preds]
    mean_in, mean_out = _div(sum(inp), n) or 0.0, _div(sum(out), n) or 0.0
    total = 0.0
    reported = 0
    computed = 0
    for p in preds:
        if p.get("cost_usd") is not None:
            total += float(p["cost_usd"])
            reported += 1
        elif price is not None:
            total += (p.get("input_tokens", 0) * price["input"] + p.get("output_tokens", 0) * price["output"]) / 1e6
            computed += 1
        else:
            computed += 1  # counted as $0
    if reported:
        basis = "reported_or_config" if computed and price is not None else "openrouter_usage"
        cost = (total / n) * 1000 if n else None
    elif price is not None:
        basis = "config_price"
        cost = (mean_in * price["input"] + mean_out * price["output"]) / 1e6 * 1000
    else:
        basis, cost, total = None, None, None
    cached = [int(p.get("cached_tokens") or 0) for p in preds]
    writes = [int(p.get("cache_write_tokens") or 0) for p in preds]
    cache = {
        "cached_tokens_total": sum(cached), "cache_write_tokens_total": sum(writes),
        "prompt_tokens_total": sum(inp),
        "requests_with_cache_hit": sum(1 for c in cached if c > 0),
        "request_hit_rate": _div(sum(1 for c in cached if c > 0), n),
        "token_hit_rate": _div(sum(cached), sum(inp)),
    }
    return {
        "cache": cache,
        "errors": errors, "error_rate": _div(errors, n), "truncated": truncated,
        "mean_reasoning_tokens": _div(sum(reasoning), n) or 0.0,
        "mean_input_tokens": mean_in, "mean_output_tokens": mean_out,
        "latency_ms_p50": percentile(lat, 0.5), "latency_ms_p95": percentile(lat, 0.95),
        "usd_per_1k_comments": cost,
        "usd_total": total,
        "cost_basis": basis,
    }


def reason_format_checks(gold: list[dict], preds: list[dict]) -> dict:
    """Mechanical checks on reasons for true positives: present, one line, <= 25 words, no links.
    These say nothing about whether a reason is *right*; see judge_reasons for that."""
    checked = ok = 0
    for g, p in zip(gold, preds):
        if g["label"] == "spam" and p["label"] == "spam":
            checked += 1
            r = p.get("reason")
            if r and "\n" not in r and len(r.split()) <= 25 and not re.search(r"https?://|www\.", r):
                ok += 1
    return {"checked": checked, "pass_rate": _div(ok, checked)}


REASON_RUBRIC = """Score the model's reason against the gold reason for a comment both agree is spam.
2 = names the same core signal a moderator would act on (e.g. off-topic link drop, wallet phishing).
1 = plausible but generic or partly wrong ("contains a link", wrong category of scam).
0 = missing, wrong, or would mislead a moderator.
Return JSON {"score": 0|1|2, "why": "<one sentence>"}."""


def judge_reasons(gold: list[dict], preds: list[dict], judge=None) -> dict:
    """Stub. Reason quality needs a judge (an LLM with REASON_RUBRIC, or human raters).
    No judge is wired up in v0, so this returns status 'not_run' rather than a made-up score."""
    if judge is None:
        return {"status": "not_run", "rubric": "csb.metrics.REASON_RUBRIC"}
    scores = []
    for g, p in zip(gold, preds):
        if g["label"] == "spam" and p["label"] == "spam":
            scores.append(int(judge(g["text"], g["reason"], p.get("reason"))))
    return {"status": "ok", "n": len(scores), "mean_score_0_2": _div(sum(scores), len(scores))}
