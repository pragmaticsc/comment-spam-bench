#!/usr/bin/env python3
"""Re-create data/src/civil_comments_sample.jsonl from google/civil_comments (CC0) on Hugging Face.

How the v0 sample was drawn (2026-11-10):
  1. 30 random offsets (seed 20261110) into the train split; 100 rows each
     via the Hugging Face datasets-server API (3,000 candidates).
  2. Keep rows whose seven toxicity-family scores are all <= 0.1, 60-700 characters, with no email
     address, phone number or @handle, and with at least 40 characters of text besides links.
     Exact-duplicate texts are dropped.
  3. Keep every remaining row that has a link (hard negatives: readers citing sources) and every row
     that mentions money or earnings (hard negatives for 'make money' spam), then fill to 200 with a
     seeded random sample (seed 11) of the rest.
  4. Maintainers read every sampled row. Rows in MANUAL_DROP were removed (near-duplicate or
     sensitive content we did not want in a seed set). Rows in REAL_SPAM were real spam that had
     slipped through; they are kept and labelled spam.
Output: --out (default data/src/civil_comments_sample.jsonl).
The datasets-server rows API is a public, unauthenticated endpoint; no key is needed. It serves the
current revision; REVISION records the revision that was current when v0 was sampled, and the v0 output
was re-fetched and matched byte for byte on 2026-11-10.
"""
import argparse
import json
import random
import re
import time
import urllib.request

REVISION = "f2970eb3a55777454c94069077cc8d9b5866312d"
TRAIN_ROWS = 1804874
KEYS = ["toxicity", "severe_toxicity", "obscene", "threat", "insult", "identity_attack", "sexual_explicit"]
MANUAL_DROP = {1244515, 1143793, 1244523, 1244490}
REAL_SPAM = {1505420, 1505422}
PII = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b|@\w{2,}")
MONEY = re.compile(r"earn|per hour|/hr|work from home|\$\d+.*(hour|week|month)|online job", re.I)
URL = re.compile(r"https?://\S+|www\.\S+")


def fetch(off: int) -> list[dict]:
    url = ("https://datasets-server.huggingface.co/rows?dataset=google/civil_comments&config=default"
           f"&split=train&offset={off}&length=100")
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310
                return [{**x["row"], "row_idx": x["row_idx"]} for x in json.load(r)["rows"]]
        except Exception:
            time.sleep(2)
    raise SystemExit(f"could not fetch offset {off}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/src/civil_comments_sample.jsonl")
    a = ap.parse_args()
    rng = random.Random(20261110)
    rows = [r for off in sorted(rng.sample(range(0, TRAIN_ROWS - 100), 30)) for r in fetch(off)]
    seen, ok = set(), []
    for r in rows:
        t = r["text"].strip()
        if t in seen:
            continue
        seen.add(t)
        if r["row_idx"] in REAL_SPAM:
            continue
        if max(r[k] for k in KEYS) > 0.1 or not 60 <= len(t) <= 700 or PII.search(t) or len(URL.sub("", t).strip()) < 40:
            continue
        ok.append(r)
    linked = [r for r in ok if URL.search(r["text"])]
    money = [r for r in ok if not URL.search(r["text"]) and MONEY.search(r["text"])]
    rest = [r for r in ok if r not in linked and r not in money]
    ham = linked + money + random.Random(11).sample(rest, 200 - len(linked) - len(money))
    spam = [r for r in rows if r["row_idx"] in REAL_SPAM]
    with open(a.out, "w", encoding="utf-8") as f:
        for label, group in (("ham", ham), ("spam", spam)):
            for r in group:
                if r["row_idx"] in MANUAL_DROP:
                    continue
                f.write(json.dumps({"dataset": "google/civil_comments", "revision": REVISION, "split": "train",
                                    "row_idx": r["row_idx"], "text": r["text"], "label": label,
                                    **{k: r[k] for k in KEYS}}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
