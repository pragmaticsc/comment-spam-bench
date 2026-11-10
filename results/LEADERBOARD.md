# Leaderboard (pre-release v0 seed data)

**Not a valid benchmark yet.** These numbers come from the v0 seed set: a few hundred items, most spam
written synthetically by the maintainers, most ham from 2015-2017 Civil Comments. Style differences between
the two sources make spam easier to spot than it is in real comment sections. Use them to check the harness,
not to choose a model.

Headline metric: false-positive rate on ham (lower is better). Sorted by that, then F1. Hard negatives are
hand-written ham that looks spam-adjacent (genuine recommendations, author self-links, disclosed affiliations).
`mock` is a coin-flip sanity check; it should land near chance.


| Run | Kind | Model | Split | n (spam/ham) | FPR on ham | FPR on hard-negative ham | Precision | Recall | F1 | Errors | p50 ms | $ / 1k comments |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | baseline | `discuss-rules-v1@70` | all | 357 (137/220) | 0.0% | 0.0% (n=24) | n/a | 0.000 | n/a | 0 | 0.0 | $0 (offline) |
| rules-any | baseline | `discuss-rules-v1@11` | all | 357 (137/220) | 16.8% | 4.2% (n=24) | 0.362 | 0.153 | 0.215 | 0 | 0.0 | $0 (offline) |
| mock | baseline | `mock-coinflip-v1` | all | 357 (137/220) | 51.4% | 45.8% (n=24) | 0.358 | 0.460 | 0.403 | 0 | 0.0 | $0.0549 (fake) |
| rules | baseline | `discuss-rules-v1@70` | test | 143 (55/88) | 0.0% | 0.0% (n=10) | n/a | 0.000 | n/a | 0 | 0.0 | $0 (offline) |
| rules-any | baseline | `discuss-rules-v1@11` | test | 143 (55/88) | 12.5% | 10.0% (n=10) | 0.421 | 0.145 | 0.216 | 0 | 0.0 | $0 (offline) |
| bow-logreg | trained | `hashed-bow-2gram-logreg` | test (trained on dev) | 143 (55/88) | 19.3% | 70.0% (n=10) | 0.746 | 0.909 | 0.820 | 0 | 0.1 | $0 (offline) |
| mock | baseline | `mock-coinflip-v1` | test | 143 (55/88) | 48.9% | 30.0% (n=10) | 0.386 | 0.491 | 0.432 | 0 | 0.0 | $0.0549 (fake) |

## Recall by spam category

| Run | Split | crypto_financial_scam | engagement_bait | link_seo | llm_promo | offtopic_commercial | other | phishing_impersonation | repetitive_flood |
|---|---|---|---|---|---|---|---|---|---|
| rules | all | 0.0% (n=18) | 0.0% (n=18) | 0.0% (n=21) | 0.0% (n=18) | 0.0% (n=17) | 0.0% (n=12) | 0.0% (n=17) | 0.0% (n=16) |
| rules-any | all | 0.0% (n=18) | 0.0% (n=18) | 52.4% (n=21) | 0.0% (n=18) | 0.0% (n=17) | 0.0% (n=12) | 5.9% (n=17) | 56.2% (n=16) |
| mock | all | 44.4% (n=18) | 44.4% (n=18) | 47.6% (n=21) | 55.6% (n=18) | 47.1% (n=17) | 41.7% (n=12) | 41.2% (n=17) | 43.8% (n=16) |
| rules | test | 0.0% (n=7) | 0.0% (n=7) | 0.0% (n=8) | 0.0% (n=8) | 0.0% (n=7) | 0.0% (n=5) | 0.0% (n=7) | 0.0% (n=6) |
| rules-any | test | 0.0% (n=7) | 0.0% (n=7) | 62.5% (n=8) | 0.0% (n=8) | 0.0% (n=7) | 0.0% (n=5) | 0.0% (n=7) | 50.0% (n=6) |
| bow-logreg | test | 100.0% (n=7) | 71.4% (n=7) | 87.5% (n=8) | 75.0% (n=8) | 100.0% (n=7) | 100.0% (n=5) | 100.0% (n=7) | 100.0% (n=6) |
| mock | test | 42.9% (n=7) | 42.9% (n=7) | 37.5% (n=8) | 50.0% (n=8) | 57.1% (n=7) | 60.0% (n=5) | 57.1% (n=7) | 50.0% (n=6) |
