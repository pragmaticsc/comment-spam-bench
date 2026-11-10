import json
import os

from csb.schema import validate_file, validate_item, validate_items

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def item(**kw):
    base = {"id": "syn-x-001", "text": "Buy now at shop.example", "page_context": None, "label": "spam",
            "category": "link_seo", "reason": "Link drop.", "relevance": None, "source": "synthetic: test",
            "provenance": "synthetic", "split": "dev", "tags": [], "group_id": None}
    base.update(kw)
    return base


def errs(it):
    return validate_item(it)[0]


def test_seed_file_is_valid():
    rep = validate_file(os.path.join(ROOT, "data", "v0", "seed.jsonl"))
    assert rep.ok, rep.errors[:5]
    assert 200 <= rep.count <= 400


def test_good_item_passes():
    assert errs(item()) == []


def test_missing_and_unknown_fields():
    it = item()
    del it["label"]
    assert any("missing field 'label'" in e for e in errs(it))
    assert any("unknown field" in e for e in errs(item(extra=1)))


def test_spam_needs_category_and_reason():
    assert errs(item(category=None))
    assert errs(item(reason=""))
    assert errs(item(category="not_a_category"))


def test_ham_rules():
    assert errs(item(label="ham", category=None, reason=None)) == []
    assert errs(item(label="ham", category="link_seo", reason=None))
    assert errs(item(label="ham", category=None, reason=None, relevance=4))
    assert errs(item(label="ham", category=None, reason=None, relevance=2)) == []
    assert errs(item(relevance=2))  # relevance only for ham


def test_reason_rules():
    assert errs(item(reason="two\nlines"))
    assert errs(item(reason="x" * 201))
    assert errs(item(reason="see https://a.example"))


def test_synthetic_urls_must_use_reserved_tlds():
    assert errs(item(text="visit realshop.com now"))
    assert errs(item(text="mail me at a@b.com"))
    assert errs(item(text="call 212-867-5309"))
    assert errs(item(text="call 555-0123 or a@b.example, file at x.example/f.exe")) == []


def test_real_comments_must_not_have_pii():
    cc = dict(provenance="civil_comments_cc0", source="google/civil_comments@abcdef1 train row 5", label="ham",
              category=None, reason=None)
    assert errs(item(text="A fine comment about the budget.", **cc)) == []
    assert errs(item(text="email me jo@gmail.com", **cc))
    assert errs(item(text="call me 503-555-1234", **cc))
    assert errs(item(text="ok", **{**cc, "source": "civil comments"}))


def test_cross_item_rules():
    a = item(id="syn-a-001", group_id="g1")
    b = item(id="syn-a-002", text="Different text", group_id="g1", split="test")
    rep = validate_items([a, b])
    assert any("more than one split" in e for e in rep.errors)
    rep = validate_items([item(), item()])
    assert any("duplicate id" in e for e in rep.errors)
    rep = validate_items([item(id="syn-a-001"), item(id="syn-a-002", text="  BUY NOW at   shop.example ")])
    assert any("duplicate text" in e for e in rep.errors)


def test_parse_errors_reported(tmp_path):
    p = tmp_path / "bad.jsonl"
    p.write_text(json.dumps(item()) + "\n{not json\n")
    rep = validate_file(str(p))
    assert not rep.ok and any("invalid JSON" in e for e in rep.errors)
