"""Render results/*.json into results/LEADERBOARD.md."""
from __future__ import annotations

import glob
import json
import os

HEADER = """# Leaderboard (pre-release v0 seed data)

**Not a valid benchmark yet.** These numbers come from the v0 seed set: a few hundred items, most spam
written synthetically by the maintainers, most ham from 2015-2017 Civil Comments. Style differences between
the two sources make spam easier to spot than it is in real comment sections. Use them to check the harness,
not to choose a model.

Headline metric: false-positive rate on ham (lower is better). Sorted by that, then F1. Hard negatives are
hand-written ham that looks spam-adjacent (genuine recommendations, author self-links, disclosed affiliations).
`mock` is a coin-flip sanity check; it should land near chance.

"""


def _f(x, pct=False, d=3):
    if x is None:
        return "n/a"
    return f"{x * 100:.1f}%" if pct else f"{x:.{d}f}"


def write_leaderboard(results_dir: str) -> str:
    rows = []
    for p in sorted(glob.glob(os.path.join(results_dir, "*.json"))):
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        if "metrics" in r:
            rows.append(r)
    rows.sort(key=lambda r: (r["split"], r["metrics"]["fpr_ham"] if r["metrics"]["fpr_ham"] is not None else 9, -(r["metrics"]["f1"] or 0)))
    lines = [HEADER, "| Run | Kind | Model | Split | n (spam/ham) | FPR on ham | FPR on hard-negative ham | Precision | Recall | F1 | Errors | p50 ms | $ / 1k comments |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        m, u = r["metrics"], r["usage"]
        hn = m.get("fpr_ham_hard_negatives")
        hn_s = "n/a" if not hn else f"{_f(hn['fpr'], True)} (n={hn['n']})"
        cost = u["usd_per_1k_comments"]
        cost_s = "n/a" if cost is None else ("$0 (offline)" if cost == 0 else f"${cost:.4f}")
        if r["run_id"] == "mock":
            cost_s += " (fake)"
        lines.append(f"| {r['run_id']} | {r['kind']} | `{r['model']}` | {r['split']}{' (trained on dev)' if r.get('trained_on') else ''} | {m['n']} ({m['n_spam']}/{m['n_ham']}) | "
                     f"{_f(m['fpr_ham'], True)} | {hn_s} | {_f(m['precision'])} | {_f(m['recall'])} | {_f(m['f1'])} | {u['errors']} | {_f(u['latency_ms_p50'], d=1)} | {cost_s} |")
    lines += ["", "## Recall by spam category", ""]
    cats = sorted({c for r in rows for c in r["metrics"]["per_category_recall"]})
    if cats:
        lines.append("| Run | Split | " + " | ".join(cats) + " |")
        lines.append("|---|---|" + "---|" * len(cats))
        for r in rows:
            pc = r["metrics"]["per_category_recall"]
            lines.append(f"| {r['run_id']} | {r['split']} | " + " | ".join(
                f"{_f(pc[c]['recall'], True)} (n={pc[c]['n']})" if c in pc else "" for c in cats) + " |")
    out = os.path.join(results_dir, "LEADERBOARD.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out
