"""Providers. Each turns one comment into a prediction:

    {"label": "spam"|"ham", "category": str|None, "reason": str|None,
     "input_tokens": int, "output_tokens": int, "latency_ms": float, "error": str|None}

LLM providers all get the same prompt (csb/prompt.py). API keys come from environment variables
only. Nothing here runs at import time, and no paid API is called unless you select that provider.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from typing import Callable

from . import rules
from .prompt import SYSTEM_PROMPT, ParseError, parse_output, user_message
from .schema import CATEGORIES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_models() -> dict:
    with open(os.path.join(ROOT, "config", "models.json"), encoding="utf-8") as f:
        return json.load(f)["models"]


class MissingKey(RuntimeError):
    pass


def _env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise MissingKey(f"set {name} in the environment to use this provider")
    return v


def _post_json(url: str, headers: dict, body: dict, timeout: float = 60.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URLs)
        return json.loads(resp.read().decode())


class Provider:
    name = "base"
    kind = "baseline"  # 'baseline' | 'llm' | 'trained'
    model = ""
    needs_training = False

    def fit(self, items: list[dict]) -> None:  # only trained providers use this
        pass

    def predict(self, item: dict) -> dict:
        raise NotImplementedError


def _blank(label="ham", category=None, reason=None, error=None, inp=0, out=0, ms=0.0) -> dict:
    return {"label": label, "category": category, "reason": reason, "input_tokens": inp,
            "output_tokens": out, "latency_ms": ms, "error": error}


# ---------------- offline baselines ----------------
class RulesProvider(Provider):
    """Discuss rules v1 at Discuss's own flag threshold (spam_score >= 70)."""
    name, kind, model = "rules", "baseline", "discuss-rules-v1@70"
    threshold = rules.SPAM_THRESHOLD

    def predict(self, item):
        t0 = time.perf_counter()
        r = rules.classify(item["text"], self.threshold)
        return _blank(r["label"], r["category"], r["reason"], ms=(time.perf_counter() - t0) * 1000)


class RulesAnyProvider(RulesProvider):
    """Same rules, but any fired spam signal (spam_score > 10) counts as spam."""
    name, model, threshold = "rules-any", "discuss-rules-v1@11", 11


class MockProvider(Provider):
    """Deterministic sanity check. Hashes the text into a coin flip and fake token counts.
    It ignores content, so it should score near chance. If it doesn't, the harness is broken."""
    name, kind, model = "mock", "baseline", "mock-coinflip-v1"

    def predict(self, item):
        d = hashlib.sha256(item["text"].encode()).digest()
        spam = d[0] % 2 == 1
        cat = CATEGORIES[d[1] % len(CATEGORIES)] if spam else None
        return _blank("spam" if spam else "ham", cat, "Mock prediction (coin flip on a text hash)." if spam else None,
                      inp=300 + len(item["text"]) // 4, out=40, ms=0.0)


def _hash_features(text: str, dim: int) -> dict[int, float]:
    toks = re.findall(r"[^\W_]+|https?://|www\.|[^\w\s]", text.lower())
    grams = toks + [a + " " + b for a, b in zip(toks, toks[1:])]
    v: dict[int, float] = {}
    for g in grams:
        h = int.from_bytes(hashlib.md5(g.encode()).digest()[:4], "little")
        v[h % dim] = v.get(h % dim, 0.0) + 1.0
    n = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / n for k, x in v.items()}


class LogReg:
    """Plain L2-regularised logistic regression on sparse or dense features (no numpy)."""

    def __init__(self, epochs=60, lr=0.5, l2=1e-4):
        self.epochs, self.lr, self.l2 = epochs, lr, l2
        self.w: dict[int, float] = {}
        self.b = 0.0

    @staticmethod
    def _as_sparse(x) -> dict[int, float]:
        return x if isinstance(x, dict) else {i: v for i, v in enumerate(x) if v}

    def fit(self, X, y):
        X = [self._as_sparse(x) for x in X]
        for _ in range(self.epochs):
            for x, t in zip(X, y):
                p = self.prob(x)
                g = p - t
                for k, v in x.items():
                    self.w[k] = self.w.get(k, 0.0) * (1 - self.lr * self.l2) - self.lr * g * v
                self.b -= self.lr * g
        return self

    def prob(self, x) -> float:
        x = self._as_sparse(x)
        z = self.b + sum(self.w.get(k, 0.0) * v for k, v in x.items())
        return 1 / (1 + math.exp(-max(-35, min(35, z))))


class BowLogRegProvider(Provider):
    """Offline, free baseline: hashed bag-of-words + bigrams into logistic regression.
    Trained on the dev split, scored on test. Gives a label only; no category or reason."""
    name, kind, model, needs_training = "bow-logreg", "trained", "hashed-bow-2gram-logreg", True

    def __init__(self, dim=2 ** 18):
        self.dim, self.clf = dim, LogReg()

    def fit(self, items):
        self.clf.fit([_hash_features(i["text"], self.dim) for i in items], [1 if i["label"] == "spam" else 0 for i in items])

    def predict(self, item):
        t0 = time.perf_counter()
        p = self.clf.prob(_hash_features(item["text"], self.dim))
        return _blank("spam" if p >= 0.5 else "ham", ms=(time.perf_counter() - t0) * 1000)


class EmbedLogRegProvider(Provider):
    """Embedding + logistic regression. Default embedder is Workers AI @cf/baai/bge-m3 (paid, needs
    CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN). Tests inject a fake embedder."""
    name, kind, needs_training = "embed-logreg", "trained", True

    def __init__(self, model="@cf/baai/bge-m3", embed: Callable[[list[str]], tuple[list[list[float]], int]] | None = None):
        self.model = model
        self.embed = embed or self._workers_ai_embed
        self.clf = LogReg(epochs=200, lr=0.2)

    def _workers_ai_embed(self, texts):
        acct, tok = _env("CLOUDFLARE_ACCOUNT_ID"), _env("CLOUDFLARE_API_TOKEN")
        url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{self.model}"
        data = _post_json(url, {"authorization": f"Bearer {tok}"}, {"text": texts})
        res = data.get("result", {})
        # Token usage is not always returned; estimate ~4 chars/token so cost stays an estimate, labelled as such.
        used = (res.get("usage") or {}).get("prompt_tokens") or sum(len(t) for t in texts) // 4
        return res["data"], int(used)

    def fit(self, items):
        X = []
        for i in range(0, len(items), 50):
            vecs, _ = self.embed([x["text"] for x in items[i:i + 50]])
            X += vecs
        self.clf.fit(X, [1 if i["label"] == "spam" else 0 for i in items])

    def predict(self, item):
        t0 = time.perf_counter()
        try:
            vecs, used = self.embed([item["text"]])
        except MissingKey:
            raise
        except Exception as ex:  # network/API errors count as errors, not crashes
            return _blank(error=f"{type(ex).__name__}: {ex}", ms=(time.perf_counter() - t0) * 1000)
        p = self.clf.prob(vecs[0])
        return _blank("spam" if p >= 0.5 else "ham", inp=used, ms=(time.perf_counter() - t0) * 1000)


# ---------------- LLM providers ----------------
class LLMProvider(Provider):
    kind = "llm"
    max_tokens = 200

    def __init__(self, model: str, transport: Callable[[dict], dict] | None = None):
        self.model = model
        self.transport = transport  # tests inject a fake; default does a real HTTPS call

    def request(self, item) -> tuple[str, int, int]:
        raise NotImplementedError

    def predict(self, item):
        t0 = time.perf_counter()
        try:
            raw, inp, out = self.request(item)
        except MissingKey:
            raise
        except Exception as ex:
            return _blank(error=f"request_failed: {type(ex).__name__}", ms=(time.perf_counter() - t0) * 1000)
        ms = (time.perf_counter() - t0) * 1000
        try:
            p = parse_output(raw)
        except ParseError as ex:
            # Fail open (ham), like Discuss falls back rather than blocking a post. Counted as an error.
            return _blank(error=f"parse_error: {ex}", inp=inp, out=out, ms=ms)
        return _blank(p["label"], p["category"], p["reason"], inp=inp, out=out, ms=ms)


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    url = "https://api.anthropic.com/v1/messages"
    version = "2026-10-21"

    def request(self, item):
        body = {"model": self.model, "max_tokens": self.max_tokens, "temperature": 0, "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_message(item["text"], item.get("page_context"))}]}
        if self.transport:
            data = self.transport(body)
        else:
            data = _post_json(self.url, {"x-api-key": _env("ANTHROPIC_API_KEY"), "anthropic-version": self.version}, body)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage", {})
        return text, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))


class OpenAICompatProvider(LLMProvider):
    """Workers AI, Fireworks, Groq and Mistral all expose OpenAI-style chat completions."""
    key_env = ""

    def endpoint(self) -> str:
        raise NotImplementedError

    def request(self, item):
        body = {"model": self.model, "max_tokens": self.max_tokens, "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                             {"role": "user", "content": user_message(item["text"], item.get("page_context"))}]}
        if self.transport:
            data = self.transport(body)
        else:
            data = _post_json(self.endpoint(), {"authorization": f"Bearer {_env(self.key_env)}"}, body)
        text = data["choices"][0]["message"].get("content") or ""
        u = data.get("usage", {})
        return text, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))


class WorkersAIProvider(OpenAICompatProvider):
    name, key_env = "workers-ai", "CLOUDFLARE_API_TOKEN"

    def endpoint(self):
        return f"https://api.cloudflare.com/client/v4/accounts/{_env('CLOUDFLARE_ACCOUNT_ID')}/ai/v1/chat/completions"


class FireworksProvider(OpenAICompatProvider):
    name, key_env = "fireworks", "FIREWORKS_API_KEY"

    def endpoint(self):
        return "https://api.fireworks.ai/inference/v1/chat/completions"


class GroqProvider(OpenAICompatProvider):
    name, key_env = "groq", "GROQ_API_KEY"

    def endpoint(self):
        return "https://api.groq.com/openai/v1/chat/completions"


class MistralProvider(OpenAICompatProvider):
    name, key_env = "mistral", "MISTRAL_API_KEY"

    def endpoint(self):
        return "https://api.mistral.ai/v1/chat/completions"


LLM_CLASSES = {c.name: c for c in (AnthropicProvider, WorkersAIProvider, FireworksProvider, GroqProvider, MistralProvider)}
OFFLINE = {"rules": RulesProvider, "rules-any": RulesAnyProvider, "mock": MockProvider, "bow-logreg": BowLogRegProvider}


def make_provider(run_id: str) -> Provider:
    """run_id is a key in config/models.json (e.g. 'haiku-5.5') or an offline baseline name."""
    if run_id in OFFLINE:
        return OFFLINE[run_id]()
    models = load_models()
    if run_id not in models:
        raise KeyError(f"unknown provider/model '{run_id}'. Known: {sorted(OFFLINE) + sorted(models)}")
    m = models[run_id]
    if m["provider"] == "embed-logreg":
        return EmbedLogRegProvider(model=m["model"])
    return LLM_CLASSES[m["provider"]](model=m["model"])
