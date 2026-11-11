"""Providers. Each turns one comment into a prediction:

    {"label": "spam"|"ham", "category": str|None, "reason": str|None,
     "input_tokens": int, "output_tokens": int, "latency_ms": float, "error": str|None}

LLM providers all get the same prompt for a given prompt version (prompts/vN.txt, csb/prompt.py). API keys come from environment variables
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
from .prompt import DEFAULT_PROMPT, ParseError, parse_output, system_prompt, user_message
from .schema import CATEGORIES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_openrouter_config() -> dict:
    with open(os.path.join(ROOT, "config", "openrouter_models.json"), encoding="utf-8") as f:
        return json.load(f)


def load_models() -> dict:
    with open(os.path.join(ROOT, "config", "models.json"), encoding="utf-8") as f:
        models = json.load(f)["models"]
    models.update(load_openrouter_config()["models"])
    return models


def openrouter_suite_ids() -> list[str]:
    return list(load_openrouter_config()["models"])


class MissingKey(RuntimeError):
    pass


def _env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise MissingKey(f"set {name} in the environment to use this provider")
    return v


def _post_json(url: str, headers: dict, body: dict, timeout: float = 60.0, urlopen=None) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    opener = urlopen or urllib.request.urlopen
    with opener(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URLs)
        return json.loads(resp.read().decode())


class FatalProviderError(RuntimeError):
    """Stop a paid run: auth failure, out of credits, or a missing model."""


def _retry_after_seconds(headers, default: float) -> float:
    raw = None
    if headers is not None:
        raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return default


def _post_json_retry(url: str, headers: dict, body: dict, timeout: float = 60.0,
                     retries: int = 6, sleep=time.sleep, urlopen=None) -> dict:
    """POST JSON with exponential backoff on 429/5xx and transient network errors."""
    opener = urlopen or urllib.request.urlopen
    delay = 1.0
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"content-type": "application/json", **headers})
        try:
            with opener(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URLs)
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as ex:
            last = ex
            detail = ""
            try:
                detail = ex.read().decode()[:300]
            except Exception:
                pass
            if ex.code in (401, 402, 403, 404):
                raise FatalProviderError(f"HTTP {ex.code}: {detail or ex.reason}") from ex
            if ex.code in (429, 502, 503, 529) and attempt < retries:
                sleep(_retry_after_seconds(ex.headers, delay))
                delay = min(delay * 2, 60.0)
                continue
            raise
        except (TimeoutError, urllib.error.URLError) as ex:
            last = ex
            if attempt < retries:
                sleep(delay)
                delay = min(delay * 2, 60.0)
                continue
            raise
    raise last  # pragma: no cover


class Provider:
    name = "base"
    kind = "baseline"  # 'baseline' | 'llm' | 'trained'
    model = ""
    needs_training = False

    def fit(self, items: list[dict]) -> None:  # only trained providers use this
        pass

    def predict(self, item: dict) -> dict:
        raise NotImplementedError


def _blank(label="ham", category=None, reason=None, error=None, inp=0, out=0, ms=0.0,
           cost_usd=None, cost_source=None, **extra) -> dict:
    rec = {"label": label, "category": category, "reason": reason, "input_tokens": inp,
           "output_tokens": out, "latency_ms": ms, "error": error,
           "cost_usd": cost_usd, "cost_source": cost_source}
    rec.update({k: v for k, v in extra.items() if v is not None})
    return rec


def cost_from_price(inp: int, out: int, price: dict | None) -> float | None:
    if not price:
        return None
    return (inp * price["input"] + out * price["output"]) / 1e6


def attach_cost(rec: dict, reported, price: dict | None) -> dict:
    """Prefer a provider-reported USD cost; otherwise compute from config prices."""
    if reported is not None:
        try:
            rec["cost_usd"] = float(reported)
            rec["cost_source"] = "openrouter_usage"
            return rec
        except (TypeError, ValueError):
            pass
    computed = cost_from_price(rec.get("input_tokens", 0), rec.get("output_tokens", 0), price)
    if computed is not None:
        rec["cost_usd"] = computed
        rec["cost_source"] = "config_price"
    return rec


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
    # 200 truncated reasoning models (Haiku 5.5 thinks adaptively; gpt-oss always reasons) mid-JSON.
    # Non-reasoning answers are ~25-70 tokens, so 512 is ample headroom; per-model overrides in config.
    max_tokens = 512

    def __init__(self, model: str, transport: Callable[[dict], dict] | None = None,
                 prompt_version: str = DEFAULT_PROMPT, max_tokens: int | None = None):
        self.model = model
        self.transport = transport  # tests inject a fake; default does a real HTTPS call
        self.prompt_version = prompt_version
        self.system_prompt = system_prompt(prompt_version)
        if max_tokens:
            self.max_tokens = int(max_tokens)

    def request(self, item) -> tuple:
        """Return (text, input_tokens, output_tokens[, reported_cost_usd[, meta]]).
        meta may hold finish_reason ('length' = hit max_tokens) and reasoning_tokens."""
        raise NotImplementedError

    def predict(self, item):
        t0 = time.perf_counter()
        try:
            result = self.request(item)
            raw, inp, out = result[0], result[1], result[2]
            reported_cost = result[3] if len(result) > 3 else None
            meta = (result[4] if len(result) > 4 else None) or {}
        except MissingKey:
            raise
        except FatalProviderError:
            raise
        except Exception as ex:
            code = getattr(ex, "code", None)
            return _blank(error=f"request_failed: {type(ex).__name__}{f' {code}' if code else ''}",
                          ms=(time.perf_counter() - t0) * 1000)
        ms = (time.perf_counter() - t0) * 1000
        price = getattr(self, "price", None)
        finish = meta.get("finish_reason")
        extra = {"finish_reason": finish, "reasoning_tokens": meta.get("reasoning_tokens"),
                 "cached_tokens": meta.get("cached_tokens"), "cache_write_tokens": meta.get("cache_write_tokens"),
                 "provider_served": meta.get("provider_served")}
        try:
            p = parse_output(raw)
        except ParseError as ex:
            # Fail open (ham), like Discuss falls back rather than blocking a post. Counted as an error,
            # and metrics report error rate and answered-only scores separately (csb/metrics.py).
            kind = "truncated" if finish in ("length", "max_tokens") else "parse_error"
            return attach_cost(_blank(error=f"{kind}: {ex}", inp=inp, out=out, ms=ms,
                                      raw_output=(raw or "")[:300], **extra), reported_cost, price)
        return attach_cost(_blank(p["label"], p["category"], p["reason"], inp=inp, out=out, ms=ms,
                                  score=p.get("score"), **extra), reported_cost, price)


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    url = "https://api.anthropic.com/v1/messages"
    version = "2026-10-21"

    def request(self, item):
        body = {"model": self.model, "max_tokens": self.max_tokens, "temperature": 0, "system": self.system_prompt,
                "messages": [{"role": "user", "content": user_message(item["text"], item.get("page_context"))}]}
        if self.transport:
            data = self.transport(body)
        else:
            data = _post_json(self.url, {"x-api-key": _env("ANTHROPIC_API_KEY"), "anthropic-version": self.version}, body)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage", {})
        return text, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0)), None, {"finish_reason": data.get("stop_reason")}


class OpenAICompatProvider(LLMProvider):
    """Workers AI, Fireworks, Groq and Mistral all expose OpenAI-style chat completions."""
    key_env = ""

    def endpoint(self) -> str:
        raise NotImplementedError

    def request(self, item):
        body = {"model": self.model, "max_tokens": self.max_tokens, "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": self.system_prompt},
                             {"role": "user", "content": user_message(item["text"], item.get("page_context"))}]}
        if self.transport:
            data = self.transport(body)
        else:
            data = _post_json(self.endpoint(), {"authorization": f"Bearer {_env(self.key_env)}"}, body)
        text = data["choices"][0]["message"].get("content") or ""
        u = data.get("usage", {})
        finish = ((data.get("choices") or [{}])[0] or {}).get("finish_reason")
        return text, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)), None, {"finish_reason": finish}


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


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_REFERER = "https://github.com/pragmaticsc/comment-spam-bench"
OPENROUTER_TITLE = "comment-spam-bench"


class OpenRouterProvider(LLMProvider):
    """OpenRouter Chat Completions. One API key, many models. Keys from OPENROUTER_API_KEY only."""
    name = "openrouter"
    key_env = "OPENROUTER_API_KEY"

    def __init__(self, model: str, pinned_provider: str | None = None, allow_fallbacks: bool = False,
                 response_format: str | None = "json_object", extra_body: dict | None = None,
                 price: dict | None = None, transport: Callable | None = None,
                 sleep=time.sleep, urlopen=None, reasoning: dict | None = None,
                 prompt_version: str = DEFAULT_PROMPT, max_tokens: int | None = None,
                 cache: bool = False, cache_control: dict | None = None, session_id: str | None = None):
        super().__init__(model, transport=transport, prompt_version=prompt_version, max_tokens=max_tokens)
        # Prompt caching (--cache). session_id keeps OpenRouter's sticky routing on one cache; hosts with
        # implicit caching need nothing else. cache_control (Anthropic) is sent top-level only when caching.
        self.cache = bool(cache)
        self.cache_control = dict(cache_control) if (cache and cache_control) else None
        self.session_id = session_id if cache else None
        self.reasoning = dict(reasoning) if reasoning else None
        self.pinned_provider = pinned_provider
        self.allow_fallbacks = allow_fallbacks
        self.response_format = response_format
        self.extra_body = dict(extra_body or {})
        self.price = price
        self.sleep = sleep
        self.urlopen = urlopen

    def headers(self, require_key: bool = True) -> dict:
        if require_key:
            token = _env(self.key_env)
        else:
            token = os.environ.get(self.key_env, "").strip() or "test-key"
        return {
            "authorization": f"Bearer {token}",
            "HTTP-Referer": OPENROUTER_REFERER,
            "Referer": OPENROUTER_REFERER,
            "X-Title": OPENROUTER_TITLE,
            "X-OpenRouter-Title": OPENROUTER_TITLE,
        }

    def build_body(self, item: dict) -> dict:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": user_message(item["text"], item.get("page_context"))},
            ],
            "provider": {"allow_fallbacks": self.allow_fallbacks},
        }
        if self.pinned_provider:
            body["provider"]["order"] = [self.pinned_provider]
        if self.reasoning:
            # OpenRouter's unified reasoning control, e.g. {"enabled": false} or {"effort": "minimal"}.
            body["reasoning"] = dict(self.reasoning)
        if self.response_format == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "comment_spam_label",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string", "enum": ["spam", "ham"]},
                            "category": {"type": ["string", "null"], "enum": list(CATEGORIES) + [None]},
                            "reason": {"type": ["string", "null"]},
                        },
                        "required": ["label", "category", "reason"],
                        "additionalProperties": False,
                    },
                },
            }
        elif self.response_format:
            body["response_format"] = {"type": self.response_format}
        if self.session_id:
            body["session_id"] = self.session_id
        if self.cache_control:
            # Explicit breakpoint on the static system prompt only. Top-level automatic
            # cache_control would land on the last block (the unique comment) and miss.
            body["messages"][0] = {
                "role": "system",
                "content": [{
                    "type": "text",
                    "text": self.system_prompt,
                    "cache_control": dict(self.cache_control),
                }],
            }
        body.update(self.extra_body)
        return body

    def request(self, item):
        body = self.build_body(item)
        if self.transport:
            try:
                data = self.transport(body, self.headers(require_key=False))
            except TypeError:
                data = self.transport(body)
        else:
            data = _post_json_retry(OPENROUTER_URL, self.headers(require_key=True), body,
                                    sleep=self.sleep, urlopen=self.urlopen)
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        if isinstance(text, list):
            text = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in text)
        u = data.get("usage") or {}
        inp = int(u.get("prompt_tokens") or 0)
        out = int(u.get("completion_tokens") or 0)
        cost = u.get("cost")
        if cost is not None:
            cost = float(cost)
        ptd = u.get("prompt_tokens_details") or {}
        meta = {"finish_reason": choice.get("finish_reason"),
                "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                "cached_tokens": int(ptd.get("cached_tokens") or 0),
                "cache_write_tokens": int(ptd.get("cache_write_tokens") or 0),
                "provider_served": data.get("provider")}
        return text, inp, out, cost, meta


LLM_CLASSES = {c.name: c for c in (AnthropicProvider, WorkersAIProvider, FireworksProvider, GroqProvider, MistralProvider)}
OFFLINE = {"rules": RulesProvider, "rules-any": RulesAnyProvider, "mock": MockProvider, "bow-logreg": BowLogRegProvider}



def _cache_control_for(m: dict, cache: bool) -> dict | None:
    """Anthropic needs an explicit breakpoint; implicit hosts cache without one."""
    if not cache:
        return None
    cc = (m.get("cache") or {}).get("cache_control")
    if cc:
        return dict(cc)
    if str(m.get("slug") or "").startswith("anthropic/"):
        return {"type": "ephemeral"}
    return None


def make_provider(run_id: str, prompt_version: str = DEFAULT_PROMPT, cache: bool = False) -> Provider:
    """run_id is a key in config/models.json, config/openrouter_models.json, or an offline baseline name.
    prompt_version selects prompts/<version>.txt for LLM providers (ignored by baselines)."""
    if run_id in OFFLINE:
        return OFFLINE[run_id]()
    models = load_models()
    if run_id not in models:
        raise KeyError(f"unknown provider/model '{run_id}'. Known: {sorted(OFFLINE) + sorted(models)}")
    m = models[run_id]
    if m["provider"] == "embed-logreg":
        return EmbedLogRegProvider(model=m["model"])
    if m["provider"] == "openrouter":
        price = {"input": m["input"], "output": m["output"]} if "input" in m else None
        return OpenRouterProvider(
            model=m["slug"],
            pinned_provider=m.get("pinned_provider"),
            allow_fallbacks=bool(m.get("allow_fallbacks", False)),
            response_format=m.get("response_format", "json_object"),
            extra_body=m.get("extra_body"),
            price=price,
            reasoning=m.get("reasoning"),
            max_tokens=m.get("max_tokens"),
            prompt_version=prompt_version,
            cache=cache,
            cache_control=_cache_control_for(m, cache),
            session_id=f"csb-{run_id}-{prompt_version}" if cache else None,
        )
    return LLM_CLASSES[m["provider"]](model=m["model"], prompt_version=prompt_version, max_tokens=m.get("max_tokens"))
