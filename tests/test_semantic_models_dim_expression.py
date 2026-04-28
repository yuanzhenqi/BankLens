"""Dimension.source 支持 expression 字段（派生维度）."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from xs_abi.semantic.models import Dimension, DimensionSource


def test_dimension_source_with_field_only():
    src = DimensionSource(datasource="dim_customer", field="age")
    assert src.field == "age"
    assert src.expression is None


def test_dimension_source_with_expression_only():
    src = DimensionSource(
        datasource="dim_customer",
        expression="CASE WHEN age < 25 THEN '<25' ELSE '25+' END",
    )
    assert src.expression.startswith("CASE WHEN")
    assert src.field is None


def test_dimension_source_requires_field_or_expression():
    with pytest.raises(ValidationError, match="field.*expression"):
        DimensionSource(datasource="dim_customer")


def test_dimension_source_field_and_expression_mutually_exclusive():
    with pytest.raises(ValidationError, match="field.*expression"):
        DimensionSource(
            datasource="dim_customer",
            field="age",
            expression="CASE WHEN age < 25 THEN '<25' ELSE '25+' END",
        )
