import pytest

from csb.metrics import classification, judge_reasons, percentile, reason_format_checks, usage


def g(label, cat=None, prov="synthetic", tags=()):
    return {"label": label, "category": cat, "provenance": prov, "tags": list(tags), "text": "t", "reason": "r"}


def p(label, cat=None, reason=None, **kw):
    return {"label": label, "category": cat, "reason": reason, **kw}


def test_confusion_and_rates():
    gold = [g("spam", "link_seo"), g("spam", "llm_promo"), g("ham"), g("ham"), g("ham", prov="civil_comments_cc0")]
    preds = [p("spam", "link_seo"), p("ham"), p("spam", "other"), p("ham"), p("ham")]
    m = classification(gold, preds)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 2)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5
    assert m["fpr_ham"] == pytest.approx(1 / 3)
    assert m["per_category_recall"]["link_seo"] == {"n": 1, "recall": 1.0}
    assert m["per_category_recall"]["llm_promo"] == {"n": 1, "recall": 0.0}
    assert m["category_accuracy_on_tp"] == 1.0
    assert m["fpr_ham_by_provenance"]["synthetic"] == {"n": 2, "fpr": 0.5}
    assert m["fpr_ham_by_provenance"]["civil_comments_cc0"] == {"n": 1, "fpr": 0.0}


def test_no_positive_predictions_gives_none_precision():
    m = classification([g("spam", "other"), g("ham")], [p("ham"), p("ham")])
    assert m["precision"] is None and m["recall"] == 0.0 and m["f1"] is None and m["fpr_ham"] == 0.0


def test_usage_and_cost():
    preds = [p("ham", input_tokens=300, output_tokens=40, latency_ms=10.0),
             p("ham", input_tokens=300, output_tokens=40, latency_ms=30.0, error="parse_error")]
    u = usage(preds, {"input": 0.10, "output": 0.50})
    # (300 * 0.10 + 40 * 0.50) / 1e6 * 1000 = 0.05 USD per 1k comments
    assert u["usd_per_1k_comments"] == pytest.approx(0.05)
    assert u["errors"] == 1 and u["error_rate"] == 0.5
    assert u["latency_ms_p50"] == 10.0  # errored calls excluded from latency
    assert usage(preds, None)["usd_per_1k_comments"] is None


def test_percentile():
    assert percentile([], 0.5) is None
    assert percentile([1, 2, 3, 4], 0.5) == 2.5


def test_reason_checks_and_judge_stub():
    gold = [g("spam", "other"), g("spam", "other")]
    preds = [p("spam", reason="Advertises a casino."), p("spam", reason="see https://x.example")]
    assert reason_format_checks(gold, preds) == {"checked": 2, "pass_rate": 0.5}
    assert judge_reasons(gold, preds)["status"] == "not_run"
    assert judge_reasons(gold, preds, judge=lambda *a: 2)["mean_score_0_2"] == 2
