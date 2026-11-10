"""Rule-based baseline: a faithful Python port of Discuss's rules v1 (discuss/src/rules.ts).

Deterministic heuristics, NOT AI and not a trained classifier. Discuss flags a comment for
moderators when spam_score >= 70; the `rules` run uses that threshold. The `rules-any` run calls a
comment spam when any spam signal fired at all (spam_score > 10, the starting value).
The category mapping below is benchmark-only (rules v1 does not predict categories).
"""
from __future__ import annotations

import re

SPAM_THRESHOLD = 70
_WORD = re.compile(r"[^\W_]+", re.UNICODE)  # Unicode letters and numbers, like [\p{L}\p{N}]+
_URL = re.compile(r"https?://[^\s]+|www\.[^\s]+", re.I)
_PHRASE = re.compile(r"\b(?:buy now|click here|free money|limited time|crypto giveaway|viagra)\b")
_REPEAT_CHAR = re.compile(r"(\S)\1{4,}")
_REPEAT_WORD = re.compile(r"\b([^\W_]+)(?:\s+\1){2,}\b", re.I | re.UNICODE)


def _clamp(n: float) -> int:
    # JS Math.round rounds .5 up; scores here are integers already, so plain int is exact.
    return max(0, min(100, int(round(n))))


def _js_len(s: str) -> int:
    """String length as JavaScript counts it (UTF-16 code units), so emoji count as 2 like in rules.ts."""
    return len(s.encode("utf-16-le")) // 2


def rule_based_score(text: str) -> dict:
    body = text.strip()
    words = _WORD.findall(body)
    quality, spam = 50, 10
    reasons: list[str] = []
    if _js_len(body) < 30 or len(words) < 5:
        quality -= 30
        reasons.append("short")
    elif _js_len(body) >= 180 and len(words) >= 35:
        quality += 30
        reasons.append("substantial")
    elif _js_len(body) >= 80 and len(words) >= 15:
        quality += 15
        reasons.append("developed")
    urls = len(_URL.findall(body))
    if urls:
        spam += min(45, urls * 15)
        quality -= min(30, urls * 5)
        reasons.append("urls")
    phrases = set(_PHRASE.findall(body.lower()))
    if phrases:
        spam += min(80, len(phrases) * 35)
        quality -= min(60, len(phrases) * 20)
        reasons.append("spam-phrase")
    letters = [c for c in body if c.isalpha()]
    upper = [c for c in letters if c.isupper()]
    if len(letters) >= 12 and len(upper) / len(letters) >= 0.7:
        spam += 25
        quality -= 20
        reasons.append("caps")
    if _REPEAT_CHAR.search(body):
        spam += 25
        quality -= 15
        reasons.append("repeated-chars")
    if _REPEAT_WORD.search(body):
        spam += 25
        quality -= 15
        reasons.append("repeated-words")
    return {"quality_score": _clamp(quality), "spam_score": _clamp(spam), "reasons": reasons}


_REASON_TEXT = {
    "urls": "contains links",
    "spam-phrase": "uses a listed spam phrase",
    "caps": "mostly capital letters",
    "repeated-chars": "repeats a character many times",
    "repeated-words": "repeats a word several times in a row",
}


def classify(text: str, threshold: int = SPAM_THRESHOLD) -> dict:
    r = rule_based_score(text)
    spam = r["spam_score"] >= threshold
    category = None
    if spam:
        if "repeated-chars" in r["reasons"] or "repeated-words" in r["reasons"]:
            category = "repetitive_flood"
        elif "urls" in r["reasons"]:
            category = "link_seo"
        else:
            category = "other"
    fired = [_REASON_TEXT[x] for x in r["reasons"] if x in _REASON_TEXT]
    reason = ("Rule-based: " + ", ".join(fired) + f" (spam score {r['spam_score']}).") if spam else None
    return {"label": "spam" if spam else "ham", "category": category, "reason": reason,
            "spam_score": r["spam_score"], "rules": r["reasons"]}
