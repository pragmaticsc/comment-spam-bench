# Datasheet: comment-spam-bench v0 (seed)

Follows the shape of "Datasheets for Datasets" (Gebru et al.). Status: **pre-release, private, v0 seed.
Not yet a valid benchmark.**

## Motivation

- **Purpose:** measure how well cheap models and simple baselines separate spam from real reader comments on
  news sites and blogs, explain their decisions to moderators, and what that costs per 1,000 comments.
- **Gap:** see README. No open, current comment-spam benchmark with categories and reasons was found.
- **Created by:** the Discuss team (pragmaticsc). The first consumer is Discuss's comment scorer, but the
  benchmark is meant to be vendor-neutral and independent of Discuss.
- **Funding:** none external.

## Composition (v0)

357 items: 220 ham, 137 spam. Counts by split and category are in the README.

| Source | Provenance value | Items | Notes |
|---|---|---|---|
| Jigsaw/Google Civil Comments, `google/civil_comments` on Hugging Face (train split), comments from 2015-2017 news sites | `civil_comments_cc0` | 196 ham, 2 spam | Sampled by `scripts/sample_civil_comments.py`. Each item cites dataset revision and row index. Low-toxicity only (all seven toxicity-family scores <= 0.1). The two spam items are real promotional comments found while reading the sample |
| Written for this project | `synthetic` | 135 spam, 24 ham | Drafted by an AI assistant working for the maintainers on 2026-11-10; not yet reviewed by a second person. Ham items are hard negatives (spam-adjacent but legitimate) |
| Consented real comments (e.g. the Discuss pilot) | `consented` | 0 | Reserved for later; see consent policy |

- **Labels:** `label` for every item, `category` and `reason` for spam. `relevance` is null everywhere in v0.
- **Page context:** null for every item. Civil Comments does not ship article text, and adding context to
  only the synthetic items would let a model learn "has context = spam".
- **Known biases and cues:**
  - Era and style differ between ham (2015-2017) and spam (2026, AI-drafted).
  - Synthetic URLs use `.example`; fictional phone numbers (555-01xx, +44 7700 900xxx). Real Civil Comments
    links point at real news sites.
  - Civil Comments is mostly North American English news comment sections, heavy on politics.
  - The ham sample deliberately over-represents comments with links (30) and comments about money (27),
    as hard negatives.
- **Content warning:** ham includes heated political argument, filtered for low toxicity. A few rows were
  dropped by hand (near-duplicate or sensitive content); they are listed in `MANUAL_DROP` in the sampling script.
- **Personal data:** Civil Comments items with email addresses, phone numbers or @handles were excluded at
  sampling time, and the validator rejects any non-synthetic item with an email or phone number. Comments
  still mention public figures by name, and sometimes other commenters by display name.

## Splits and the hidden test set

- v0 has `dev` and `test`, stratified about 60/40 within each (provenance, label, category) stratum, with
  paraphrase groups kept together. Everything is in this private repo.
- **Policy for a public release:**
  - Publish `dev` (and a public `test` for development) openly.
  - Keep a separate **hidden test split** that is never committed to the public repo. Scores on it are
    produced by the maintainers running submitted systems (or by a submission endpoint), and published with
    the run date and prompt version.
  - Rotate in fresh hidden items each release; retire leaked or widely published ones into the public splits.
  - Never publish hidden items or their labels in issues, results files or papers. Result files for hidden
    runs keep metrics and drop per-item predictions.
  - Rationale: spammers adapt. A fully public test set turns into training data for spam.

## Collection process

- **Civil Comments:** 30 random windows of 100 rows from the train split via the public datasets-server API,
  filtered as described in the sampling script, then read by the maintainers. Re-running the script on
  2026-11-10 reproduced the file byte for byte.
- **Synthetic spam:** written to cover all eight categories, including realistic LLM-style promotion,
  obfuscated links, softened paraphrases of blatant scams (`group_id` links them), prompt-injection attempts
  aimed at AI moderators, non-English spam, and bot template leaks.
- **Synthetic ham:** hard negatives that a lazy filter would flag: genuine recommendations, author
  self-links, disclosed affiliations, comments about crypto or AI, all-caps and repetitive-but-sincere comments.

## Consent and privacy policy

1. **No scraped identifiable comments.** We do not scrape comment sections. Real comments come only from
   sources whose license allows redistribution (Civil Comments, CC0) or with consent.
2. **Consented comments** (provenance `consented`, e.g. from the Discuss pilot on shaunrussell.com) need
   both the publisher's agreement and the commenter's opt-in consent to inclusion in an open dataset. A
   pilot comment without the commenter's consent stays out, even if the publisher agrees. The exact consent
   wording and process are an open decision (see below).
3. **Strip PII** before anything enters `data/`: names of private persons, emails, phone numbers, street
   addresses, account handles, and identifying links. Keep public figures' names when they are the topic.
   The validator enforces the email/phone part; the rest needs human review.
4. **No commenter identity, IP, user agent, CID subject, or timestamps** are stored, only the text and labels.
5. **Takedown:** anyone can ask for an item to be removed; removals are honored in the next release and the
   item is dropped from all splits.

## Uses

- **Intended:** comparing spam filters for comment sections on false positives, recall, reason quality, latency
  and cost; regression-testing a production filter.
- **Not intended:** training a toxicity or "civility" classifier, judging viewpoints, or identifying commenters.
- **Not yet suitable for:** any published claim about which model is best. See README caveats.

## License plan

- **Code:** Apache-2.0 as a **placeholder** (in `LICENSE`). MIT is the alternative. Decision pending.
- **Data:** CC BY 4.0 or CC0, **decision pending**. Civil Comments text is CC0 and stays CC0 whatever we
  choose; the license choice covers our labels, reasons and synthetic items.
- **Consented comments** will be licensed under whatever the consent form says, which must match the data license.

## Maintenance

- Maintained by pragmaticsc. Versioned by directory (`data/v0/`, later `data/v1/`); a released version is
  never edited in place except for takedowns.
- **Before v1:** a second human labels a sample and we report agreement; replace much of the synthetic
  spam with real spam (consented pilot data, licensed sources); add page context for every item; balance the
  era and style of ham and spam; reach at least ~50 test items per category; set up the hidden split.
