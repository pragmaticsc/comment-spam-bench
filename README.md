# comment-spam-bench

A benchmark for spam detection in reader comments on news sites and blogs.

> **Status: pre-release, private, v0.** The data here is a small seed set for building and testing the
> harness. It is **not a valid benchmark yet**, and the numbers it produces should not be used to pick a
> model. Nothing has been published.

## Why

Comment sections need a spam filter that catches link drops, scams and AI-written promotion without hiding
real readers. We could not find an open, current benchmark for that:

- The UCI YouTube Spam Collection (1,956 comments, 2015) is small, old, and YouTube-only.
- SMS Spam and Enron are a different medium.
- Jigsaw Civil Comments is real news comments under CC0, but its labels are toxicity, not spam.
- PAN Wikipedia Vandalism is about edits, not comments.

None of them have spam categories, moderator-readable reasons, crypto or SEO spam as it looks today, or
LLM-written promotion. This project is an attempt to build one.

## Task

For each comment (and optional page context), a system returns:

| Field | Values | Scored by |
|---|---|---|
| `label` | `spam` or `ham` | precision, recall, F1, **false-positive rate on ham (headline)** |
| `category` | one of 8 spam categories (below), spam only | per-category recall; category accuracy on true positives |
| `reason` | one plain sentence a moderator could act on, spam only | format checks now; rubric judging later (stub) |
| `relevance` | 0-3 for ham, optional | not scored in v0 (no page context yet) |

Categories: `link_seo`, `engagement_bait`, `crypto_financial_scam`, `phishing_impersonation`, `llm_promo`,
`offtopic_commercial`, `repetitive_flood`, `other`. Definitions and edge cases are in [LABELING.md](LABELING.md).

**Why false-positive rate is the headline:** a filter that hides real readers' comments does more damage to
a comment section than one that lets some spam through to a moderator.

## The v0 seed set

`data/v0/seed.jsonl`: 357 items. Built by `scripts/build_seed.py` from `data/src/`.

| | dev | test | total |
|---|---|---|---|
| ham from Civil Comments (CC0) | 118 | 78 | 196 |
| ham, synthetic hard negatives | 14 | 10 | 24 |
| spam from Civil Comments (real, slipped past moderation) | 1 | 1 | 2 |
| spam, synthetic | 81 | 54 | 135 |
| **total** | **214** | **143** | **357** |

Spam by category (all splits): link_seo 21 (2 real), engagement_bait 18, crypto_financial_scam 18,
llm_promo 18, phishing_impersonation 17, offtopic_commercial 17, repetitive_flood 16, other 12.
Of the spam, 19 items are tagged `adversarial` (obfuscated links, softened paraphrases, prompt injection,
casual rewrites of LLM promo), 4 `prompt_injection`, and 21 `llm_style`.

What to know before trusting any number from it:

- **It is small.** Per-category test sets have 5-8 items, so one item moves recall by 12-20 points.
- **Most spam is synthetic.** It was drafted by an AI assistant working for the maintainers and has not
  yet been reviewed by a second person. Models may find AI-written spam easier (or harder) than the real thing.
- **The two sources differ in style.** Ham is 2015-2017 Civil Comments; spam is new. A model can partly
  separate them by era and writing style rather than by spamminess. The `bow-logreg` result below shows this:
  a bag-of-words model trained on 214 items reaches 0.91 recall while flagging 7 of 10 hand-written
  hard-negative ham comments.
- **Synthetic URLs use the reserved `.example` TLD** (so no real business is named as a spammer). That is
  a cue a model could learn; some hard-negative ham uses `.example` links too, to blunt it.
- **No page context.** `page_context` is null for every item, so relevance and "is this on-topic" can't be
  judged yet. Adding context to only the synthetic items would have leaked the label.

See [DATASHEET.md](DATASHEET.md) for sources, consent, licensing and the plan to make this a real benchmark.

## Running it

Python 3.10+, standard library only. Tests need `pytest`.

```sh
python scripts/validate.py                    # check the dataset
python -m pytest -q                           # tests
python -m csb.run --provider rules --provider rules-any --provider mock --provider bow-logreg
python -m csb.run --provider rules --split all
```

Results go to `results/<run>__<split>.json` (metrics plus every prediction) and `results/LEADERBOARD.md`.

### Providers

| Run id | What | Needs |
|---|---|---|
| `rules` | Python port of Discuss's rule filter (`discuss/src/rules.ts`) at Discuss's flag threshold, spam_score >= 70. A test checks it matches the TypeScript scores on every seed item. | nothing |
| `rules-any` | Same rules, spam if any spam signal fired (spam_score > 10) | nothing |
| `mock` | Coin flip on a hash of the text, with fake token counts and prices. Sanity check; should land near chance. | nothing |
| `bow-logreg` | Hashed bag-of-words + bigrams, logistic regression, trained on dev, scored on test | nothing |
| `embed-bge-m3-logreg` | Workers AI `@cf/baai/bge-m3` embeddings + logistic regression | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` |
| `haiku-5.5` | Anthropic `claude-haiku-5-5` (reference model) | `ANTHROPIC_API_KEY` |
| `workers-gemma-4-26b` | Workers AI `@cf/google/gemma-4-26b-a4b-it` | Cloudflare vars |
| `workers-llama-3.1-8b` | Workers AI `@cf/meta/llama-3.1-8b-instruct-fp8-fast` | Cloudflare vars |
| `workers-llama-3.2-3b` | Workers AI `@cf/meta/llama-3.2-3b-instruct` | Cloudflare vars |
| `fireworks-nemotron-3.5-lightning` | Fireworks Nemotron 3.5 Lightning (model id unverified) | `FIREWORKS_API_KEY` |
| `groq-gpt-oss-20b` | Groq `openai/gpt-oss-20b` | `GROQ_API_KEY` |
| `mistral-ministral-3-3b` | Mistral Ministral 3 3B (model id unverified) | `MISTRAL_API_KEY` |
| `or-*` (suite `openrouter`) | Same models via OpenRouter Chat Completions; see below | `OPENROUTER_API_KEY` |

Paid providers only run with `--allow-paid`, and only read keys from the environment. Try `--limit 20`
first. Every LLM gets the same versioned prompt (`prompts/vN.txt`, selected with `--prompt`, default `v1`):
the comment is passed as a JSON string and the system prompt tells the model to treat it as untrusted data.
LLM result files are named `results/<run>__<split>__<prompt>.json` and record the prompt version,
`max_tokens` and reasoning settings.

If a call returns truncated or unparseable output, the item is recorded as an error with the raw output
(first 300 chars) and `finish_reason`, and scored as ham (fail-open, the way Discuss falls back). Metrics
report both views: P/R/F1 with errors as ham, the error rate, and F1 on answered items only. Failed
requests (rate limits, outages) are retried on the next `--resume` run instead of being kept as answers.
Direct-provider ids (`haiku-5.5`, `workers-*`, and so on) have not been run yet; the request code is tested
against fake responses only.

**Output-token limits and reasoning.** The first suite run used `max_tokens: 200` and provider-default
reasoning. Haiku 5.5 thinks adaptively (up to ~200 reasoning tokens on some comments) and gpt-oss-20b
always reasons, so 34 Haiku and 69 gpt-oss answers were cut off mid-JSON and counted as ham. Per-model
`max_tokens` (default 512, 1024 for gpt-oss) and `reasoning` now live in `config/openrouter_models.json`:
reasoning is off (`{"enabled": false}`) for Haiku, Gemma and Nemotron, and `{"effort": "minimal"}` for
gpt-oss, which rejects `enabled: false` and `effort: none`. The truncated runs are kept in
`results/superseded/`.

Cost per 1,000 comments = mean tokens per comment × prices in `config/prices.json` (each price has a source
URL and the date it was checked). OpenRouter runs prefer `usage.cost` from the API response when present.

### OpenRouter suite

One key, many models. Config and pinned-provider prices: `config/openrouter_models.json` (checked
2026-11-11 against OpenRouter's public models and endpoints APIs). Each slug is pinned to one provider
with `allow_fallbacks: false` so a later rerun does not silently change hosts or precision.

```sh
export OPENROUTER_API_KEY=...   # never commit this
# Smoke a couple of models on 20 items first:
python -m csb.run --provider or-haiku-5.5 --provider or-llama-3.1-8b \
    --allow-paid --split all --limit 20 --max-spend 2
# Full 357-item run of the suite, hard cap $2:
python -m csb.run --suite openrouter --allow-paid --split all --max-spend 2
```

`--allow-paid` is required. `--max-spend` defaults to 2 (USD) and aborts the whole invocation when the
estimated cumulative cost would exceed it; pass `--max-spend 0` to disable the cap. `--concurrency` defaults
to 4 in-flight requests. 429s are retried with exponential backoff (honouring `Retry-After`). Already-scored
items in `results/<run>__<split>.json` are skipped, so a stopped run can be continued; pass `--no-resume`
to start over. Optional attribution headers (`HTTP-Referer`, `X-Title`, `X-OpenRouter-Title`) are sent so
the project can appear on OpenRouter's app list.

`--cache` turns on prompt caching. Every cached request sends a stable `session_id` so OpenRouter keeps
sticky routing on one host. Anthropic models also get an explicit `cache_control` breakpoint on the static
system-prompt block (the comment stays last and is not marked). Implicit-cache hosts (Cloudflare, Groq,
DeepInfra when they list an `input_cache_read` price) need only the session id. The first item is sent
alone to warm the cache before any parallel requests. Cached results are written to
`results/<run>__<split>__<prompt>__cache.json` and do not overwrite an uncached run. Each prediction records
`cached_tokens` and `cache_write_tokens`; the run summary includes request and token hit rates. Compare
cached vs uncached on the same host pin — original pins that do not cache were left in place, and
cache-capable hosts were added as new run ids (`or-gemma-4-26b-cloudflare`, `or-gpt-oss-20b-parasail`).

Run ids: `or-haiku-5.5`, `or-gemma-4-26b`, `or-llama-3.1-8b`, `or-llama-3.2-3b`, `or-gpt-oss-20b`,
`or-ministral-3-3b`, `or-nemotron-3.5-lightning`, `or-gemini-2.5-flash-lite`, plus `or-mistral-nemo` as an
extra cheap ~12B comparison. All of the originally requested models were on OpenRouter on 2026-11-11.
`or-llama-3.1-8b-groq` is the same Llama model pinned to Groq. `or-gemma-4-26b-cloudflare` and
`or-gpt-oss-20b-parasail` are cache-capable host pins; the original DeepInfra pins are unchanged.

Prompt iteration (dev only), then the chosen finalists on test:

```sh
python -m csb.run --provider or-gemma-4-26b --provider or-haiku-5.5 --prompt v3 --prompt v4 \
    --split dev --allow-paid --max-spend 2
python scripts/rescore.py results/*.json   # recompute metrics from stored predictions, no API calls
```

## Current results (seed set, harness check only)

Full tables in `results/LEADERBOARD.md`. Test split (143 items: 55 spam, 88 ham, of which 78 real and 10
tricky hand-written ham). Prompt candidates were picked on dev and run on test once.

| Model | Prompt | FPR real ham | FPR tricky ham | P | R | F1 | Err | $ / 1k |
|---|---|---|---|---|---|---|---|---|
| Gemma 4 26B | v1 | 0.0% | 0.0% | 1.000 | 0.964 | 0.981 | 0% | $0.036 |
| Gemma 4 26B | v3 | 0.0% | 0.0% | 1.000 | 1.000 | 1.000 | 0% | $0.106 |
| Gemma 4 26B | v4 | 0.0% | 0.0% | 1.000 | 1.000 | 1.000 | 0% | $0.105 |
| Haiku 5.5 | v1 | 1.3% | 0.0% | 0.981 | 0.945 | 0.963 | 0% | $0.075 |
| Haiku 5.5 | v3 | 0.0% | 0.0% | 1.000 | 0.964 | 0.981 | 0.7% | $0.213 |
| Haiku 5.5 | v4 | 0.0% | 0.0% | 1.000 | 0.982 | 0.991 | 0% | $0.213 |
| Llama 3.1 8B (Groq) | v1 | 17.9% | 10.0% | 0.762 | 0.873 | 0.814 | 0% | $0.023 |
| Llama 3.1 8B (Groq) | v3 | 2.6% | 0.0% | 0.963 | 0.945 | 0.954 | 0% | $0.046 |
| Llama 3.1 8B (Groq) | v4 | 2.6% | 0.0% | 0.962 | 0.927 | 0.944 | 0% | $0.045 |
| gpt-oss-20b | v1 | 1.3% | 0.0% | 0.978 | 0.800 | 0.880 | 0% | $0.018 |
| gpt-oss-20b | v3 | 1.3% | 0.0% | 0.981 | 0.927 | 0.953 | 0% | $0.046 |
| gpt-oss-20b | v4 | 1.3% | 0.0% | 0.980 | 0.891 | 0.933 | 0% | $0.046 |
| Nemotron 3.5 Lightning | v1 | 0.0% | 0.0% | 1.000 | 0.673 | 0.804 | 1.4% | $0.030 |
| Nemotron 3.5 Lightning | v3 | 2.6% | 0.0% | 0.961 | 0.891 | 0.925 | 0% | $0.087 |
| Nemotron 3.5 Lightning | v4 | 1.3% | 0.0% | 0.980 | 0.873 | 0.923 | 0% | $0.086 |
| rules (Discuss threshold 70) | - | 0.0% | 0.0% | n/a | 0.000 | n/a | 0% | $0 |
| bow-logreg (trained on dev) | - | 12.8% | 70.0% | 0.746 | 0.909 | 0.820 | 0% | $0 |

What this does and does not show:

- The richer prompts (v3, v4) raise recall for every model, mostly on `llm_promo`, `repetitive_flood` and
  `engagement_bait`, and cut Llama 3.1 8B's false-positive rate on real comments from ~18% to ~3%.
- They roughly triple input tokens (~400 to ~1,350), so cost per 1,000 comments goes up 2-3x. It is still
  about 5-21 cents per 1,000. Prompt caching would claw much of that back, since the system prompt is fixed.
- v3 and v4 are within noise of each other: one or two items separate them for every model. v4's extra
  citation guidance helped Haiku and gpt-oss on dev and hurt Llama and Nemotron.
- With this few items, a 1-item change moves recall by ~1.8 points and FPR on real ham by ~1.3 points.
  "Gemma 1.000" means "no misses among 143 mostly synthetic items", not "perfect".
- Llama 3.1 8B with prompt v1 flags far more real comments on Groq (17.9% test) than on DeepInfra fp8
  (10.7% across all items in the first run). The host matters, so every result records its pinned provider.

### Prompt iteration

Prompts are versioned in `prompts/` and never edited after they have results; a change is a new version.

| Version | What changed | ~system tokens |
|---|---|---|
| v1 | Original prompt (recorded as `v0.1` in the first run): short spam/ham definition, category list, untrusted-input rule | 340 |
| v2 | Full definition with a "main purpose" test; explicit ham list (citing sources, genuine recommendations, author self-links, disclosed affiliations); one-line definitions of the 8 categories with tie-breaks; calibrated `score` 0-100 (spam if >= 50); reason <= 25 words / 200 chars | 950 |
| v3 | v2 + 10 short synthetic contrastive examples (promo vs genuine product experience, citation vs SEO link, ad after an on-topic sentence, flood, engagement bait, fake moderator notice, injection + scam) | 1,250 |
| v4 | v3 + a "who benefits?" test, stronger rules that links to news/Wikipedia/YouTube/advocacy sites are citations, sarcastic "offers" are ham, and political slogans repeated are flood; tightened wording | 1,250 |

Method, to limit overfitting to a small seed set:

1. Iterate on the **dev** split only (214 items), across five models (Gemma 4 26B, Haiku 5.5, Llama 3.1 8B,
   gpt-oss-20b, Nemotron 3.5 Lightning). Read dev errors, write the next version, and rerun it. No test
   item was read while writing prompts.
2. Examples in prompts are newly written and checked for overlap with the dataset: the highest word
   Jaccard similarity between any example and any test item is 0.20.
3. Pick finalists on dev (v1 as the baseline, v3 for the best mean dev F1, v4 for the best results on Haiku
   and gpt-oss) and run them on **test** once. Test results were not used to change anything.

Dev means across the five models: v1 F1 0.871 / FPR 7.6%; v2 0.929 / 2.0%; v3 0.966 / 2.1%; v4 0.962 / 2.4%.

Llama 3.1 8B was pinned to Groq for the prompt runs (`or-llama-3.1-8b-groq`) because DeepInfra's shared
pool returned 429 for over 10 minutes. Its numbers are not directly comparable to the DeepInfra
`or-llama-3.1-8b` row.

Spend for the token-limit fix, prompt iteration and test runs was about $0.54 on OpenRouter.

### Prompt caching

`--cache` was measured on the test split (143 items) on 2026-11-11. Full table and notes:
`results/LEADERBOARD.md` (Prompt caching). Costs below are OpenRouter `usage.cost` except
list-price uncached, which is mean tokens times the pinned host's advertised rates.

| Model (host) | Prompt | Prompt tok | List-price uncached $ / 1k | Measured --cache $ / 1k | Hit rate | F1 |
|---|---|---|---|---|---|---|
| Haiku 5.5 (Anthropic) | v4 | 1,847–1,906 | $0.213 | $0.051 | 100% req / 94% tok | 0.991 (unchanged) |
| Gemma 4 26B (Cloudflare) | v3 | 1,316–1,358 | $0.145 | $0.099 | 72% req / 68% tok | 1.000 (unchanged) |
| Gemma 4 26B (Cloudflare) | v4 | 1,308–1,349 | $0.144 | $0.099 | 70% req / 66% tok | 1.000 (unchanged) |
| Llama 3.1 8B (Groq) | v3 | 1,282–1,322 | $0.069 | $0.045 | 92% req / 71% tok | 0.954 (unchanged) |
| Llama 3.1 8B (Groq) | v4 | 1,272–1,312 | $0.068 | $0.045 | 94% req / 72% tok | 0.944 (unchanged) |
| gpt-oss-20b (Parasail fp4) | v3 | 1,295–1,334 | $0.047 | $0.034 | 100% req / 99% tok | 0.953 (unchanged) |
| gpt-oss-20b (Parasail fp4) | v4 | 1,287–1,326 | $0.047 | $0.034 | 100% req / 99% tok | 0.952 (unchanged) |
| Nemotron 3.5 Lightning (DeepInfra) | v3 | 1,321–1,362 | $0.087 | $0.087 | 0% | 0.914 (one label flipped; no cache hits) |
| Nemotron 3.5 Lightning (DeepInfra) | v4 | 1,312–1,353 | $0.086 | $0.086 | 0% | 0.923 (unchanged) |

Haiku is the only model with a clean uncached measured baseline (it matches list price). The
open models often cached even without `--cache`, so savings are reported against list price.
Nemotron's DeepInfra pin lists a cache-read price but returned no cached tokens. All v3/v4
prompts were above the 512-token Haiku minimum (shortest prompt: 1,272 tokens); nothing was padded.

Spend for the caching measurement was $0.124 (probes $0.003, test-split runs $0.121), under a
$1.50 cap.

### Earlier baseline notes

- At Discuss's threshold the rule filter flags **nothing** in this set, spam included: no single rule
  reaches 70 on its own. Even at "any signal" it only finds link drops and floods, and flags real readers
  who cite sources.
- The mock lands near chance, which is what it should do.

## Layout

```
csb/               harness: schema/validator, rules port, prompt loader/parser, providers, metrics, CLI, leaderboard
prompts/           versioned system prompts (v1 = original baseline)
config/            models.json, prices.json, openrouter_models.json (OpenRouter slugs, pins, dated prices)
data/src/          inputs: Civil Comments sample (with toxicity scores), synthetic items
data/v0/seed.jsonl built dataset
schema/            JSON Schema for one item
scripts/           build_seed.py, validate.py, sample_civil_comments.py, rescore.py
results/           result JSON files and LEADERBOARD.md; results/superseded/ keeps replaced runs
tests/             pytest suite, incl. a parity fixture from discuss/src/rules.ts
```

## License

Undecided. Code is under Apache-2.0 as a placeholder (see `LICENSE`); the data license (CC BY 4.0 or CC0)
has not been chosen. Civil Comments text is CC0. See [DATASHEET.md](DATASHEET.md#license-plan).
