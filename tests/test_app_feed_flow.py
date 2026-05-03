"""Phase 4j T4: feed 流 — AppState 多结果 + reset/append/replace."""
from xs_abi.app.api import QueryResult
from xs_abi.app.state import AppState


def _make_result(metric: str = "x") -> QueryResult:
    return QueryResult(
        metric=metric, path="A", certified=True,
        columns=["a"], rows=[[1]], sql="", chart_type="bar",
        duration_ms=10,
    )


def test_results_default_empty():
    s = AppState()
    assert s.results == []
    assert s.result is None  # 兼容 property


def test_finish_query_appends():
    s = AppState()
    s.start_query("q1")
    s.finish_query(_make_result("m1"))
    assert len(s.results) == 1
    s.start_query("q2")
    s.finish_query(_make_result("m2"))
    assert len(s.results) == 2  # append, 不覆盖
    assert s.result.metric == "m2"  # 最新


def test_reset_and_start_clears_feed():
    s = AppState()
    s.finish_query(_make_result("m1"))
    s.finish_query(_make_result("m2"))
    s.reset_and_start("new query")
    assert s.results == []
    assert s.current_query == "new query"


def test_append_to_feed_keeps_history():
    s = AppState()
    s.finish_query(_make_result("m1"))
    s.append_to_feed("继续问")
    s.finish_query(_make_result("m2"))
    assert len(s.results) == 2  # 都在
    assert s.results[0].metric == "m1"
    assert s.results[1].metric == "m2"


def test_replace_latest_result():
    s = AppState()
    s.finish_query(_make_result("orig"))
    s.replace_latest_result(_make_result("refined"))
    assert len(s.results) == 1  # 长度不变
    assert s.results[-1].metric == "refined"


def test_replace_latest_when_empty_appends():
    s = AppState()
    s.replace_latest_result(_make_result("first"))
    assert len(s.results) == 1


def test_result_property_returns_latest():
    s = AppState()
    s.finish_query(_make_result("a"))
    s.finish_query(_make_result("b"))
    s.finish_query(_make_result("c"))
    assert s.result.metric == "c"
