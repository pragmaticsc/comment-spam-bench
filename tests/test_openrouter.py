"""OpenRouter provider and suite CLI. All HTTP is stubbed; these tests must never call the network."""
from __future__ import annotations

import io
from pathlib import Path
import json
import os
import urllib.error

import pytest

from csb.prompt import SYSTEM_PROMPT
from csb.providers import (
    OPENROUTER_REFERER, OPENROUTER_TITLE, OPENROUTER_URL, FatalProviderError, OpenRouterProvider,
    _post_json_retry, load_openrouter_config, load_models, make_provider, openrouter_suite_ids,
)
from csb.run import SpendLimitExceeded, SpendTracker, UnusualCostError, evaluate, load_prices, main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(ROOT, "data", "v0", "seed.jsonl")


@pytest.fixture(autouse=True)
def no_real_openrouter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")

    def blocked(*_a, **_k):
        raise AssertionError("test tried to make a real HTTP call")

    monkeypatch.setattr("urllib.request.urlopen", blocked)


@pytest.fixture
def items():
    from csb.schema import load_jsonl
    return load_jsonl(SEED)[0]


def _ok_body(cost=0.000012, text='{"label":"ham","category":null,"reason":null}', inp=310, out=22):
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {"prompt_tokens": inp, "completion_tokens": out, "cost": cost},
    }


def test_openrouter_suite_config_is_complete():
    cfg = load_openrouter_config()
    assert cfg["checked"] == "2026-11-11"
    assert cfg["source"].startswith("https://openrouter.ai/api/v1/models")
    ids = openrouter_suite_ids()
    required = {
        "or-haiku-5.5", "or-gemma-4-26b", "or-llama-3.1-8b", "or-llama-3.2-3b",
        "or-gpt-oss-20b", "or-ministral-3-3b", "or-nemotron-3.5-lightning",
        "or-gemini-2.5-flash-lite",
    }
    assert required <= set(ids)
    assert "or-mistral-nemo" in ids  # extra cheap capable model
    models = load_models()
    prices = load_prices()["prices"]
    for rid, m in cfg["models"].items():
        assert m["provider"] == "openrouter"
        assert m["slug"] and "/" in m["slug"]
        assert m["env"] == ["OPENROUTER_API_KEY"]
        assert m["allow_fallbacks"] is False
        assert m["input"] >= 0 and m["output"] >= 0
        assert rid in models and rid in prices
        prov = make_provider(rid)
        assert isinstance(prov, OpenRouterProvider)
        assert prov.model == m["slug"]
        assert prov.pinned_provider == m.get("pinned_provider")
        assert prov.response_format == m.get("response_format", "json_object")
    assert cfg["unavailable"] == []


def test_openrouter_request_shape_and_usage_cost(items):
    seen = {}

    def transport(body, headers=None):
        seen["body"] = body
        seen["headers"] = headers
        return _ok_body(cost=0.000015)

    prov = OpenRouterProvider(
        "anthropic/claude-haiku-5.5", pinned_provider="anthropic", allow_fallbacks=False,
        transport=transport, price={"input": 0.10, "output": 0.50},
    )
    rec = prov.predict(items[0])
    assert rec["error"] is None and rec["label"] == "ham"
    assert rec["input_tokens"] == 310 and rec["output_tokens"] == 22
    assert rec["cost_usd"] == 0.000015 and rec["cost_source"] == "openrouter_usage"
    body, headers = seen["body"], seen["headers"]
    assert body["model"] == "anthropic/claude-haiku-5.5"
    assert body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert body["provider"] == {"order": ["anthropic"], "allow_fallbacks": False}
    assert body["messages"][0]["content"] == SYSTEM_PROMPT
    assert headers["HTTP-Referer"] == OPENROUTER_REFERER
    assert headers["X-Title"] == OPENROUTER_TITLE
    assert headers["X-OpenRouter-Title"] == OPENROUTER_TITLE
    assert headers["authorization"] == "Bearer test-key-not-real"


def test_openrouter_omits_response_format_when_configured(items):
    seen = {}

    def transport(body, headers=None):
        seen["body"] = body
        return _ok_body(cost=None)

    prov = OpenRouterProvider(
        "meta-llama/llama-3.2-3b-instruct", pinned_provider="parasail/bf16",
        response_format=None, transport=transport, price={"input": 0.05, "output": 0.33},
    )
    rec = prov.predict(items[0])
    assert "response_format" not in seen["body"]
    assert seen["body"]["provider"]["order"] == ["parasail/bf16"]
    assert rec["cost_source"] == "config_price"
    expected = (310 * 0.05 + 22 * 0.33) / 1e6
    assert abs(rec["cost_usd"] - expected) < 1e-12


def test_openrouter_llama32_config_omits_response_format():
    p = make_provider("or-llama-3.2-3b")
    assert p.response_format is None
    body = p.build_body({"text": "hi", "page_context": None})
    assert "response_format" not in body


def test_retry_on_429_then_success():
    calls = {"n": 0}
    sleeps = []

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        assert req.full_url == "https://example.test/chat"
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests",
                {"Retry-After": "0.01"}, io.BytesIO(b'{"error":"rate"}'),
            )
        class Resp:
            def read(self):
                return json.dumps(_ok_body()).encode()
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        return Resp()

    data = _post_json_retry(
        "https://example.test/chat", {"authorization": "Bearer x"}, {"model": "m"},
        retries=3, sleep=lambda s: sleeps.append(s), urlopen=fake_urlopen,
    )
    assert calls["n"] == 2
    assert sleeps == [0.01]
    assert data["usage"]["prompt_tokens"] == 310


def test_fatal_http_codes_are_not_retried():
    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            "https://example.test/chat", 402, "Payment Required",
            {}, io.BytesIO(b'{"error":"no credits"}'),
        )
    with pytest.raises(FatalProviderError, match="HTTP 402"):
        _post_json_retry("https://example.test/chat", {}, {}, retries=3, sleep=lambda s: None, urlopen=fake_urlopen)


def test_spend_cap_aborts_and_partial_results_are_written(items, tmp_path):
    calls = {"n": 0}

    def transport(body, headers=None):
        calls["n"] += 1
        return _ok_body(cost=0.0004)

    prov = OpenRouterProvider("anthropic/claude-haiku-5.5", transport=transport)
    path = str(tmp_path / "run.json")
    tracker = SpendTracker(cap=0.0005, est_in=1, est_out=1)  # reserve is tiny; settle trips the cap
    rec = evaluate(
        prov, "or-haiku-5.5", items, "test", {"input": 0.10, "output": 0.50},
        limit=10, spend_tracker=tracker, write_path=path,
    )
    assert rec["aborted"]
    assert isinstance(rec["_abort_exc"], SpendLimitExceeded)
    assert rec["n_completed"] >= 1
    assert rec["n_completed"] < 10
    assert os.path.exists(path)
    saved = json.loads(Path(path).read_text())
    assert len(saved["predictions"]) == rec["n_completed"]
    # estimate-before-call: we should not have called once per requested item
    assert calls["n"] == rec["n_completed"] or calls["n"] == rec["n_completed"] + 1


def test_resume_skips_completed_items(items, tmp_path):
    path = str(tmp_path / "or-haiku-5.5__test.json")
    first_ids = [i["id"] for i in items if i["split"] == "test"][:3]
    # Seed a partial result file
    json.dump({
        "predictions": [
            {"id": first_ids[0], "label": "ham", "category": None, "reason": None,
             "input_tokens": 10, "output_tokens": 5, "latency_ms": 1, "error": None,
             "cost_usd": 0.00001, "cost_source": "openrouter_usage"},
            {"id": first_ids[1], "label": "spam", "category": "link_seo", "reason": "Link.",
             "input_tokens": 10, "output_tokens": 5, "latency_ms": 1, "error": None,
             "cost_usd": 0.00001, "cost_source": "openrouter_usage"},
        ]
    }, open(path, "w"))
    called = []

    def transport(body, headers=None):
        called.append(1)
        return _ok_body()

    prov = OpenRouterProvider("anthropic/claude-haiku-5.5", transport=transport)
    rec = evaluate(
        prov, "or-haiku-5.5", items, "test", {"input": 0.10, "output": 0.50},
        limit=4, resume=True, write_path=path,
    )
    assert rec["n_resumed"] == 2
    assert rec["n_completed"] == 4
    assert rec["aborted"] is None
    assert len(called) == 2  # only the two missing items
    assert rec["predictions"][0]["id"] == first_ids[0]
    assert rec["predictions"][0]["cost_usd"] == 0.00001


def test_unusual_cost_stops(items, tmp_path):
    def transport(body, headers=None):
        return _ok_body(cost=1.25)  # clearly not a per-comment USD figure

    prov = OpenRouterProvider("anthropic/claude-haiku-5.5", transport=transport)
    rec = evaluate(
        prov, "or-haiku-5.5", items, "test", {"input": 0.10, "output": 0.50},
        limit=5, spend_tracker=SpendTracker(cap=2.0), write_path=str(tmp_path / "r.json"),
    )
    assert isinstance(rec["_abort_exc"], UnusualCostError)
    assert rec["n_completed"] == 0


def test_cli_suite_requires_allow_paid_and_key(tmp_path, monkeypatch):
    assert main(["--suite", "openrouter", "--out", str(tmp_path)]) == 3
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert main(["--suite", "openrouter", "--allow-paid", "--out", str(tmp_path)]) == 4
    assert list(tmp_path.glob("or-*")) == []


def test_cli_suite_runs_with_stubbed_provider(tmp_path, monkeypatch, items):
    # Replace make_provider so the CLI never touches the network, even if a test
    # forgets to stub urlopen (the autouse fixture already blocks it).
    from csb import run as runmod

    def fake_make(run_id, prompt_version="v1", cache=False):
        def transport(body, headers=None):
            return _ok_body(cost=0.00001)
        cfg = load_openrouter_config()["models"][run_id]
        return OpenRouterProvider(
            cfg["slug"], pinned_provider=cfg.get("pinned_provider"),
            response_format=cfg.get("response_format", "json_object"),
            transport=transport, price={"input": cfg["input"], "output": cfg["output"]},
            prompt_version=prompt_version,
        )

    monkeypatch.setattr(runmod, "make_provider", fake_make)
    code = main([
        "--suite", "openrouter", "--allow-paid", "--split", "all", "--limit", "2",
        "--concurrency", "2", "--max-spend", "2", "--out", str(tmp_path),
    ])
    assert code == 0
    written = sorted(p.name for p in tmp_path.glob("or-*__all__v1.json"))
    expected = sorted(f"{rid}__all__v1.json" for rid in openrouter_suite_ids())
    assert written == expected
    one = json.loads((tmp_path / written[0]).read_text())
    assert one["metrics"]["n"] == 2
    assert one["usage"]["usd_total"] is not None
    assert (tmp_path / "LEADERBOARD.md").exists()


def test_concurrency_matches_sequential_labels(items):
    def transport(body, headers=None):
        return _ok_body(text='{"label":"spam","category":"link_seo","reason":"A link drop."}')

    a = OpenRouterProvider("anthropic/claude-haiku-5.5", transport=transport)
    b = OpenRouterProvider("anthropic/claude-haiku-5.5", transport=transport)
    ra = evaluate(a, "or-haiku-5.5", items, "test", None, limit=8, concurrency=1)
    rb = evaluate(b, "or-haiku-5.5", items, "test", None, limit=8, concurrency=4)
    assert [p["label"] for p in ra["predictions"]] == [p["label"] for p in rb["predictions"]]
    assert [p["id"] for p in ra["predictions"]] == [p["id"] for p in rb["predictions"]]


# ---- max_tokens / reasoning / truncation / prompt versions ----

def test_reasoning_and_max_tokens_from_config():
    haiku = make_provider("or-haiku-5.5")
    assert haiku.max_tokens >= 512
    assert haiku.build_body({"text": "hi", "page_context": None})["reasoning"] == {"enabled": False}
    oss = make_provider("or-gpt-oss-20b")
    body = oss.build_body({"text": "hi", "page_context": None})
    assert body["max_tokens"] >= 1024 and body["reasoning"]["effort"] in ("minimal", "low")
    llama = make_provider("or-llama-3.1-8b")
    assert "reasoning" not in llama.build_body({"text": "hi", "page_context": None})


def test_truncated_output_is_an_error_not_a_prediction():
    def transport(body, headers=None):
        return {"choices": [{"finish_reason": "length", "message": {"content": '{"label": "spam", "reason": "Cut'}}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 512, "cost": 0.0001,
                          "completion_tokens_details": {"reasoning_tokens": 480}}}

    p = OpenRouterProvider("x/y", transport=transport).predict({"text": "t", "page_context": None})
    assert p["error"].startswith("truncated:")
    assert p["label"] == "ham"  # fail-open, but flagged as an error
    assert p["reasoning_tokens"] == 480 and p["finish_reason"] == "length"
    assert p["raw_output"].startswith('{"label"')


def test_metrics_report_errors_separately():
    from csb.metrics import classification
    gold = [{"id": "a", "label": "spam", "category": "link_seo"}, {"id": "b", "label": "spam", "category": "link_seo"},
            {"id": "c", "label": "ham", "category": None, "provenance": "civil_comments_cc0"}]
    preds = [{"label": "spam", "category": "link_seo"}, {"label": "ham", "error": "truncated: x"}, {"label": "ham"}]
    m = classification(gold, preds)
    assert m["recall"] == 0.5  # errors as ham
    assert m["n_errors"] == 1 and abs(m["error_rate"] - 1 / 3) < 1e-9
    assert m["answered"]["recall"] == 1.0 and m["answered"]["n"] == 2
    assert m["fpr_ham_real"] == {"n": 1, "fpr": 0.0}


def test_prompt_versions_load_and_are_recorded(items, tmp_path):
    from csb.prompt import available_prompts, system_prompt
    vs = available_prompts()
    assert vs[0] == "v1" and system_prompt("v1") == SYSTEM_PROMPT
    for v in vs:
        sp = system_prompt(v)
        assert "untrusted" in sp.lower() and "{categories}" not in sp
    seen = {}

    def transport(body, headers=None):
        seen["sys"] = body["messages"][0]["content"]
        return _ok_body()

    last = vs[-1]
    prov = OpenRouterProvider("x/y", transport=transport, prompt_version=last)
    rec = evaluate(prov, "or-x", items, "dev", None, limit=1, write_path=str(tmp_path / "r.json"))
    assert seen["sys"] == system_prompt(last)
    assert rec["prompt_version"] == last and rec["max_tokens"] == prov.max_tokens


def test_resume_refuses_when_settings_changed(items, tmp_path):
    path = str(tmp_path / "r.json")
    first = [i["id"] for i in items if i["split"] == "test"][0]
    json.dump({"model": "x/y", "prompt_version": "v1", "max_tokens": 200, "reasoning": None,
               "predictions": [{"id": first, "label": "ham", "category": None, "reason": None, "error": None}]},
              open(path, "w"))
    prov = OpenRouterProvider("x/y", transport=lambda b, h=None: _ok_body())
    rec = evaluate(prov, "or-x", items, "test", None, limit=2, resume=True, write_path=path)
    assert rec["n_resumed"] == 0 and rec["n_completed"] == 2


# ---- prompt caching ----

def _ok_body_cache(cost=0.000008, text='{"label":"ham","category":null,"reason":null}',
                   inp=1900, out=22, cached=0, write=0):
    body = _ok_body(cost=cost, text=text, inp=inp, out=out)
    body["usage"]["prompt_tokens_details"] = {"cached_tokens": cached, "cache_write_tokens": write}
    body["provider"] = "anthropic"
    return body


def test_cache_request_shape_anthropic_system_block(items):
    seen = {}

    def transport(body, headers=None):
        seen["body"] = body
        return _ok_body_cache(cached=1800, write=0, cost=0.000005)

    prov = OpenRouterProvider(
        "anthropic/claude-haiku-5.5", pinned_provider="anthropic",
        cache=True, cache_control={"type": "ephemeral"}, session_id="csb-or-haiku-5.5-v4",
        transport=transport, prompt_version="v4",
    )
    rec = prov.predict(items[0])
    body = seen["body"]
    assert body["session_id"] == "csb-or-haiku-5.5-v4"
    assert "cache_control" not in body  # not top-level; would cache the unique comment
    sys_msg = body["messages"][0]
    assert sys_msg["role"] == "system"
    assert isinstance(sys_msg["content"], list)
    assert sys_msg["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert sys_msg["content"][0]["text"] == prov.system_prompt
    assert body["messages"][1]["role"] == "user"
    assert body["messages"][-1] is body["messages"][1]  # comment stays last
    assert rec["cached_tokens"] == 1800 and rec["cache_write_tokens"] == 0
    assert rec["cost_usd"] == 0.000005


def test_cache_implicit_sends_session_id_only(items):
    seen = {}

    def transport(body, headers=None):
        seen["body"] = body
        return _ok_body_cache(cached=1200, write=0, inp=1350)

    prov = OpenRouterProvider(
        "google/gemma-4-26b-a4b-it", pinned_provider="cloudflare",
        cache=True, cache_control=None, session_id="csb-or-gemma-4-26b-cloudflare-v4",
        transport=transport, reasoning={"enabled": False},
    )
    rec = prov.predict(items[0])
    body = seen["body"]
    assert body["session_id"] == "csb-or-gemma-4-26b-cloudflare-v4"
    assert "cache_control" not in body
    assert isinstance(body["messages"][0]["content"], str)
    assert rec["cached_tokens"] == 1200


def test_make_provider_cache_flag_haiku_and_off():
    on = make_provider("or-haiku-5.5", prompt_version="v4", cache=True)
    assert on.cache is True
    assert on.session_id == "csb-or-haiku-5.5-v4"
    assert on.cache_control == {"type": "ephemeral"}
    body = on.build_body({"text": "hi", "page_context": None})
    assert body["session_id"] == "csb-or-haiku-5.5-v4"
    assert body["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}

    off = make_provider("or-haiku-5.5", prompt_version="v4", cache=False)
    body = off.build_body({"text": "hi", "page_context": None})
    assert off.cache is False and off.session_id is None and off.cache_control is None
    assert "session_id" not in body and "cache_control" not in body
    assert isinstance(body["messages"][0]["content"], str)

    implicit = make_provider("or-gemma-4-26b-cloudflare", prompt_version="v3", cache=True)
    body = implicit.build_body({"text": "hi", "page_context": None})
    assert implicit.session_id == "csb-or-gemma-4-26b-cloudflare-v3"
    assert implicit.cache_control is None and "cache_control" not in body
    assert body["provider"]["order"] == ["cloudflare"]


def test_cache_host_pins_added_without_changing_originals():
    cfg = load_openrouter_config()
    models = cfg["models"]
    assert models["or-gemma-4-26b"]["pinned_provider"] == "deepinfra/fp8"
    assert "input_cache_read" not in models["or-gemma-4-26b"]
    assert models["or-gpt-oss-20b"]["pinned_provider"] == "deepinfra/bf16"
    assert "input_cache_read" not in models["or-gpt-oss-20b"]
    assert models["or-haiku-5.5"]["pinned_provider"] == "anthropic"
    assert models["or-llama-3.1-8b-groq"]["pinned_provider"] == "groq"
    assert models["or-nemotron-3.5-lightning"]["pinned_provider"] == "deepinfra/bf16"
    cf = models["or-gemma-4-26b-cloudflare"]
    assert cf["pinned_provider"] == "cloudflare" and cf["slug"] == models["or-gemma-4-26b"]["slug"]
    assert cf["input"] == 0.10 and cf["output"] == 0.30 and cf["input_cache_read"] == 0.05
    assert cf["response_format"] == "json_object"
    ps = models["or-gpt-oss-20b-parasail"]
    assert ps["pinned_provider"] == "parasail/fp4" and ps["slug"] == models["or-gpt-oss-20b"]["slug"]
    assert ps["input"] == 0.03 and ps["output"] == 0.15 and ps["input_cache_read"] == 0.02
    assert ps["reasoning"]["effort"] == "minimal" and ps["max_tokens"] >= 1024


def test_usage_records_cache_hit_rates():
    from csb.metrics import usage
    preds = [
        {"input_tokens": 1900, "output_tokens": 20, "cached_tokens": 0, "cache_write_tokens": 1800, "cost_usd": 0.0002},
        {"input_tokens": 1910, "output_tokens": 20, "cached_tokens": 1800, "cache_write_tokens": 0, "cost_usd": 0.00005},
        {"input_tokens": 1920, "output_tokens": 20, "cached_tokens": 1800, "cache_write_tokens": 0, "cost_usd": 0.00005},
    ]
    u = usage(preds, {"input": 0.10, "output": 0.50})
    assert u["cache"]["cache_write_tokens_total"] == 1800
    assert u["cache"]["cached_tokens_total"] == 3600
    assert u["cache"]["requests_with_cache_hit"] == 2
    assert abs(u["cache"]["request_hit_rate"] - 2 / 3) < 1e-12
    assert abs(u["cache"]["token_hit_rate"] - 3600 / (1900 + 1910 + 1920)) < 1e-12
    assert abs(u["usd_per_1k_comments"] - (0.0003 / 3) * 1000) < 1e-12


def test_cache_warmup_completes_before_parallel_requests(items):
    import threading
    import time
    started = []
    first_done = threading.Event()

    def transport(body, headers=None):
        started.append(time.perf_counter())
        if not first_done.is_set():
            time.sleep(0.05)
            # No other request should have started during the warm-up call.
            assert len(started) == 1
            first_done.set()
        else:
            first_done.wait(1)
        return _ok_body_cache(cached=1800 if first_done.is_set() and len(started) > 1 else 0,
                              write=1800 if len(started) == 1 else 0)

    prov = OpenRouterProvider(
        "anthropic/claude-haiku-5.5", cache=True, cache_control={"type": "ephemeral"},
        session_id="warm", transport=transport,
    )
    rec = evaluate(prov, "or-haiku-5.5", items, "test", None, limit=6, concurrency=4)
    assert rec["aborted"] is None and rec["n_completed"] == 6
    assert rec["cache"] is True
    assert rec["usage"]["cache"]["cache_write_tokens_total"] == 1800
    assert rec["usage"]["cache"]["requests_with_cache_hit"] == 5


def test_cli_cache_writes_suffix_and_leaves_uncached_alone(tmp_path, monkeypatch, items):
    from csb import run as runmod

    def fake_make(run_id, prompt_version="v1", cache=False):
        def transport(body, headers=None):
            return _ok_body_cache(cached=100 if cache else 0, write=50 if cache else 0, cost=0.00001)
        cfg = load_openrouter_config()["models"][run_id]
        return OpenRouterProvider(
            cfg["slug"], pinned_provider=cfg.get("pinned_provider"),
            response_format=cfg.get("response_format", "json_object"),
            transport=transport, price={"input": cfg["input"], "output": cfg["output"]},
            prompt_version=prompt_version, cache=cache,
            cache_control=(cfg.get("cache") or {}).get("cache_control") if cache else None,
            session_id=f"csb-{run_id}-{prompt_version}" if cache else None,
        )

    monkeypatch.setattr(runmod, "make_provider", fake_make)
    uncached = tmp_path / "or-haiku-5.5__test__v4.json"
    uncached.write_text(json.dumps({
        "model": "anthropic/claude-haiku-5.5", "prompt_version": "v4", "max_tokens": 512,
        "reasoning": {"enabled": False}, "cache": False,
        "predictions": [{"id": "keep-me", "label": "ham", "error": None, "cost_usd": 1}],
    }))
    code = main([
        "--provider", "or-haiku-5.5", "--prompt", "v4", "--allow-paid",
        "--split", "test", "--limit", "3", "--cache", "--concurrency", "2",
        "--max-spend", "1", "--out", str(tmp_path),
    ])
    assert code == 0
    cached = tmp_path / "or-haiku-5.5__test__v4__cache.json"
    assert cached.exists()
    rec = json.loads(cached.read_text())
    assert rec["cache"] is True and rec["metrics"]["n"] == 3
    assert rec["usage"]["cache"]["requests_with_cache_hit"] >= 1
    # original uncached file was not overwritten
    assert json.loads(uncached.read_text())["predictions"][0]["id"] == "keep-me"
    lb = (tmp_path / "LEADERBOARD.md").read_text()
    assert "## Prompt caching" in lb
    assert "or-haiku-5.5" in lb
