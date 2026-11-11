"""Render results/*.json into results/LEADERBOARD.md."""
from __future__ import annotations

import glob
import json
import os

HEADER = """# Leaderboard (pre-release v0 seed data)

**Not a valid benchmark yet.** These numbers come from the v0 seed set: 357 items, most spam written
synthetically by the maintainers, most ham from 2015-2017 Civil Comments. Style differences between the two
sources make spam easier to spot than it is in real comment sections. Use them to check the harness and
compare prompts, not to choose a model.

Columns:
- **FPR real ham**: share of real reader comments (Civil Comments) flagged as spam. Headline metric, lower is better.
- **FPR tricky ham**: share of hand-written hard negatives (genuine recommendations, author self-links,
  disclosed affiliations, citations) flagged as spam.
- **P / R / F1** count errors as ham (fail-open, as Discuss deploys it). **Err** is the share of calls that
  returned no usable answer (truncated or unparseable output, or a failed request); **F1 answered** scores
  only the items that got an answer. A model with a high Err cannot hide behind either view.
- **Prompt** is the prompt version in `prompts/`; **max tok / reasoning** the request settings.
- **$ / 1k** is the measured cost per 1,000 comments (OpenRouter-reported where available).
- `mock` is a coin-flip sanity check; it should land near chance.

"""

COLS = ("| Run | Model | Prompt | max tok / reasoning | n (spam/ham) | FPR real ham | FPR tricky ham | P | R | F1 | Err | F1 answered | in tok | $ / 1k |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def _f(x, pct=False, d=3):
    if x is None:
        return "n/a"
    return f"{x * 100:.1f}%" if pct else f"{x:.{d}f}"


def _fpr(entry) -> str:
    if not entry:
        return "n/a"
    return f"{_f(entry['fpr'], True)} (n={entry['n']})"


def _settings(r) -> str:
    if r.get("kind") != "llm":
        return "-"
    reas = r.get("reasoning")
    if reas is None:
        rs = "default"
    elif reas.get("enabled") is False:
        rs = "off"
    elif "effort" in reas:
        rs = f"effort {reas['effort']}"
    else:
        rs = json.dumps(reas)
    return f"{r.get('max_tokens', 'n/a')} / {rs}"


def _row(r) -> str:
    m, u = r["metrics"], r["usage"]
    cost = u["usd_per_1k_comments"]
    cost_s = "n/a" if cost is None else ("$0 (offline)" if cost == 0 else f"${cost:.4f}")
    if r["run_id"] == "mock":
        cost_s += " (fake)"
    real = m.get("fpr_ham_real") or (m.get("fpr_ham_by_provenance") or {}).get("civil_comments_cc0")
    ans = (m.get("answered") or {}).get("f1")
    err = m.get("error_rate", u.get("error_rate"))
    trained = " (trained on dev)" if r.get("trained_on") else ""
    return (f"| {r['run_id']}{trained} | `{r['model']}` | {r.get('prompt_version') or '-'} | {_settings(r)} | "
            f"{m['n']} ({m['n_spam']}/{m['n_ham']}) | {_fpr(real)} | {_fpr(m.get('fpr_ham_hard_negatives'))} | "
            f"{_f(m['precision'])} | {_f(m['recall'])} | {_f(m['f1'])} | {_f(err, True)} | {_f(ans)} | "
            f"{u.get('mean_input_tokens', 0):.0f} | {cost_s} |")


def _sort_key(r):
    m = r["metrics"]
    return (m["fpr_ham"] if m["fpr_ham"] is not None else 9, -(m["f1"] or 0))


def write_leaderboard(results_dir: str) -> str:
    rows = []
    for p in sorted(glob.glob(os.path.join(results_dir, "*.json"))):
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        if "metrics" in r:
            rows.append(r)
    lines = [HEADER]
    sections = [
        ("all", "All 357 items", "Prompt v1. Haiku 5.5 and gpt-oss-20b were rerun with max_tokens raised and "
                "reasoning off/minimal; the other OpenRouter models are the first run (max_tokens 200, which did not "
                "truncate them; ministral's 2 errors were truncations). Superseded runs are in `results/superseded/`."),
        ("dev", "Prompt iteration (dev split, 214 items)", "Prompts were changed only after looking at dev results."),
        ("test", "Test split (143 items)", "Final prompt candidates (v1 baseline, v3, v4) were chosen on dev and run on "
                 "test once. Baselines `rules*`, `mock`, `bow-logreg` for reference."),
    ]
    for split, title, note in sections:
        sel = [r for r in rows if r["split"] == split]
        if not sel:
            continue
        if split in ("dev", "test"):
            sel.sort(key=lambda r: (r["kind"] != "llm", r["run_id"], r.get("prompt_version") or ""))
        else:
            sel.sort(key=_sort_key)
        lines += [f"## {title}", "", note, "", *COLS]
        lines += [_row(r) for r in sel]
        lines.append("")
    lines += ["## Recall by spam category", ""]
    cats = sorted({c for r in rows for c in r["metrics"]["per_category_recall"]})
    if cats:
        lines.append("| Run | Split | Prompt | " + " | ".join(cats) + " |")
        lines.append("|---|---|---|" + "---|" * len(cats))
        for r in sorted(rows, key=lambda r: (r["split"], r["run_id"], r.get("prompt_version") or "")):
            pc = r["metrics"]["per_category_recall"]
            lines.append(f"| {r['run_id']} | {r['split']} | {r.get('prompt_version') or '-'} | " + " | ".join(
                f"{_f(pc[c]['recall'], True)} (n={pc[c]['n']})" if c in pc else "" for c in cats) + " |")
    out = os.path.join(results_dir, "LEADERBOARD.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out
