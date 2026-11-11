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



def _host(r) -> str:
    return r.get("pinned_provider") or (r.get("price") or {}).get("pinned_provider") or "?"


def _hit(usage) -> str:
    c = (usage or {}).get("cache") or {}
    req, tok = c.get("request_hit_rate"), c.get("token_hit_rate")
    if req is None and tok is None:
        return "n/a"
    def pct(x):
        return "n/a" if x is None else f"{x * 100:.1f}%"
    return f"{pct(req)} req / {pct(tok)} tok"


def _money(x) -> str:
    return "n/a" if x is None else f"${x:.4f}"


def _list_price_1k(r) -> float | None:
    """Uncached list price from measured tokens and the pinned host's input/output rates."""
    u, p = r.get("usage") or {}, r.get("price") or {}
    if "input" not in p or u.get("mean_input_tokens") is None:
        return None
    return (u["mean_input_tokens"] * p["input"] + u["mean_output_tokens"] * p["output"]) / 1e6 * 1000


def _caching_section(rows: list[dict]) -> list[str]:
    """Cached vs uncached on the same run id, prompt, and split."""
    pairs: dict[tuple, dict] = {}
    for r in rows:
        if r.get("kind") != "llm":
            continue
        key = (r["run_id"], r.get("prompt_version") or "", r["split"])
        pairs.setdefault(key, {})[bool(r.get("cache"))] = r
    keys = [k for k, v in pairs.items() if True in v]
    if not keys:
        return []
    keys.sort(key=lambda k: (k[2], k[0], k[1]))
    lines = [
        "## Prompt caching",
        "",
        "Cached vs uncached on the same host, model, prompt, and split (test, 143 items). "
        "**Measured** columns are OpenRouter `usage.cost`. **List-price uncached** is mean "
        "input/output tokens times the pinned host's advertised rates, and is list-price-derived — "
        "not a second billed run. Implicit-cache hosts often return `cached_tokens` even without "
        "`--cache`, so the no-flag measured cost is not always a true uncached baseline. "
        "Anthropic uses an explicit `cache_control` breakpoint on the static system prompt; other "
        "hosts on this table cache implicitly when they cache at all. `--cache` sends a stable "
        "`session_id` and warms the cache with one request before the rest. F1 should match the "
        "same-host no-flag run of the same prompt.",
        "",
        "| Run | Host | Prompt | Prompt tok (min–mean) | List-price uncached $ / 1k | Measured no-flag $ / 1k | Measured --cache $ / 1k | Saving vs list price | --cache hit rate | No-flag F1 | --cache F1 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key in keys:
        bucket = pairs[key]
        cached = bucket[True]
        uncached = bucket.get(False)
        run_id, prompt, split = key
        if split != "test":
            continue
        host = _host(cached)
        u = cached["usage"]
        mean_in, preds = u.get("mean_input_tokens"), cached.get("predictions") or []
        mins = [int(p.get("input_tokens") or 0) for p in preds]
        if mean_in:
            ptok_s = f"{min(mins)}–{mean_in:.0f}" if mins else f"{mean_in:.0f}"
        else:
            ptok_s = "n/a"
        list_1k = _list_price_1k(cached)
        c_cost = u.get("usd_per_1k_comments")
        if list_1k and c_cost is not None and list_1k > 0:
            pct = (1 - c_cost / list_1k) * 100
            saving = "0.0%" if abs(pct) < 0.05 else f"{pct:.1f}%"
        else:
            saving = "n/a"
        if uncached:
            u_cost_s = _money(uncached["usage"].get("usd_per_1k_comments"))
            u_hit = _hit(uncached["usage"])
            if u_hit != "n/a":
                u_cost_s = f"{u_cost_s} ({u_hit})"
            u_f1_s = _f(uncached["metrics"].get("f1"))
        else:
            u_cost_s, u_f1_s = "n/a", "n/a"
        lines.append(
            f"| {run_id} | `{host}` | {prompt} | {ptok_s} | {_money(list_1k)} | {u_cost_s} | "
            f"{_money(c_cost)} | {saving} | {_hit(u)} | {u_f1_s} | {_f(cached['metrics'].get('f1'))} |"
        )
    lines += [
        "",
        "Notes from the 2026-11-11 measurement (test split):",
        "",
        "- Every v3/v4 prompt was above the stated cache minimums (Haiku 5.5 needs 512 tokens; "
        "the shortest full prompt here was 1,272 tokens). Nothing was padded.",
        "- **Haiku 5.5 / Anthropic** (explicit `cache_control` on the system prompt): every cached "
        "request read 1,799 system-prompt tokens. The `--cache` run had a warm cache from a probe "
        "that used the same `session_id`, so this billed total has no cache-write (1.25x) line. A "
        "cold start would add one write of those 1,799 tokens, about $0.0002, or roughly $0.001 "
        "per 1k comments amortized over 143 items (list-price-derived). F1 was unchanged.",
        "- **Gemma 4 26B / Cloudflare** (Discuss production host): implicit cache in 1,280-token "
        "blocks, but only about 70% of requests hit, with misses after the warm-up as well as at "
        "the start. A 2-request probe showed no hits; the 143-item run is the measurement that "
        "counts. `--cache` did not reliably beat a no-flag run that also got incidental hits. F1 "
        "was unchanged (1.000 on this seed set).",
        "- **Llama 3.1 8B / Groq**: implicit cache in 1,024-token blocks (one request hit 512), "
        "about 92–94% request hits. Groq's caching docs mention Kimi K2; Llama cached in this run. "
        "The earlier no-flag run did not record `cached_tokens`, but its measured cost is already "
        "close to the `--cache` cost and well below list price, so it was probably already hitting "
        "the cache. F1 was unchanged.",
        "- **gpt-oss-20b / Parasail fp4**: implicit cache covered about 99% of prompt tokens on "
        "every `--cache` request, and the no-flag run was already at 100% request hits (the cache "
        "was warm from probes). A 2-request Groq probe of the same model returned no cache hits; "
        "that was not a full run. F1 was unchanged versus the same Parasail no-flag run. "
        "(Parasail v4 F1 differs from the older DeepInfra bf16 pin; that is a host/precision "
        "difference, not a caching effect.)",
        "- **Nemotron 3.5 Lightning / DeepInfra bf16** lists an `input_cache_read` price but "
        "returned 0 cached tokens on all 143 `--cache` items. A 2-request Fireworks probe also "
        "did not cache. Measured cost matches list price. v4 F1 was unchanged; v3 differed on "
        "one comment (`syn-repetitive-flood-004`, spam to ham) with no cache hits — ordinary "
        "model variation, not a caching effect.",
        "",
    ]
    return lines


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
        sel = [r for r in rows if r["split"] == split and not r.get("cache")]
        if not sel:
            continue
        if split in ("dev", "test"):
            sel.sort(key=lambda r: (r["kind"] != "llm", r["run_id"], r.get("prompt_version") or ""))
        else:
            sel.sort(key=_sort_key)
        lines += [f"## {title}", "", note, "", *COLS]
        lines += [_row(r) for r in sel]
        lines.append("")
    lines += _caching_section(rows)
    lines += ["## Recall by spam category", ""]
    cats = sorted({c for r in rows for c in r["metrics"]["per_category_recall"]})
    if cats:
        lines.append("| Run | Split | Prompt | " + " | ".join(cats) + " |")
        lines.append("|---|---|---|" + "---|" * len(cats))
        for r in sorted((r for r in rows if not r.get("cache")),
                        key=lambda r: (r["split"], r["run_id"], r.get("prompt_version") or "")):
            pc = r["metrics"]["per_category_recall"]
            lines.append(f"| {r['run_id']} | {r['split']} | {r.get('prompt_version') or '-'} | " + " | ".join(
                f"{_f(pc[c]['recall'], True)} (n={pc[c]['n']})" if c in pc else "" for c in cats) + " |")
    out = os.path.join(results_dir, "LEADERBOARD.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out
