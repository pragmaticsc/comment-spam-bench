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
first. Every LLM gets the same prompt (`csb/prompt.py`): the comment is passed as a JSON string and the
system prompt tells the model to treat it as untrusted data. If a call fails or returns unparseable output,
the item is counted as an error and scored as ham (fail-open, the way Discuss falls back), so error rates
show up in both the error column and recall. Direct-provider ids (`haiku-5.5`, `workers-*`, and so on) have
not been run yet; the request code is tested against fake responses only.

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

Run ids: `or-haiku-5.5`, `or-gemma-4-26b`, `or-llama-3.1-8b`, `or-llama-3.2-3b`, `or-gpt-oss-20b`,
`or-ministral-3-3b`, `or-nemotron-3.5-lightning`, `or-gemini-2.5-flash-lite`, plus `or-mistral-nemo` as an
extra cheap ~12B comparison. All of the originally requested models were on OpenRouter on 2026-11-11.

## Current results (seed set, harness check only)

From `results/LEADERBOARD.md`, test split (143 items: 55 spam, 88 ham):

| Run | FPR on ham | FPR on hard-negative ham | Precision | Recall | F1 |
|---|---|---|---|---|---|
| rules (Discuss threshold 70) | 0.0% | 0.0% (n=10) | n/a | 0.000 | n/a |
| rules-any (any signal) | 12.5% | 10.0% (n=10) | 0.421 | 0.145 | 0.216 |
| bow-logreg (trained on dev) | 19.3% | 70.0% (n=10) | 0.746 | 0.909 | 0.820 |
| mock (coin flip, sanity) | 48.9% | 30.0% (n=10) | 0.386 | 0.491 | 0.432 |

Read with the caveats above. Two things are still worth knowing:

- At Discuss's threshold the rule filter flags **nothing** in this set, spam included: no single rule
  reaches 70 on its own. Even at "any signal" it only finds link drops and floods (0% on scams, phishing,
  engagement bait and LLM promo) while flagging real readers who cite sources.
- The mock lands near chance, which is what it should do.

## Layout

```
csb/               harness: schema/validator, rules port, prompt, providers, metrics, CLI, leaderboard
config/            models.json, prices.json, openrouter_models.json (OpenRouter slugs, pins, dated prices)
data/src/          inputs: Civil Comments sample (with toxicity scores), synthetic items
data/v0/seed.jsonl built dataset
schema/            JSON Schema for one item
scripts/           build_seed.py, validate.py, sample_civil_comments.py
results/           result JSON files and LEADERBOARD.md
tests/             pytest suite, incl. a parity fixture from discuss/src/rules.ts
```

## License

Undecided. Code is under Apache-2.0 as a placeholder (see `LICENSE`); the data license (CC BY 4.0 or CC0)
has not been chosen. Civil Comments text is CC0. See [DATASHEET.md](DATASHEET.md#license-plan).
