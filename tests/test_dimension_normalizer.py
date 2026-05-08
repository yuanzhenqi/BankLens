"""Phase 4n S2: dimension synonym 归一化."""
from pathlib import Path

import pytest

from xs_abi.agents.dimension_normalizer import normalize_dimensions
from xs_abi.agents.state import LinkedMetric, ParsedIntent
from xs_abi.semantic.loader import load_directory


@pytest.fixture(scope="module")
def layer():
    return load_directory(Path("semantic/models"))


def _intent(dims: list[str], metrics: list[str]) -> ParsedIntent:
    return ParsedIntent(metrics=metrics, dimensions=dims)


def _linked(names: list[str]) -> list[LinkedMetric]:
    return [
        LinkedMetric(name=n, confidence=0.9, matched_synonym=n, reason="")
        for n in names
    ]


def test_age_group_normalizes_to_age_bin(layer):
    intent = _intent(["age_group"], ["new_loan_amount"])
    normalize_dimensions(intent, _linked(["new_loan_amount"]), layer)
    assert intent.dimensions == ["age_bin"]


def test_already_canonical_unchanged(layer):
    intent = _intent(["age_bin"], ["new_loan_amount"])
    normalize_dimensions(intent, _linked(["new_loan_amount"]), layer)
    assert intent.dimensions == ["age_bin"]


def test_unknown_dimension_kept_as_is(layer):
    intent = _intent(["totally_made_up_dim"], ["new_loan_amount"])
    normalize_dimensions(intent, _linked(["new_loan_amount"]), layer)
    assert intent.dimensions == ["totally_made_up_dim"]


def test_multi_metric_uses_union_of_valid_dims(layer):
    """三个 metric 都接受 age_bin → age_group 应被归一化。"""
    intent = _intent(
        ["age_group"], ["new_loan_amount", "principal_balance", "approval_rate"],
    )
    normalize_dimensions(
        intent,
        _linked(["new_loan_amount", "principal_balance", "approval_rate"]),
        layer,
    )
    assert intent.dimensions == ["age_bin"]


def test_empty_dimensions_returns_unchanged(layer):
    intent = _intent([], ["new_loan_amount"])
    normalize_dimensions(intent, _linked(["new_loan_amount"]), layer)
    assert intent.dimensions == []


def test_no_layer_falls_back_to_hardcoded_alias():
    intent = _intent(["age_group"], ["m"])
    normalize_dimensions(intent, _linked(["m"]), layer=None)
    assert intent.dimensions == ["age_bin"]


def test_credit_score_group_normalizes_to_credit_score_bin(layer):
    intent = _intent(["credit_score_group"], ["fpd_d7_rate"])
    normalize_dimensions(intent, _linked(["fpd_d7_rate"]), layer)
    assert intent.dimensions == ["credit_score_bin"]
