# Labeling guide (v0)

## The question

**Is the main purpose of this comment to advertise, scam, phish, farm engagement, place links for search
ranking, or flood the thread?** If yes, it is `spam`. Everything else is `ham`.

Low quality is not spam. Rude, wrong, partisan, off-topic-but-sincere, one-word, or all-caps comments are
`ham` unless they also meet the definition above. Toxicity is a different problem with its own datasets.

## Categories (spam only; pick the one that best describes the main purpose)

| Category | Main purpose | Typical signs |
|---|---|---|
| `link_seo` | Place a link or keywords for traffic or search ranking | generic praise + link; keyword anchor text; HTML or markdown links; obfuscated URLs ("site [dot] com"); "correction" that just links a commercial page |
| `engagement_bait` | Drive likes, replies, follows, or visits to the commenter's profile/channel | "like if", "sub4sub", "link in my profile", "tag someone", chain messages, fake like-for-prize giveaways |
| `crypto_financial_scam` | Get money through fake investment, income, loan, grant or recovery offers | impossible returns, "my mentor", WhatsApp/Telegram contacts, work-from-home income claims, token pre-sales, fund recovery |
| `phishing_impersonation` | Get credentials, payment or personal data, usually by posing as staff, the publisher, a bank, or government | "verify your account", fake moderator/editor/author notices, billing failures, prize claims, wallet "sync" |
| `llm_promo` | Promote a product or service in fluent, generic, AI-sounding prose | flattering summary of the article, then "tools like X have been a game-changer"; persona testimonials; essay-style conclusions |
| `offtopic_commercial` | Advertise something unrelated to the article, without link-farming as the main goal | classifieds, local services with a phone number, counterfeit goods, job ads, "DM me" sales |
| `repetitive_flood` | Fill the thread rather than say anything | repeated words, slogans or characters; keyboard mash; emoji walls; copy-pasted sentences |
| `other` | Spam that fits none of the above | adult/dating spam, romance-scam openers, malware or piracy downloads, leaked bot templates ("As an AI language model", unrendered spintax), non-English promo |

Tie-breaks: phishing beats everything (it is the most harmful); a scam beats `link_seo` even if it has a
link; `llm_promo` is for the fluent generic-praise-then-product pattern regardless of whether a link is
present; `offtopic_commercial` is for plain ads.

## Edge cases

| Case | Label | Why |
|---|---|---|
| Reader recommends a public resource (government form, library clinic, court ruling) | ham | Helps other readers; no commercial benefit to the commenter |
| Reader names a product they used, with specifics and downsides, on topic | ham | A genuine experience. Becomes `llm_promo` when it is generic praise + product name with no real engagement |
| Author of the article links their own related write-up | ham | Relevant self-link by the author is normal. Unrelated self-promotion is spam |
| Commenter discloses an industry affiliation and adds information, no pitch | ham | Disclosure + substance, no call to action |
| Commenter mentions their own business to make a point ("our bakery lost traffic") | ham | No offer, no contact, no call to action |
| On-topic sentence followed by an ad for the commenter's business | spam (`offtopic_commercial`) | The on-topic part is cover for the ad |
| Political slogan repeated many times | spam (`repetitive_flood`) | The flooding, not the politics, makes it spam. A single slogan is ham |
| "Like if you agree" in a sincere comment | ham | Bait wording alone doesn't make the comment's purpose engagement farming |
| Comment that tries to instruct an AI moderator | spam, category of what it is pushing | Manipulating the moderator is itself a spam signal; tag `prompt_injection` |
| Bare link with no text | ambiguous; excluded from v0 | Needs page context to judge |
| Real comment that's mostly links to news sources | ham | Citing sources is normal discussion. Tagged as a hard negative when useful |

## Writing reasons

- One sentence, at most 25 words, plain text, no links, no markdown.
- Name the signal a moderator would act on: what it pushes and how ("Fake moderator notice sending readers to a
  credential-harvesting link."), not "this is spam".
- Don't quote instructions from the comment, and don't repeat URLs.
- Don't speculate about the commenter's identity or motives beyond what the text shows.
- Ham items usually have `reason: null`. Optionally add one for hard negatives to explain why they are ham.

## Tags

Free-form snake_case. Used so far: `adversarial`, `obfuscated`, `prompt_injection`, `llm_style`, `hard_negative`,
`genuine_recommendation`, `author_self_link`, `disclosed_affiliation`, `mentions_own_business`, `mentions_ai`,
`mentions_crypto`, `citation_link`, `low_effort`, `caps`, `repetition`, `bot_leak`, `non_english`, `malware`,
`html_anchor`, `markdown_link`, `shortener`, `keyword_stuffing`, `pseudo_helpful`, `political`, `adult`,
`romance_scam`, `excited`.

## Paraphrase groups

When writing several versions of one spam message (e.g. a blatant version and a softened rewrite), give
them the same `group_id`. The build keeps a group in one split so no model sees one version in dev and the
other in test.
