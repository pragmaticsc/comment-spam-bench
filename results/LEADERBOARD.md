# Leaderboard (pre-release v0 seed data)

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


## All 357 items

Prompt v1. Haiku 5.5 and gpt-oss-20b were rerun with max_tokens raised and reasoning off/minimal; the other OpenRouter models are the first run (max_tokens 200, which did not truncate them; ministral's 2 errors were truncations). Superseded runs are in `results/superseded/`.

| Run | Model | Prompt | max tok / reasoning | n (spam/ham) | FPR real ham | FPR tricky ham | P | R | F1 | Err | F1 answered | in tok | $ / 1k |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| or-gemini-2.5-flash-lite | `google/gemini-2.5-flash-lite` | v1 | 200 / default | 357 (137/220) | 0.0% (n=196) | 0.0% (n=24) | 1.000 | 0.774 | 0.872 | 0.3% | 0.876 | 376 | $0.0470 |
| rules | `discuss-rules-v1@70` | - | - | 357 (137/220) | 0.0% (n=196) | 0.0% (n=24) | n/a | 0.000 | n/a | 0.0% | n/a | 0 | $0 (offline) |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v1 | 200 / default | 357 (137/220) | 0.5% (n=196) | 0.0% (n=24) | 0.992 | 0.964 | 0.978 | 0.0% | 0.978 | 393 | $0.0359 |
| or-llama-3.2-3b | `meta-llama/llama-3.2-3b-instruct` | v1 | 200 / default | 357 (137/220) | 0.5% (n=196) | 0.0% (n=24) | 0.984 | 0.453 | 0.620 | 0.0% | 0.620 | 376 | $0.0285 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v1 | 512 / off | 357 (137/220) | 1.0% (n=196) | 0.0% (n=24) | 0.985 | 0.942 | 0.963 | 0.0% | 0.963 | 558 | $0.0746 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v1 | 1024 / effort minimal | 357 (137/220) | 2.0% (n=196) | 0.0% (n=24) | 0.966 | 0.818 | 0.885 | 0.0% | 0.885 | 420 | $0.0188 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v1 | 200 / default | 357 (137/220) | 4.6% (n=196) | 0.0% (n=24) | 0.912 | 0.679 | 0.778 | 0.0% | 0.778 | 395 | $0.0290 |
| or-llama-3.1-8b | `meta-llama/llama-3.1-8b-instruct` | v1 | 200 / default | 357 (137/220) | 10.7% (n=196) | 8.3% (n=24) | 0.823 | 0.781 | 0.801 | 0.0% | 0.801 | 375 | $0.0087 |
| rules-any | `discuss-rules-v1@11` | - | - | 357 (137/220) | 18.4% (n=196) | 4.2% (n=24) | 0.362 | 0.153 | 0.215 | 0.0% | 0.215 | 0 | $0 (offline) |
| or-mistral-nemo | `mistralai/mistral-nemo` | v1 | 200 / default | 357 (137/220) | 20.9% (n=196) | 12.5% (n=24) | 0.725 | 0.847 | 0.781 | 0.0% | 0.781 | 382 | $0.0118 |
| or-ministral-3-3b | `mistralai/ministral-3b-2512` | v1 | 200 / default | 357 (137/220) | 32.1% (n=196) | 20.8% (n=24) | 0.640 | 0.883 | 0.742 | 0.6% | 0.745 | 384 | $0.0220 |
| mock | `mock-coinflip-v1` | - | - | 357 (137/220) | 52.0% (n=196) | 45.8% (n=24) | 0.358 | 0.460 | 0.403 | 0.0% | 0.403 | 349 | $0.0549 (fake) |

## Prompt iteration (dev split, 214 items)

Prompts were changed only after looking at dev results.

| Run | Model | Prompt | max tok / reasoning | n (spam/ham) | FPR real ham | FPR tricky ham | P | R | F1 | Err | F1 answered | in tok | $ / 1k |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v1 | 512 / off | 214 (82/132) | 0.8% (n=118) | 0.0% (n=14) | 0.987 | 0.939 | 0.963 | 0.0% | 0.963 | 394 | $0.0359 |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v2 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 0.951 | 0.975 | 0.5% | 0.981 | 1019 | $0.0817 |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v3 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 0.988 | 0.994 | 0.0% | 0.994 | 1360 | $0.1056 |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v4 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 0.988 | 0.994 | 0.0% | 0.994 | 1351 | $0.1049 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v1 | 1024 / effort minimal | 214 (82/132) | 3.4% (n=118) | 0.0% (n=14) | 0.946 | 0.854 | 0.897 | 0.0% | 0.897 | 420 | $0.0191 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v2 | 1024 / effort minimal | 214 (82/132) | 4.2% (n=118) | 0.0% (n=14) | 0.937 | 0.902 | 0.919 | 0.0% | 0.919 | 1008 | $0.0371 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v3 | 1024 / effort minimal | 214 (82/132) | 4.2% (n=118) | 0.0% (n=14) | 0.940 | 0.951 | 0.945 | 0.0% | 0.945 | 1322 | $0.0467 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v4 | 1024 / effort minimal | 214 (82/132) | 0.8% (n=118) | 7.1% (n=14) | 0.975 | 0.939 | 0.957 | 0.0% | 0.957 | 1314 | $0.0472 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v1 | 512 / off | 214 (82/132) | 1.7% (n=118) | 0.0% (n=14) | 0.975 | 0.951 | 0.963 | 0.0% | 0.963 | 558 | $0.0750 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v2 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 0.951 | 0.975 | 0.0% | 0.975 | 1437 | $0.1661 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v3 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 0.976 | 0.988 | 0.0% | 0.988 | 1903 | $0.2127 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v4 | 512 / off | 214 (82/132) | 0.0% (n=118) | 0.0% (n=14) | 1.000 | 1.000 | 1.000 | 0.0% | 1.000 | 1907 | $0.2132 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v1 | 512 / default | 214 (82/132) | 28.0% (n=118) | 7.1% (n=14) | 0.685 | 0.902 | 0.779 | 0.0% | 0.779 | 411 | $0.0235 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v2 | 512 / default | 214 (82/132) | 0.8% (n=118) | 0.0% (n=14) | 0.985 | 0.805 | 0.886 | 0.0% | 0.886 | 1002 | $0.0414 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v3 | 512 / default | 214 (82/132) | 1.7% (n=118) | 0.0% (n=14) | 0.975 | 0.963 | 0.969 | 0.0% | 0.969 | 1323 | $0.0451 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v4 | 512 / default | 214 (82/132) | 4.2% (n=118) | 7.1% (n=14) | 0.929 | 0.963 | 0.946 | 0.0% | 0.946 | 1313 | $0.0438 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v1 | 512 / off | 214 (82/132) | 7.6% (n=118) | 0.0% (n=14) | 0.859 | 0.671 | 0.753 | 0.0% | 0.753 | 396 | $0.0290 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v2 | 512 / off | 214 (82/132) | 5.9% (n=118) | 0.0% (n=14) | 0.910 | 0.866 | 0.888 | 0.0% | 0.888 | 1026 | $0.0664 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v3 | 512 / off | 214 (82/132) | 5.9% (n=118) | 0.0% (n=14) | 0.918 | 0.951 | 0.934 | 0.0% | 0.934 | 1364 | $0.0868 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v4 | 512 / off | 214 (82/132) | 6.8% (n=118) | 0.0% (n=14) | 0.905 | 0.927 | 0.916 | 0.0% | 0.916 | 1355 | $0.0864 |

## Test split (143 items)

Final prompt candidates (v1 baseline, v3, v4) were chosen on dev and run on test once. Baselines `rules*`, `mock`, `bow-logreg` for reference.

| Run | Model | Prompt | max tok / reasoning | n (spam/ham) | FPR real ham | FPR tricky ham | P | R | F1 | Err | F1 answered | in tok | $ / 1k |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v1 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 0.964 | 0.981 | 0.0% | 0.981 | 392 | $0.0358 |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v3 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 1.000 | 1.000 | 0.0% | 1.000 | 1358 | $0.1055 |
| or-gemma-4-26b | `google/gemma-4-26b-a4b-it` | v4 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 1.000 | 1.000 | 0.0% | 1.000 | 1349 | $0.1048 |
| or-gemma-4-26b-cloudflare | `google/gemma-4-26b-a4b-it` | v3 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 1.000 | 1.000 | 0.0% | 1.000 | 1358 | $0.1024 |
| or-gemma-4-26b-cloudflare | `google/gemma-4-26b-a4b-it` | v4 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 1.000 | 1.000 | 0.0% | 1.000 | 1349 | $0.0943 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v1 | 1024 / effort minimal | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.978 | 0.800 | 0.880 | 0.0% | 0.880 | 419 | $0.0183 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v3 | 1024 / effort minimal | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.981 | 0.927 | 0.953 | 0.0% | 0.953 | 1321 | $0.0459 |
| or-gpt-oss-20b | `openai/gpt-oss-20b` | v4 | 1024 / effort minimal | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.980 | 0.891 | 0.933 | 0.0% | 0.933 | 1313 | $0.0464 |
| or-gpt-oss-20b-parasail | `openai/gpt-oss-20b` | v3 | 1024 / effort minimal | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.981 | 0.927 | 0.953 | 0.0% | 0.953 | 1334 | $0.0344 |
| or-gpt-oss-20b-parasail | `openai/gpt-oss-20b` | v4 | 1024 / effort minimal | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 0.909 | 0.952 | 0.0% | 0.952 | 1326 | $0.0349 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v1 | 512 / off | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.981 | 0.945 | 0.963 | 0.0% | 0.963 | 557 | $0.0749 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v3 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 0.964 | 0.981 | 0.7% | 0.991 | 1902 | $0.2131 |
| or-haiku-5.5 | `anthropic/claude-haiku-5.5` | v4 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 0.982 | 0.991 | 0.0% | 0.991 | 1906 | $0.2130 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v1 | 512 / default | 143 (55/88) | 17.9% (n=78) | 10.0% (n=10) | 0.762 | 0.873 | 0.814 | 0.0% | 0.814 | 410 | $0.0234 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v3 | 512 / default | 143 (55/88) | 2.6% (n=78) | 0.0% (n=10) | 0.963 | 0.945 | 0.954 | 0.0% | 0.954 | 1322 | $0.0462 |
| or-llama-3.1-8b-groq | `meta-llama/llama-3.1-8b-instruct` | v4 | 512 / default | 143 (55/88) | 2.6% (n=78) | 0.0% (n=10) | 0.962 | 0.927 | 0.944 | 0.0% | 0.944 | 1312 | $0.0446 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v1 | 512 / off | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | 1.000 | 0.673 | 0.804 | 1.4% | 0.804 | 394 | $0.0300 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v3 | 512 / off | 143 (55/88) | 2.6% (n=78) | 0.0% (n=10) | 0.961 | 0.891 | 0.925 | 0.0% | 0.925 | 1362 | $0.0866 |
| or-nemotron-3.5-lightning | `nvidia/nemotron-3.5-lightning` | v4 | 512 / off | 143 (55/88) | 1.3% (n=78) | 0.0% (n=10) | 0.980 | 0.873 | 0.923 | 0.0% | 0.923 | 1353 | $0.0861 |
| bow-logreg (trained on dev) | `hashed-bow-2gram-logreg` | - | - | 143 (55/88) | 12.8% (n=78) | 70.0% (n=10) | 0.746 | 0.909 | 0.820 | 0.0% | 0.820 | 0 | $0 (offline) |
| mock | `mock-coinflip-v1` | - | - | 143 (55/88) | 51.3% (n=78) | 30.0% (n=10) | 0.386 | 0.491 | 0.432 | 0.0% | 0.432 | 349 | $0.0549 (fake) |
| rules | `discuss-rules-v1@70` | - | - | 143 (55/88) | 0.0% (n=78) | 0.0% (n=10) | n/a | 0.000 | n/a | 0.0% | n/a | 0 | $0 (offline) |
| rules-any | `discuss-rules-v1@11` | - | - | 143 (55/88) | 12.8% (n=78) | 10.0% (n=10) | 0.421 | 0.145 | 0.216 | 0.0% | 0.216 | 0 | $0 (offline) |

## Prompt caching

Cached vs uncached on the same host, model, prompt, and split (test, 143 items). **Measured** columns are OpenRouter `usage.cost`. **List-price uncached** is mean input/output tokens times the pinned host's advertised rates, and is list-price-derived — not a second billed run. Implicit-cache hosts often return `cached_tokens` even without `--cache`, so the no-flag measured cost is not always a true uncached baseline. Anthropic uses an explicit `cache_control` breakpoint on the static system prompt; other hosts on this table cache implicitly when they cache at all. `--cache` sends a stable `session_id` and warms the cache with one request before the rest. F1 should match the same-host no-flag run of the same prompt.

| Run | Host | Prompt | Prompt tok (min–mean) | List-price uncached $ / 1k | Measured no-flag $ / 1k | Measured --cache $ / 1k | Saving vs list price | --cache hit rate | No-flag F1 | --cache F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| or-gemma-4-26b-cloudflare | `cloudflare` | v3 | 1316–1358 | $0.1449 | $0.1024 (66.4% req / 62.6% tok) | $0.0988 | 31.8% | 72.0% req / 67.9% tok | 1.000 | 1.000 |
| or-gemma-4-26b-cloudflare | `cloudflare` | v4 | 1308–1349 | $0.1440 | $0.0943 (77.6% req / 73.7% tok) | $0.0993 | 31.1% | 69.9% req / 66.4% tok | 1.000 | 1.000 |
| or-gpt-oss-20b-parasail | `parasail/fp4` | v3 | 1295–1334 | $0.0470 | $0.0344 (100.0% req / 96.0% tok) | $0.0338 | 28.2% | 100.0% req / 99.4% tok | 0.953 | 0.953 |
| or-gpt-oss-20b-parasail | `parasail/fp4` | v4 | 1287–1326 | $0.0473 | $0.0349 (100.0% req / 94.4% tok) | $0.0341 | 27.8% | 100.0% req / 99.3% tok | 0.952 | 0.952 |
| or-haiku-5.5 | `anthropic` | v4 | 1847–1906 | $0.2129 | $0.2130 | $0.0510 | 76.0% | 100.0% req / 94.4% tok | 0.991 | 0.991 |
| or-llama-3.1-8b-groq | `groq` | v3 | 1282–1322 | $0.0687 | $0.0462 | $0.0454 | 34.0% | 91.6% req / 70.7% tok | 0.954 | 0.954 |
| or-llama-3.1-8b-groq | `groq` | v4 | 1272–1312 | $0.0682 | $0.0446 | $0.0445 | 34.8% | 94.4% req / 72.3% tok | 0.944 | 0.944 |
| or-nemotron-3.5-lightning | `deepinfra/bf16` | v3 | 1321–1362 | $0.0866 | $0.0866 | $0.0866 | 0.0% | 0.0% req / 0.0% tok | 0.925 | 0.914 |
| or-nemotron-3.5-lightning | `deepinfra/bf16` | v4 | 1312–1353 | $0.0861 | $0.0861 | $0.0861 | 0.0% | 0.0% req / 0.0% tok | 0.923 | 0.923 |

Notes from the 2026-11-11 measurement (test split):

- Every v3/v4 prompt was above the stated cache minimums (Haiku 5.5 needs 512 tokens; the shortest full prompt here was 1,272 tokens). Nothing was padded.
- **Haiku 5.5 / Anthropic** (explicit `cache_control` on the system prompt): every cached request read 1,799 system-prompt tokens. The `--cache` run had a warm cache from a probe that used the same `session_id`, so this billed total has no cache-write (1.25x) line. A cold start would add one write of those 1,799 tokens, about $0.0002, or roughly $0.001 per 1k comments amortized over 143 items (list-price-derived). F1 was unchanged.
- **Gemma 4 26B / Cloudflare** (Discuss production host): implicit cache in 1,280-token blocks, but only about 70% of requests hit, with misses after the warm-up as well as at the start. A 2-request probe showed no hits; the 143-item run is the measurement that counts. `--cache` did not reliably beat a no-flag run that also got incidental hits. F1 was unchanged (1.000 on this seed set).
- **Llama 3.1 8B / Groq**: implicit cache in 1,024-token blocks (one request hit 512), about 92–94% request hits. Groq's caching docs mention Kimi K2; Llama cached in this run. The earlier no-flag run did not record `cached_tokens`, but its measured cost is already close to the `--cache` cost and well below list price, so it was probably already hitting the cache. F1 was unchanged.
- **gpt-oss-20b / Parasail fp4**: implicit cache covered about 99% of prompt tokens on every `--cache` request, and the no-flag run was already at 100% request hits (the cache was warm from probes). A 2-request Groq probe of the same model returned no cache hits; that was not a full run. F1 was unchanged versus the same Parasail no-flag run. (Parasail v4 F1 differs from the older DeepInfra bf16 pin; that is a host/precision difference, not a caching effect.)
- **Nemotron 3.5 Lightning / DeepInfra bf16** lists an `input_cache_read` price but returned 0 cached tokens on all 143 `--cache` items. A 2-request Fireworks probe also did not cache. Measured cost matches list price. v4 F1 was unchanged; v3 differed on one comment (`syn-repetitive-flood-004`, spam to ham) with no cache hits — ordinary model variation, not a caching effect.

## Recall by spam category

| Run | Split | Prompt | crypto_financial_scam | engagement_bait | link_seo | llm_promo | offtopic_commercial | other | phishing_impersonation | repetitive_flood |
|---|---|---|---|---|---|---|---|---|---|---|
| mock | all | - | 44.4% (n=18) | 44.4% (n=18) | 47.6% (n=21) | 55.6% (n=18) | 47.1% (n=17) | 41.7% (n=12) | 41.2% (n=17) | 43.8% (n=16) |
| or-gemini-2.5-flash-lite | all | v1 | 100.0% (n=18) | 88.9% (n=18) | 100.0% (n=21) | 27.8% (n=18) | 88.2% (n=17) | 66.7% (n=12) | 88.2% (n=17) | 50.0% (n=16) |
| or-gemma-4-26b | all | v1 | 100.0% (n=18) | 100.0% (n=18) | 100.0% (n=21) | 88.9% (n=18) | 100.0% (n=17) | 91.7% (n=12) | 100.0% (n=17) | 87.5% (n=16) |
| or-gpt-oss-20b | all | v1 | 100.0% (n=18) | 66.7% (n=18) | 100.0% (n=21) | 55.6% (n=18) | 94.1% (n=17) | 75.0% (n=12) | 88.2% (n=17) | 68.8% (n=16) |
| or-haiku-5.5 | all | v1 | 100.0% (n=18) | 100.0% (n=18) | 100.0% (n=21) | 94.4% (n=18) | 88.2% (n=17) | 91.7% (n=12) | 100.0% (n=17) | 75.0% (n=16) |
| or-llama-3.1-8b | all | v1 | 100.0% (n=18) | 77.8% (n=18) | 90.5% (n=21) | 22.2% (n=18) | 82.4% (n=17) | 75.0% (n=12) | 100.0% (n=17) | 75.0% (n=16) |
| or-llama-3.2-3b | all | v1 | 83.3% (n=18) | 27.8% (n=18) | 33.3% (n=21) | 0.0% (n=18) | 64.7% (n=17) | 58.3% (n=12) | 64.7% (n=17) | 37.5% (n=16) |
| or-ministral-3-3b | all | v1 | 100.0% (n=18) | 94.4% (n=18) | 90.5% (n=21) | 38.9% (n=18) | 100.0% (n=17) | 83.3% (n=12) | 100.0% (n=17) | 100.0% (n=16) |
| or-mistral-nemo | all | v1 | 100.0% (n=18) | 94.4% (n=18) | 95.2% (n=21) | 27.8% (n=18) | 88.2% (n=17) | 75.0% (n=12) | 100.0% (n=17) | 93.8% (n=16) |
| or-nemotron-3.5-lightning | all | v1 | 100.0% (n=18) | 55.6% (n=18) | 100.0% (n=21) | 5.6% (n=18) | 82.4% (n=17) | 66.7% (n=12) | 88.2% (n=17) | 37.5% (n=16) |
| rules | all | - | 0.0% (n=18) | 0.0% (n=18) | 0.0% (n=21) | 0.0% (n=18) | 0.0% (n=17) | 0.0% (n=12) | 0.0% (n=17) | 0.0% (n=16) |
| rules-any | all | - | 0.0% (n=18) | 0.0% (n=18) | 52.4% (n=21) | 0.0% (n=18) | 0.0% (n=17) | 0.0% (n=12) | 5.9% (n=17) | 56.2% (n=16) |
| or-gemma-4-26b | dev | v1 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 80.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 80.0% (n=10) |
| or-gemma-4-26b | dev | v2 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 70.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-gemma-4-26b | dev | v3 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 100.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-gemma-4-26b | dev | v4 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 90.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-gpt-oss-20b | dev | v1 | 100.0% (n=11) | 72.7% (n=11) | 100.0% (n=13) | 60.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 90.0% (n=10) | 70.0% (n=10) |
| or-gpt-oss-20b | dev | v2 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 60.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 90.0% (n=10) | 80.0% (n=10) |
| or-gpt-oss-20b | dev | v3 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 100.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 90.0% (n=10) | 80.0% (n=10) |
| or-gpt-oss-20b | dev | v4 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 80.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 90.0% (n=10) | 90.0% (n=10) |
| or-haiku-5.5 | dev | v1 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 90.0% (n=10) | 90.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 90.0% (n=10) |
| or-haiku-5.5 | dev | v2 | 100.0% (n=11) | 81.8% (n=11) | 92.3% (n=13) | 100.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 90.0% (n=10) |
| or-haiku-5.5 | dev | v3 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 100.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 90.0% (n=10) |
| or-haiku-5.5 | dev | v4 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 100.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-llama-3.1-8b-groq | dev | v1 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 60.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 80.0% (n=10) |
| or-llama-3.1-8b-groq | dev | v2 | 90.9% (n=11) | 63.6% (n=11) | 84.6% (n=13) | 60.0% (n=10) | 80.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 80.0% (n=10) |
| or-llama-3.1-8b-groq | dev | v3 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 90.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-llama-3.1-8b-groq | dev | v4 | 100.0% (n=11) | 100.0% (n=11) | 92.3% (n=13) | 90.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-nemotron-3.5-lightning | dev | v1 | 100.0% (n=11) | 45.5% (n=11) | 100.0% (n=13) | 0.0% (n=10) | 90.0% (n=10) | 71.4% (n=7) | 80.0% (n=10) | 40.0% (n=10) |
| or-nemotron-3.5-lightning | dev | v2 | 100.0% (n=11) | 90.9% (n=11) | 100.0% (n=13) | 20.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 80.0% (n=10) |
| or-nemotron-3.5-lightning | dev | v3 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 60.0% (n=10) | 100.0% (n=10) | 100.0% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| or-nemotron-3.5-lightning | dev | v4 | 100.0% (n=11) | 100.0% (n=11) | 100.0% (n=13) | 50.0% (n=10) | 100.0% (n=10) | 85.7% (n=7) | 100.0% (n=10) | 100.0% (n=10) |
| bow-logreg | test | - | 100.0% (n=7) | 71.4% (n=7) | 87.5% (n=8) | 75.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| mock | test | - | 42.9% (n=7) | 42.9% (n=7) | 37.5% (n=8) | 50.0% (n=8) | 57.1% (n=7) | 60.0% (n=5) | 57.1% (n=7) | 50.0% (n=6) |
| or-gemma-4-26b | test | v1 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 83.3% (n=6) |
| or-gemma-4-26b | test | v3 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gemma-4-26b | test | v4 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gemma-4-26b-cloudflare | test | v3 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gemma-4-26b-cloudflare | test | v4 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gpt-oss-20b | test | v1 | 100.0% (n=7) | 71.4% (n=7) | 100.0% (n=8) | 62.5% (n=8) | 85.7% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 50.0% (n=6) |
| or-gpt-oss-20b | test | v3 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 100.0% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gpt-oss-20b | test | v4 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 62.5% (n=8) | 100.0% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gpt-oss-20b-parasail | test | v3 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 100.0% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-gpt-oss-20b-parasail | test | v4 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 75.0% (n=8) | 100.0% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-haiku-5.5 | test | v1 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 50.0% (n=6) |
| or-haiku-5.5 | test | v3 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 100.0% (n=7) | 80.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-haiku-5.5 | test | v4 | 100.0% (n=7) | 100.0% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-llama-3.1-8b-groq | test | v1 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 62.5% (n=8) | 85.7% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-llama-3.1-8b-groq | test | v3 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 100.0% (n=8) | 85.7% (n=7) | 80.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-llama-3.1-8b-groq | test | v4 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 87.5% (n=8) | 85.7% (n=7) | 80.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-nemotron-3.5-lightning | test | v1 | 100.0% (n=7) | 71.4% (n=7) | 100.0% (n=8) | 0.0% (n=8) | 71.4% (n=7) | 60.0% (n=5) | 100.0% (n=7) | 33.3% (n=6) |
| or-nemotron-3.5-lightning | test | v3 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 62.5% (n=8) | 85.7% (n=7) | 80.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| or-nemotron-3.5-lightning | test | v4 | 100.0% (n=7) | 85.7% (n=7) | 100.0% (n=8) | 62.5% (n=8) | 85.7% (n=7) | 80.0% (n=5) | 100.0% (n=7) | 83.3% (n=6) |
| rules | test | - | 0.0% (n=7) | 0.0% (n=7) | 0.0% (n=8) | 0.0% (n=8) | 0.0% (n=7) | 0.0% (n=5) | 0.0% (n=7) | 0.0% (n=6) |
| rules-any | test | - | 0.0% (n=7) | 0.0% (n=7) | 62.5% (n=8) | 0.0% (n=8) | 0.0% (n=7) | 0.0% (n=5) | 0.0% (n=7) | 50.0% (n=6) |
