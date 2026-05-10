"""Phase 4o S1: followup_detector 关键词检测."""
from xs_abi.agents.followup_detector import (
    detect_intent_kind, is_followup_query,
)


def test_additive_marker_jiashang():
    assert is_followup_query("加上每月放款金额")
    assert detect_intent_kind("加上每月放款金额") == "additive"


def test_additive_marker_zai():
    assert is_followup_query("再加上 D7 首逾率")
    assert detect_intent_kind("再加上 D7 首逾率") == "additive"


def test_additive_marker_zai_zhe_jichu():
    assert is_followup_query("在这基础上看产品维度")
    assert detect_intent_kind("在这基础上看产品维度") == "additive"


def test_replace_marker_kanxia_zhequn():
    assert is_followup_query("看下这群客户的 vintage")
    assert detect_intent_kind("看下这群客户的 vintage") == "replace"


def test_replace_marker_gaicheng():
    assert is_followup_query("改成按渠道拆")
    assert detect_intent_kind("改成按渠道拆") == "replace"


def test_fresh_query():
    assert not is_followup_query("消费贷不良率")
    assert detect_intent_kind("消费贷不良率") == "fresh"


def test_fresh_query_with_complex():
    assert not is_followup_query("近 3 个月各产品 D7+ 首逾率按月")
    assert detect_intent_kind("近 3 个月各产品 D7+ 首逾率按月") == "fresh"


def test_empty_query_is_fresh():
    assert not is_followup_query("")
    assert detect_intent_kind("") == "fresh"
