# Phase 4c — 语义指标库扩充 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把现有 12 张表的能力对齐到语义层，新增 12 个 metric（9 进 A 路径 composer + 3 仅 YAML 走 C 路径），引入 4 个新前端图表（pie/funnel/bar_stacked/bignumber），让 demo 能问的问题大幅扩展。

**Architecture:** YAML 按 domain 拆 5 个文件（asset_quality 扩 + customer/product/credit_application/collection 新建）；composer 沿 Phase 4a 立的 per-metric .py 模式；`_builder.py` 增 expression 字段支持派生维度（age_bin/term_bin）；前端 `result_chart.py` + `viz_picker.py` 加 4 个图表类型。

**Tech Stack:** Python 3.11+ / Pydantic v2 / DuckDB / NiceGUI / ECharts

**Spec reference:** `docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`

---

## File Structure

### Created
```
semantic/models/customer.yml                          # 新 YAML，含 customer_count + new_customer_count metric
semantic/models/product.yml                           # 新 YAML，仅 datasource + dim
semantic/models/credit_application.yml                # 新 YAML，含 6 metric (reject_rate/apply_count/strategy_hit_rate/model_ks/model_psi/model_auc)
semantic/models/collection.yml                        # 新 YAML，含 collection_recovery_rate 补声明 + collection_case_count
xs_abi/data/metrics/overdue_rate_m1.py
xs_abi/data/metrics/reject_rate.py
xs_abi/data/metrics/apply_count.py
xs_abi/data/metrics/customer_count.py
xs_abi/data/metrics/new_customer_count.py
xs_abi/data/metrics/collection_case_count.py
xs_abi/data/metrics/model_ks.py                       # 取代 model_v2_ks.py
xs_abi/data/metrics/model_psi.py
tests/test_data_metrics_overdue_rate_m1.py
tests/test_data_metrics_reject_rate.py
tests/test_data_metrics_apply_count.py
tests/test_data_metrics_customer_count.py
tests/test_data_metrics_new_customer_count.py
tests/test_data_metrics_collection_case_count.py
tests/test_data_metrics_model_ks.py                   # 取代 model_v2_ks 测试
tests/test_data_metrics_model_psi.py
tests/test_data_metrics_dim_expression.py             # 派生 dim expression 行为验证
```

### Modified
```
semantic/models/asset_quality.yml                     # 扩：加 dwd_repayment_record + 2 新 dim + overdue_rate_m1 + avg_loan_amount metric
xs_abi/semantic/models.py                             # Dimension.source 加 expression 字段
xs_abi/data/metrics/_builder.py                       # 加 dim_expressions 字段 + build_sql 用 expression
xs_abi/data/metrics/_values.py                        # 加 4 个新表 filter values 白名单
xs_abi/data/metrics/__init__.py                       # 注册 9 个新/改造 composer，临时双名 model_v2_ks
xs_abi/data/manifest.py                               # 加 8 个新 generator block（新 metric 的 entry 生成）
data/ground_truth/manifest.yml                        # 重新生成 → 48 条 entries
xs_abi/agents/sql_composer.py                         # _SCHEMA_DDL 加新 9 张表节选
xs_abi/app/components/result_chart.py                 # 加 _pie_option/_funnel_option/_bignumber_option + bar stacked mode
xs_abi/agents/viz_picker.py                           # 加 4 条新规则
xs_abi/agents/prompts/viz_picker.j2                   # 候选枚举 4 → 8
README.md                                             # 顶部 quote 加 4c ✓ + 表清单标注
```

### Deleted
```
xs_abi/data/metrics/model_v2_ks.py
tests/test_data_metrics_model_v2_ks.py
```

---

## Task 1 — M1a: 补 `collection_recovery_rate` YAML 占位

**Files:**
- Create: `semantic/models/collection.yml`（占位最小内容，仅 collection_recovery_rate）

- [ ] **Step 1: 创建 collection.yml 占位（仅含 collection_recovery_rate 一个 metric + 必要的 datasource/entity）**

```yaml
# semantic/models/collection.yml
domain: collection
owner: collection_ops@bank.com
version: "0.1.0"
description: "催收域：催收案件 + 催收行为（PoC 占位 — Phase 4c 扩充时完整化）"

entities:
  - name: collection_case
    primary_key: case_id
    description: "催收案件"
    synonyms: [催收案件, 催收单]

datasources:
  - name: dwd_collection_case
    type: duckdb
    entity: collection_case
    description: "催收案件主表"
    grain: case
    fields:
      - { name: case_id, type: string }
      - { name: loan_id, type: string }
      - { name: cust_id, type: string }
      - { name: enter_date, type: date }
      - { name: enter_stage, type: string, description: "M1/M2/M3/M3+" }
      - { name: enter_principal, type: "decimal(18,2)" }
      - { name: exit_date, type: date }
      - { name: exit_reason, type: string, description: "recovered/written_off/escalated/pending" }
      - { name: recovered_amount, type: "decimal(18,2)" }

dimensions:
  - name: enter_stage
    label: "催收 stage"
    synonyms: [催收阶段, 进入 stage, 入催 stage]
    source: { datasource: dwd_collection_case, field: enter_stage }
    type: categorical
    values:
      - { value: M1, label: M1 }
      - { value: M2, label: M2 }
      - { value: M3, label: M3 }

metrics:
  - name: collection_recovery_rate
    label: "催收回收率"
    description: "催收 stage 内成功催回的案件占比"
    synonyms: [催回率, 催收成功率, 回款率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN exit_reason = 'recovered' THEN 1 ELSE 0 END)"
      datasource: dwd_collection_case
    denominator:
      sql: "COUNT(*)"
      datasource: dwd_collection_case
    format: percent
    precision: 4
    valid_dimensions: [enter_stage]
    valid_grains: [month, quarter]
    default_grain: month
    certified: true
    version: "1.0"
    business_rules:
      - "exit_reason='recovered' 视为完全催回（PoC 简化为 0/1，无 partial 状态）"
      - "exit_reason='escalated' 流向下一 stage 的案件不计入催回"
```

- [ ] **Step 2: 跑 schema lint 验证**

Run: `xs-abi schema lint`
Expected: 5 个 metric 校验通过（asset_quality 4 + collection 1）；无错误

- [ ] **Step 3: Commit**

```bash
git add semantic/models/collection.yml
git commit -m "fix(semantic): 补 collection_recovery_rate YAML 声明（前 Phase 4a 代码债）"
```

---

## Task 2 — M1b（part 1）: 扩展 `xs_abi/semantic/models.py` 的 `DimensionSource` 加 expression 字段

**Files:**
- Modify: `xs_abi/semantic/models.py:47-50`
- Test: `tests/test_semantic_models_dim_expression.py`（新建）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_semantic_models_dim_expression.py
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_semantic_models_dim_expression.py -v`
Expected: 4 个测试 FAIL（DimensionSource 不接受 expression / 不要求 field-or-expression）

- [ ] **Step 3: 修改 `DimensionSource` 加 expression 字段 + validator**

修改 `xs_abi/semantic/models.py:47-50`：

```python
class DimensionSource(_Base):
    datasource: str
    field: str | None = None
    expression: str | None = None

    @model_validator(mode="after")
    def _check_field_or_expression(self) -> "DimensionSource":
        if not self.field and not self.expression:
            raise ValueError(
                "DimensionSource 必须提供 field 或 expression 之一"
            )
        if self.field and self.expression:
            raise ValueError(
                "DimensionSource 的 field 和 expression 不能同时提供"
            )
        return self
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_semantic_models_dim_expression.py -v`
Expected: 4 PASS

- [ ] **Step 5: 跑现有所有 semantic 测试，确保没破现有 schema**

Run: `pytest tests/ -k "semantic or schema" -v`
Expected: 现有测试全 PASS

- [ ] **Step 6: 跑 schema lint 确认现有 asset_quality.yml 仍合规**

Run: `xs-abi schema lint`
Expected: 通过（现有 dim source 都用 field，向后兼容）

- [ ] **Step 7: Commit**

```bash
git add xs_abi/semantic/models.py tests/test_semantic_models_dim_expression.py
git commit -m "feat(semantic): DimensionSource 加 expression 字段支持派生维度（向后兼容）"
```

---

## Task 3 — M1b（part 2）: 扩展 `_builder.py::MetricSpec` + `build_sql` 使用 expression

**Files:**
- Modify: `xs_abi/data/metrics/_builder.py`
- Test: `tests/test_data_metrics_dim_expression.py`（新建）

- [ ] **Step 1: 写失败测试（验证 build_sql 在派生 dim 时用 expression 替代字段名）**

```python
# tests/test_data_metrics_dim_expression.py
"""build_sql 在派生 dim 上使用 expression 替代字段名."""
from __future__ import annotations

from types import MappingProxyType

import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import (
    MetricSpec,
    UnsupportedDimensions,
    build_sql,
)


def test_build_sql_with_expression_dim():
    """派生 dim age_bin 在 SELECT 和 GROUP BY 都用 CASE 表达式 AS 别名."""
    spec = MetricSpec(
        name="customer_count",
        table="dim_customer",
        agg_expr="COUNT(DISTINCT cust_id)",
        time_col="register_date",
        valid_filter_keys=(),
        valid_dimensions=("age_bin",),
        dim_expressions=MappingProxyType({
            "age_bin": (
                "CASE WHEN age < 25 THEN '<25' "
                "WHEN age < 35 THEN '25-35' "
                "ELSE '35+' END"
            ),
        }),
    )
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["age_bin"],
    )
    sql = build_sql(spec, intent)
    assert "CASE WHEN age < 25" in sql
    assert "AS age_bin" in sql
    assert "GROUP BY age_bin" in sql
    assert "ORDER BY age_bin" in sql


def test_build_sql_without_expression_uses_field_name():
    """无 expression 的现有 dim 沿用字段名，不影响向后兼容."""
    spec = MetricSpec(
        name="overdue_rate_m3",
        table="dws_loan_daily_snapshot",
        agg_expr="SUM(principal_balance)",
        time_col="stat_date",
        valid_filter_keys=("product_type",),
        valid_dimensions=("product_type",),
    )
    intent = ParsedIntent(
        metrics=["overdue_rate_m3"],
        dimensions=["product_type"],
    )
    sql = build_sql(spec, intent)
    assert "product_type" in sql
    assert "CASE WHEN" not in sql  # 没有派生表达式
    assert "GROUP BY product_type" in sql
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/test_data_metrics_dim_expression.py -v`
Expected: 第 1 个测试 FAIL（dim_expressions 字段不存在）；第 2 个 PASS（向后兼容场景）

- [ ] **Step 3: 修改 `MetricSpec` 加 `dim_expressions` 字段 + 改 `build_sql` 在 dim 段用 expression**

修改 `xs_abi/data/metrics/_builder.py`：

```python
# 在 MetricSpec 定义内 valid_filter_values 字段后加：
    dim_expressions: Mapping[str, str] = field(
        default_factory=lambda: MappingProxyType({})
    )

# 改 build_sql 函数中的 dim 处理段（约第 76-86 行）：
    # 2. 分类维度 (filter 赢，dim 同列时跳过；时间列已由 granularity 处理)
    used_filter_keys = set(intent.filters.keys())
    for dim in intent.dimensions:
        if dim == spec.time_col or dim == "stat_date":
            continue
        if dim in used_filter_keys:
            continue
        if dim not in spec.valid_dimensions:
            raise UnsupportedDimensions(
                f"{spec.name} 不支持按 {dim} 拆分（valid_dimensions={spec.valid_dimensions}）"
            )
        # 派生 dim：用 expression AS 别名；非派生 dim：直接用字段名
        expr = spec.dim_expressions.get(dim)
        if expr:
            selects.append(f"{expr} AS {dim}")
        else:
            selects.append(dim)
        group_cols.append(dim)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_data_metrics_dim_expression.py -v`
Expected: 2 PASS

- [ ] **Step 5: 跑所有现有 metric composer 测试确认向后兼容**

Run: `pytest tests/test_data_metrics_*.py -v`
Expected: 全 PASS（约 30+ tests）

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/metrics/_builder.py tests/test_data_metrics_dim_expression.py
git commit -m "feat(builder): MetricSpec 加 dim_expressions 支持派生 dim（向后兼容）"
```

---

## Task 4 — M2: 扩展 `asset_quality.yml`（加 dwd_repayment_record + 2 新 dim + overdue_rate_m1 + avg_loan_amount）

**Files:**
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 在 `datasources` 段末尾追加 `dwd_repayment_record`**

在现有 `dwd_loan_apply` datasource 之后追加：

```yaml
  - name: dwd_repayment_record
    type: duckdb
    entity: loan
    description: "还款流水"
    grain: repayment_per_period
    fields:
      - { name: loan_id, type: string }
      - { name: repayment_date, type: date }
      - { name: amount, type: "decimal(18,2)" }
      - { name: principal, type: "decimal(18,2)" }
      - { name: interest, type: "decimal(18,2)" }
      - { name: penalty, type: "decimal(18,2)" }
      - { name: period_no, type: int }
      - { name: repayment_type, type: string, description: "normal/early/overdue" }
```

- [ ] **Step 2: 在 `dimensions` 段末尾追加 `loan_status` 和 `repayment_type`**

```yaml
  - name: loan_status
    label: "贷款状态"
    synonyms: [贷款状态, 状态]
    source: { datasource: dws_loan_daily_snapshot, field: loan_status }
    type: categorical
    values:
      - { value: NORMAL, label: 正常, aliases: [正常] }
      - { value: OVERDUE, label: 逾期, aliases: [逾期] }
      - { value: CHARGED_OFF, label: 已核销, aliases: [核销] }
      - { value: CLOSED, label: 已结清, aliases: [结清] }

  - name: repayment_type
    label: "还款类型"
    synonyms: [还款方式, 还款类型]
    source: { datasource: dwd_repayment_record, field: repayment_type }
    type: categorical
    values:
      - { value: normal, label: 正常还款 }
      - { value: early, label: 提前还款, aliases: [提前还款, 提前结清] }
      - { value: overdue, label: 逾期还款 }
```

- [ ] **Step 3: 在 `metrics` 段末尾追加 `overdue_rate_m1` 和 `avg_loan_amount`**

```yaml
  - name: overdue_rate_m1
    label: "M1+ 逾期率"
    description: "逾期 30 天及以上本金余额占比"
    synonyms: [M1逾期率, M1+逾期率, 30+逾期率, 30天以上逾期率]
    ambiguity_flags:
      - term: 早期逾期率
        reason: 业内"早期逾期"可能指 M1 也可能指 FPD30，需澄清
        clarify_with: "您指的是 M1+（≥30天）还是 FPD30（首期逾期）？"
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN overdue_days >= 30 THEN principal_balance ELSE 0 END)"
      datasource: dws_loan_daily_snapshot
    denominator:
      sql: "SUM(principal_balance)"
      datasource: dws_loan_daily_snapshot
    format: percent
    precision: 4
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [product_type, channel, region, stat_date, loan_status]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "分母剔除已核销（loan_status='CHARGED_OFF'）余额"

  - name: avg_loan_amount
    label: "平均放款金额"
    description: "当期放款户均金额（按 loan_id 计）"
    synonyms: [户均放款, 平均放款, 平均借款, 户均贷款金额]
    type: simple
    sql: "AVG(loan_amount)"
    datasource: dws_loan_daily_snapshot
    format: currency
    precision: 2
    default_filters:
      - "stat_date = disbursement_date"
    valid_dimensions: [product_type, channel, region, stat_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: false   # C 路径：仅 YAML 声明，无 A composer
    version: "1.0"
    business_rules:
      - "户均金额波动大；本 metric 仅返回均值"
```

- [ ] **Step 4: 在文件末尾 `business_rules` 段追加新 rule**

```yaml
  - id: rule_repayment_period
    text: "每笔贷款的还款流水按 period_no 排序代表期次"
    applies_to: []
```

- [ ] **Step 5: 跑 schema lint 确认通过**

Run: `xs-abi schema lint`
Expected: 6 metric 通过校验

- [ ] **Step 6: Commit**

```bash
git add semantic/models/asset_quality.yml
git commit -m "feat(semantic): asset_quality 加 dwd_repayment_record + overdue_rate_m1 + avg_loan_amount"
```

---

## Task 5 — M2/M3: 创建 `customer.yml`（含 customer_count + new_customer_count）

**Files:**
- Create: `semantic/models/customer.yml`

- [ ] **Step 1: 写完整文件**

```yaml
# semantic/models/customer.yml
domain: customer
owner: customer_ops@bank.com
version: "1.0.0"
description: "客户域：客户主体 + 客户标签"

entities:
  - name: customer
    primary_key: cust_id
    description: "零售客户"
    synonyms: [客户, 用户, 持卡人, 借款人]
  - name: customer_tag
    primary_key: cust_id
    description: "客户标签"
    synonyms: [标签, 客户标签]

datasources:
  - name: dim_customer
    type: duckdb
    entity: customer
    description: "客户主表"
    grain: customer
    fields:
      - { name: cust_id, type: string }
      - { name: age, type: int }
      - { name: gender, type: string, description: "M/F/OTHER" }
      - { name: city, type: string }
      - { name: province, type: string }
      - { name: income_level, type: string, description: "low/mid/high" }
      - { name: credit_score_bin, type: int, description: "1-5,数值小信用差" }
      - { name: register_date, type: date }

  - name: dim_customer_tag
    type: duckdb
    entity: customer_tag
    description: "客户标签（多标签 + 时效）"
    grain: customer_tag_period
    fields:
      - { name: cust_id, type: string }
      - { name: tag_group, type: string, description: "标签分组" }
      - { name: tag_value, type: string }
      - { name: effective_date, type: date }
      - { name: expire_date, type: date }

dimensions:
  - name: age_bin
    label: "年龄段"
    synonyms: [年龄段, 年龄分布, 年龄分组]
    source:
      datasource: dim_customer
      expression: |
        CASE WHEN age < 25 THEN '<25'
             WHEN age < 35 THEN '25-35'
             WHEN age < 45 THEN '35-45'
             WHEN age < 55 THEN '45-55'
             ELSE '55+' END
    type: categorical
    values:
      - { value: '<25', label: 25岁以下 }
      - { value: '25-35', label: '25-35岁' }
      - { value: '35-45', label: '35-45岁' }
      - { value: '45-55', label: '45-55岁' }
      - { value: '55+', label: 55岁以上 }

  - name: gender
    label: "性别"
    synonyms: [性别]
    source: { datasource: dim_customer, field: gender }
    type: categorical
    values:
      - { value: M, label: 男, aliases: [男, 男性] }
      - { value: F, label: 女, aliases: [女, 女性] }
      - { value: OTHER, label: 其他 }

  - name: province
    label: "省份"
    synonyms: [省份, 省, 客户省份]
    source: { datasource: dim_customer, field: province }
    type: categorical
    values: []

  - name: city
    label: "城市"
    synonyms: [城市, 客户城市]
    source: { datasource: dim_customer, field: city }
    type: categorical
    values: []

  - name: income_level
    label: "收入水平"
    synonyms: [收入水平, 收入段, 收入分层]
    source: { datasource: dim_customer, field: income_level }
    type: categorical
    values:
      - { value: low, label: 低收入 }
      - { value: mid, label: 中收入 }
      - { value: high, label: 高收入 }

  - name: credit_score_bin
    label: "信用分段"
    synonyms: [信用分段, 信用等级, 风险分段]
    source: { datasource: dim_customer, field: credit_score_bin }
    type: categorical
    values:
      - { value: '1', label: 1段（差） }
      - { value: '2', label: 2段 }
      - { value: '3', label: 3段 }
      - { value: '4', label: 4段 }
      - { value: '5', label: 5段（优） }

  - name: tag_group
    label: "标签分组"
    synonyms: [标签分组, 标签类型]
    source: { datasource: dim_customer_tag, field: tag_group }
    type: categorical
    values: []

metrics:
  - name: customer_count
    label: "客户数"
    description: "客户主体唯一计数"
    synonyms: [客户数, 客户人数, 用户数, 客户规模]
    ambiguity_flags:
      - term: 活跃客户数
        reason: "活跃" 业内有多种定义（30天/90天有交易等）
        clarify_with: "您指的是注册客户数还是某段时间内有交易的客户数？"
    type: simple
    sql: "COUNT(DISTINCT cust_id)"
    datasource: dim_customer
    format: number
    precision: 0
    valid_dimensions: [age_bin, gender, province, city, income_level, credit_score_bin, register_date, tag_group]
    valid_grains: [day, week, month, quarter, year]
    default_grain: month
    owner: customer_ops@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "默认按 register_date <= 统计日 计入存量；不剔除注销客户（造数无注销字段）"

  - name: new_customer_count
    label: "新增客户数"
    description: "当期新注册的客户数"
    synonyms: [新客数, 新注册客户, 新增用户数, 拉新数]
    type: simple
    sql: "COUNT(*)"
    datasource: dim_customer
    format: number
    precision: 0
    valid_dimensions: [age_bin, gender, province, city, income_level, register_date]
    valid_grains: [day, week, month, quarter, year]
    default_grain: month
    owner: customer_ops@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "以 register_date 落在统计期为准"

joins:
  - name: customer_to_tag
    from: { datasource: dim_customer, field: cust_id }
    to: { datasource: dim_customer_tag, field: cust_id }
    type: one_to_many

business_rules:
  - id: rule_active_customer
    text: "活跃客户 = 当期内有放款或还款记录的 cust_id（PoC 不实现 active_customer_count，但保留定义供 C 路径 LLM 参考）"
    applies_to: [customer_count]
  - id: rule_age_bin_definition
    text: "年龄段口径：<25 / 25-35 / 35-45 / 45-55 / 55+ 共 5 段"
    applies_to: [customer_count, new_customer_count]
  - id: rule_register_window
    text: "新客获取统计以 register_date 落在统计期内为准"
    applies_to: [new_customer_count]
```

- [ ] **Step 2: 跑 schema lint**

Run: `xs-abi schema lint`
Expected: 通过；customer.yml 加载成功，2 个 metric 校验通过

- [ ] **Step 3: Commit**

```bash
git add semantic/models/customer.yml
git commit -m "feat(semantic): customer.yml — dim_customer + tag, customer_count, new_customer_count"
```

---

## Task 6 — M2: 创建 `product.yml`（仅 datasource + dim，无 metric）

**Files:**
- Create: `semantic/models/product.yml`

- [ ] **Step 1: 写完整文件**

```yaml
# semantic/models/product.yml
domain: product
owner: product_ops@bank.com
version: "1.0.0"
description: "产品域：产品主表（dim_product）维度声明 — 不直接产出 metric，供其他域 join"

entities:
  - name: product
    primary_key: product_type
    description: "贷款产品"
    synonyms: [产品, 业务品种, 贷款类型]

datasources:
  - name: dim_product
    type: duckdb
    entity: product
    description: "产品主表"
    grain: product
    fields:
      - { name: product_type, type: string, description: "CC/CL/AUTO" }
      - { name: product_name, type: string }
      - { name: product_category, type: string }
      - { name: term_months, type: int }
      - { name: rate_range, type: string }

dimensions:
  - name: product_category
    label: "产品大类"
    synonyms: [产品类别, 产品分类]
    source: { datasource: dim_product, field: product_category }
    type: categorical
    values: []

  - name: term_bin
    label: "期限段"
    synonyms: [期限段, 借期分组, 期限分类]
    source:
      datasource: dim_product
      expression: |
        CASE WHEN term_months < 12 THEN '短期(<12)'
             WHEN term_months <= 36 THEN '中期(12-36)'
             ELSE '长期(>36)' END
    type: categorical
    values:
      - { value: '短期(<12)', label: 短期 }
      - { value: '中期(12-36)', label: 中期 }
      - { value: '长期(>36)', label: 长期 }

metrics: []

business_rules:
  - id: rule_product_category_mapping
    text: "CC→信用卡类 / CL→消费金融类 / AUTO→抵押类（PoC 简化分类）"
    applies_to: []
```

- [ ] **Step 2: 跑 schema lint**

Run: `xs-abi schema lint`
Expected: product.yml 加载成功；无 metric 不报错

- [ ] **Step 3: 处理 lint 可能的"空 metrics"问题**

如果 lint 拒绝空 `metrics: []`，改为不写 metrics 字段（Pydantic 默认 list 为空）。如果 Domain 模型要求 metrics 字段，临时加 `metrics: []` 占位。

Run: `xs-abi schema lint` 再次确认

- [ ] **Step 4: Commit**

```bash
git add semantic/models/product.yml
git commit -m "feat(semantic): product.yml — dim_product + product_category/term_bin 维度"
```

---

## Task 7 — M2/M3: 创建 `credit_application.yml`（6 个 metric）

**Files:**
- Create: `semantic/models/credit_application.yml`

- [ ] **Step 1: 写完整文件**

```yaml
# semantic/models/credit_application.yml
domain: credit_application
owner: risk_modeling@bank.com
version: "1.0.0"
description: "审批 + 风控合一域：申请→评分→策略→特征→监控全链路"

entities:
  - name: apply
    primary_key: apply_id
    description: "贷款申请（与 asset_quality 域共享 dwd_loan_apply）"
    synonyms: [申请, 进件]

datasources:
  - name: dwd_loan_apply
    type: duckdb
    entity: apply
    description: "申请流水（与 asset_quality 域共享）"
    grain: apply
    fields:
      - { name: apply_id, type: string }
      - { name: cust_id, type: string }
      - { name: apply_date, type: date }
      - { name: apply_amount, type: "decimal(18,2)" }
      - { name: product_type, type: string }
      - { name: channel, type: string }
      - { name: apply_status, type: string, description: "APPROVED/REJECTED/PENDING" }

  - name: dwd_model_score
    type: duckdb
    entity: apply
    description: "模型评分"
    grain: apply_per_model
    fields:
      - { name: apply_id, type: string }
      - { name: cust_id, type: string }
      - { name: model_name, type: string }
      - { name: model_version, type: string }
      - { name: score, type: double }
      - { name: score_bin, type: int }
      - { name: score_date, type: date }

  - name: dwd_strategy_decision
    type: duckdb
    entity: apply
    description: "策略决策"
    grain: apply
    fields:
      - { name: apply_id, type: string }
      - { name: cust_id, type: string }
      - { name: strategy_name, type: string }
      - { name: strategy_version, type: string }
      - { name: rule_hit, type: string, description: "命中规则名,NULL=默认决策" }
      - { name: decision, type: string, description: "APPROVE/REJECT/MANUAL_REVIEW" }
      - { name: decision_date, type: date }

  - name: dwd_feature_value
    type: duckdb
    entity: apply
    description: "特征值"
    grain: apply_per_feature
    fields:
      - { name: cust_id, type: string }
      - { name: apply_date, type: date }
      - { name: feature_name, type: string }
      - { name: feature_value, type: double }
      - { name: feature_value_str, type: string }
      - { name: feature_bin, type: int }
      - { name: feature_version, type: string }

  - name: dws_model_monitor_daily
    type: duckdb
    entity: apply
    description: "模型监控日报"
    grain: model_per_day
    fields:
      - { name: model_name, type: string }
      - { name: model_version, type: string }
      - { name: stat_date, type: date }
      - { name: psi, type: double }
      - { name: ks, type: double }
      - { name: auc, type: double }
      - { name: sample_cnt, type: int }
      - { name: reject_rate, type: double }

dimensions:
  - name: model_name
    label: "模型名"
    synonyms: [模型, 模型名称, 评分模型]
    source: { datasource: dws_model_monitor_daily, field: model_name }
    type: categorical
    values:
      - { value: model_v1, label: 模型 v1 }
      - { value: model_v2, label: 模型 v2 }
      - { value: model_v3, label: 模型 v3 }

  - name: score_bin
    label: "评分段"
    synonyms: [评分段, 分箱, 风险段]
    source: { datasource: dwd_model_score, field: score_bin }
    type: categorical
    values:
      - { value: '1', label: 1段 }
      - { value: '2', label: 2段 }
      - { value: '3', label: 3段 }
      - { value: '4', label: 4段 }
      - { value: '5', label: 5段 }

  - name: strategy_name
    label: "策略名"
    synonyms: [策略, 策略名称]
    source: { datasource: dwd_strategy_decision, field: strategy_name }
    type: categorical
    values: []

  - name: decision
    label: "决策结果"
    synonyms: [决策, 决策结果]
    source: { datasource: dwd_strategy_decision, field: decision }
    type: categorical
    values:
      - { value: APPROVE, label: 通过 }
      - { value: REJECT, label: 拒绝 }
      - { value: MANUAL_REVIEW, label: 人工复核 }

  - name: feature_name
    label: "特征名"
    synonyms: [特征, 特征名称, 变量]
    source: { datasource: dwd_feature_value, field: feature_name }
    type: categorical
    values: []

metrics:
  - name: reject_rate
    label: "审批拒绝率"
    description: "拒绝申请数 / (申请数 - PENDING)"
    synonyms: [拒绝率, 审批拒绝率, 不通过率, 拒批率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN apply_status='REJECTED' THEN 1 ELSE 0 END)"
      datasource: dwd_loan_apply
    denominator:
      sql: "SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END)"
      datasource: dwd_loan_apply
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, apply_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    certified: true
    version: "1.0"
    business_rules:
      - "分母排除 PENDING（与 approval_rate 同口径）；reject_rate + approval_rate ≠ 1"

  - name: apply_count
    label: "申请数"
    description: "当期贷款申请笔数"
    synonyms: [申请笔数, 申请量, 进件量, 进件数]
    type: simple
    sql: "COUNT(*)"
    datasource: dwd_loan_apply
    format: number
    precision: 0
    valid_dimensions: [product_type, channel, apply_status, apply_date]
    valid_grains: [day, week, month, quarter, year]
    default_grain: month
    certified: true
    version: "1.0"
    business_rules:
      - "包含 PENDING；如需排除 PENDING 用 dim+filter 主动指定"

  - name: strategy_hit_rate
    label: "策略命中率"
    description: "命中具体规则的决策数 / 该策略总决策数"
    synonyms: [策略命中率, 规则命中率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN rule_hit IS NOT NULL THEN 1 ELSE 0 END)"
      datasource: dwd_strategy_decision
    denominator:
      sql: "COUNT(*)"
      datasource: dwd_strategy_decision
    format: percent
    precision: 4
    valid_dimensions: [strategy_name, decision, decision_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    certified: false   # C 路径仅 YAML
    version: "1.0"
    business_rules:
      - "rule_hit IS NULL 表示走默认决策"
      - "通常按 strategy_name 拆分单独看；总命中率混合多策略意义不大"

  - name: model_ks
    label: "模型 KS"
    description: "模型当日的 KS 统计量"
    synonyms: [KS, KS值, K-S统计量, 模型KS]
    type: simple
    sql: "AVG(ks)"
    datasource: dws_model_monitor_daily
    format: number
    precision: 4
    valid_dimensions: [model_name, stat_date]
    valid_grains: [day, week, month]
    default_grain: day
    certified: true
    version: "1.0"
    business_rules:
      - "KS <0.2 弱 / 0.2-0.3 中 / >0.3 强（参见 rule_psi_threshold）"
      - "默认 model_name 不指定时返回所有模型 KS 时序"

  - name: model_psi
    label: "模型 PSI"
    description: "模型当日的 PSI 漂移指标"
    synonyms: [PSI, 模型PSI, 漂移指标, 群体稳定性指标]
    type: simple
    sql: "AVG(psi)"
    datasource: dws_model_monitor_daily
    format: number
    precision: 4
    valid_dimensions: [model_name, stat_date]
    valid_grains: [day, week, month]
    default_grain: day
    certified: true
    version: "1.0"
    business_rules:
      - "PSI <0.1 稳定 / 0.1-0.25 警戒 / >0.25 漂移"

  - name: model_auc
    label: "模型 AUC"
    description: "模型当日的 ROC AUC 统计量"
    synonyms: [AUC, AUC值, ROC AUC, 模型AUC]
    type: simple
    sql: "AVG(auc)"
    datasource: dws_model_monitor_daily
    format: number
    precision: 4
    valid_dimensions: [model_name, stat_date]
    valid_grains: [day, week, month]
    default_grain: day
    certified: false   # C 路径仅 YAML
    version: "1.0"
    business_rules:
      - "AUC <0.7 弱 / 0.7-0.85 中 / >0.85 强"

joins:
  - name: apply_to_score
    from: { datasource: dwd_loan_apply, field: apply_id }
    to: { datasource: dwd_model_score, field: apply_id }
    type: one_to_many

  - name: apply_to_decision
    from: { datasource: dwd_loan_apply, field: apply_id }
    to: { datasource: dwd_strategy_decision, field: apply_id }
    type: one_to_one

business_rules:
  - id: rule_score_latest
    text: "一笔申请有多个模型评分时，按 model_name 分别取最新 score_date"
    applies_to: []
  - id: rule_decision_final
    text: "decision 字段是最终结论；rule_hit IS NULL 表示走默认决策"
    applies_to: [strategy_hit_rate]
  - id: rule_psi_threshold
    text: "PSI <0.1 稳定 / 0.1-0.25 警戒 / >0.25 漂移；KS <0.2 弱 / 0.2-0.3 中 / >0.3 强"
    applies_to: [model_psi, model_ks]
```

- [ ] **Step 2: 跑 schema lint**

Run: `xs-abi schema lint`
Expected: 通过；6 metric 加载

- [ ] **Step 3: Commit**

```bash
git add semantic/models/credit_application.yml
git commit -m "feat(semantic): credit_application.yml — 5 表 + 5 dim + 6 metric (含 model_ks/psi/auc)"
```

---

## Task 8 — M2/M3: 扩展 `collection.yml`（在 Task 1 占位基础上加 dwd_collection_action 表 + 3 dim + 1 新 metric + joins）

**Files:**
- Modify: `semantic/models/collection.yml`

- [ ] **Step 1: 在 entities 段加 collection_action**

```yaml
  - name: collection_action
    primary_key: action_id
    description: "催收行为"
    synonyms: [催收行为, 催收动作]
```

- [ ] **Step 2: 在 datasources 段加 dwd_collection_action**

```yaml
  - name: dwd_collection_action
    type: duckdb
    entity: collection_action
    description: "催收行为流水"
    grain: collection_action
    fields:
      - { name: action_id, type: string }
      - { name: case_id, type: string }
      - { name: action_date, type: date }
      - { name: action_type, type: string, description: "call/sms/letter/visit" }
      - { name: contact_result, type: string }
      - { name: promise_date, type: date }
      - { name: promise_amount, type: "decimal(18,2)" }
      - { name: collector_id, type: string }
```

- [ ] **Step 3: 在 dimensions 段追加 exit_reason 和 action_type**

```yaml
  - name: exit_reason
    label: "退出原因"
    synonyms: [退出原因, 出催原因, 案件结果]
    source: { datasource: dwd_collection_case, field: exit_reason }
    type: categorical
    values:
      - { value: recovered, label: 已催回, aliases: [已催回, 全额催回] }
      - { value: written_off, label: 已核销 }
      - { value: escalated, label: 已升级 }
      - { value: pending, label: 处理中 }

  - name: action_type
    label: "催收行为类型"
    synonyms: [催收方式, 催收手段]
    source: { datasource: dwd_collection_action, field: action_type }
    type: categorical
    values:
      - { value: call, label: 电话, aliases: [电话, 电催] }
      - { value: sms, label: 短信 }
      - { value: letter, label: 信件 }
      - { value: visit, label: 上门 }
```

- [ ] **Step 4: 在 metrics 段追加 collection_case_count**

```yaml
  - name: collection_case_count
    label: "催收案件数"
    description: "进入催收的案件数"
    synonyms: [催收数, 催收案件量, 入催数]
    type: simple
    sql: "COUNT(*)"
    datasource: dwd_collection_case
    format: number
    precision: 0
    valid_dimensions: [enter_stage, product_type, enter_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    certified: true
    version: "1.0"
    business_rules:
      - "以 enter_date 落在统计期为准"
```

- [ ] **Step 5: 在 collection_recovery_rate 的 valid_dimensions 加 product_type 和 enter_date**

```yaml
    valid_dimensions: [enter_stage, product_type, enter_date]   # 原 [enter_stage]
```

- [ ] **Step 6: 在文件末尾加 joins 段**

```yaml
joins:
  - name: case_to_action
    from: { datasource: dwd_collection_case, field: case_id }
    to: { datasource: dwd_collection_action, field: case_id }
    type: one_to_many
  - name: case_to_loan
    from: { datasource: dwd_collection_case, field: loan_id }
    to: { datasource: dws_loan_daily_snapshot, field: loan_id }
    type: many_to_one
```

- [ ] **Step 7: 在文件末尾加 business_rules 段**

```yaml
business_rules:
  - id: rule_recovery_definition
    text: "exit_reason='recovered' 视为完全催回（PoC 简化为 0/1，无 partial 状态）"
    applies_to: [collection_recovery_rate]
  - id: rule_stage_transition
    text: "M1→M2→M3→M3+ 单向流转；exit_reason='escalated' 表示升级到下一 stage（不进入 recovered）"
    applies_to: [collection_recovery_rate]
```

- [ ] **Step 8: 跑 schema lint**

Run: `xs-abi schema lint`
Expected: 通过；2 个 collection metric 加载

- [ ] **Step 9: Commit**

```bash
git add semantic/models/collection.yml
git commit -m "feat(semantic): collection.yml 扩 — dwd_collection_action + collection_case_count"
```

---

## Task 9 — 删 `loan_to_apply` 旧 join + 验证无依赖

**Files:**
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 确认无 composer / orchestrator 引用此 join**

Run: `grep -r "loan_to_apply" /Volumes/Macmini_exp/XS_ABI/xs_abi/ /Volumes/Macmini_exp/XS_ABI/tests/`
Expected: 0 hits（仅 YAML 自身）

- [ ] **Step 2: 删除 asset_quality.yml 中的 loans 段 joins 部分**

定位 `joins:` 段下 `loan_to_apply` 那条，删除整块（保留 joins 段为空 list 或删整个段）。

- [ ] **Step 3: 跑 schema lint + 全套测试确认无依赖**

```bash
xs-abi schema lint
pytest -v
```

Expected: 通过；测试全绿

- [ ] **Step 4: Commit**

```bash
git add semantic/models/asset_quality.yml
git commit -m "chore(semantic): 删除无用 loan_to_apply join (cust_id many-to-many 笛卡尔积风险)"
```

---

## Task 10 — M5: composer `overdue_rate_m1.py`

**Files:**
- Create: `xs_abi/data/metrics/overdue_rate_m1.py`
- Create: `tests/test_data_metrics_overdue_rate_m1.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_overdue_rate_m1.py
"""overdue_rate_m1 composer (≥30 天逾期率)."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.overdue_rate_m1 import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_total(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "overdue_days >= 30" in sql
    assert "FROM dws_loan_daily_snapshot" in sql
    assert "loan_status IN ('NORMAL', 'OVERDUE')" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_with_product_filter(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        filters={"product_type": "CL"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "product_type = 'CL'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_product(db_path):
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        dimensions=["product_type"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY product_type" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_unsupported_dim_raises(db_path):
    from xs_abi.data.metrics._builder import UnsupportedDimensions
    intent = ParsedIntent(
        metrics=["overdue_rate_m1"],
        dimensions=["age_bin"],
    )
    with pytest.raises(UnsupportedDimensions):
        compose(intent)
```

- [ ] **Step 2: 运行测试确认 import error 失败**

Run: `pytest tests/test_data_metrics_overdue_rate_m1.py -v`
Expected: ImportError

- [ ] **Step 3: 写 composer**

```python
# xs_abi/data/metrics/overdue_rate_m1.py
"""M1+ 逾期率：SUM(逾期 ≥ 30 天的本金) / SUM(总本金)，排除核销."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="overdue_rate_m1",
    table="dws_loan_daily_snapshot",
    agg_expr=(
        "SUM(CASE WHEN overdue_days >= 30 THEN principal_balance ELSE 0 END)"
        " / NULLIF(SUM(principal_balance), 0)"
    ),
    default_where=("loan_status IN ('NORMAL', 'OVERDUE')",),
    time_col="stat_date",
    valid_filter_keys=("product_type", "channel", "region"),
    valid_dimensions=("product_type", "channel", "region"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_data_metrics_overdue_rate_m1.py -v`
Expected: 4 PASS

- [ ] **Step 5: 在 `xs_abi/data/metrics/__init__.py` 注册 composer**

修改 `xs_abi/data/metrics/__init__.py`：

```python
# 加 import
from xs_abi.data.metrics.overdue_rate_m1 import compose as _overdue_rate_m1
# 在 COMPOSERS dict 加：
    "overdue_rate_m1": _overdue_rate_m1,
```

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/metrics/overdue_rate_m1.py tests/test_data_metrics_overdue_rate_m1.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): overdue_rate_m1 A composer (M1+ 逾期率)"
```

---

## Task 11 — M5: composer `reject_rate.py`

**Files:**
- Create: `xs_abi/data/metrics/reject_rate.py`
- Create: `tests/test_data_metrics_reject_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_reject_rate.py
"""reject_rate composer."""
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.reject_rate import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["reject_rate"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "FROM dwd_loan_apply" in sql
    assert "REJECTED" in sql
    assert "PENDING" in sql
    assert "apply_date" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert 0.0 <= rows[0][0] <= 1.0


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["reject_rate"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY channel" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1
```

- [ ] **Step 2: 运行测试确认失败 (ImportError)**

Run: `pytest tests/test_data_metrics_reject_rate.py -v`

- [ ] **Step 3: 写 composer**

```python
# xs_abi/data/metrics/reject_rate.py
"""审批拒绝率：SUM(REJECTED) / SUM(已结) where 已结 ≠ PENDING."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="reject_rate",
    table="dwd_loan_apply",
    agg_expr=(
        "SUM(CASE WHEN apply_status='REJECTED' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel"),
    valid_dimensions=("product_type", "channel"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_data_metrics_reject_rate.py -v`
Expected: 2 PASS

- [ ] **Step 5: 注册 + Commit**

修改 `__init__.py` 加 `from xs_abi.data.metrics.reject_rate import compose as _reject_rate` + COMPOSERS dict 加 `"reject_rate": _reject_rate`。

```bash
git add xs_abi/data/metrics/reject_rate.py tests/test_data_metrics_reject_rate.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): reject_rate A composer"
```

---

## Task 12 — M5: composer `apply_count.py`

**Files:**
- Create: `xs_abi/data/metrics/apply_count.py`
- Create: `tests/test_data_metrics_apply_count.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_apply_count.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.apply_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["apply_count"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "COUNT(*)" in sql
    assert "FROM dwd_loan_apply" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_with_status_filter(db_path):
    intent = ParsedIntent(
        metrics=["apply_count"],
        filters={"apply_status": "APPROVED"},
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "apply_status = 'APPROVED'" in sql


def test_dim_by_channel(db_path):
    intent = ParsedIntent(
        metrics=["apply_count"],
        dimensions=["channel"],
        time_range={"start": "2026-03-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY channel" in sql
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_data_metrics_apply_count.py -v`

- [ ] **Step 3: 写 composer**

`apply_status` 在 `_values.py` 不在白名单 — 需要扩 `APPLY_FILTER_VALUES`。

先扩 `_values.py`：

```python
# xs_abi/data/metrics/_values.py 中 APPLY_FILTER_VALUES 改为：
APPLY_FILTER_VALUES = MappingProxyType({
    "product_type": frozenset({"CC", "CL", "AUTO"}),
    "channel": frozenset({"app", "branch", "third_party"}),
    "apply_status": frozenset({"APPROVED", "REJECTED", "PENDING"}),
})
```

然后写 composer：

```python
# xs_abi/data/metrics/apply_count.py
"""申请数：COUNT(*) FROM dwd_loan_apply."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="apply_count",
    table="dwd_loan_apply",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "apply_status"),
    valid_dimensions=("product_type", "channel", "apply_status"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest tests/test_data_metrics_apply_count.py -v`
Expected: 3 PASS

- [ ] **Step 5: 注册 + Commit**

`__init__.py` 加注册（同 Task 10/11 模式）。

```bash
git add xs_abi/data/metrics/apply_count.py xs_abi/data/metrics/_values.py tests/test_data_metrics_apply_count.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): apply_count A composer + 扩 APPLY_FILTER_VALUES 加 apply_status"
```

---

## Task 13 — M5: composer `customer_count.py`（含派生 dim age_bin）

**Files:**
- Create: `xs_abi/data/metrics/customer_count.py`
- Create: `tests/test_data_metrics_customer_count.py`
- Modify: `xs_abi/data/metrics/_values.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试（含 age_bin 派生 dim）**

```python
# tests/test_data_metrics_customer_count.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.customer_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_total(db_path):
    intent = ParsedIntent(metrics=["customer_count"])
    sql = compose(intent)
    assert "COUNT(DISTINCT cust_id)" in sql
    assert "FROM dim_customer" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] > 0


def test_dim_by_age_bin(db_path):
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["age_bin"],
    )
    sql = compose(intent)
    assert "CASE WHEN age < 25" in sql
    assert "AS age_bin" in sql
    assert "GROUP BY age_bin" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 至少 2 个年龄段有客户


def test_dim_by_gender(db_path):
    intent = ParsedIntent(
        metrics=["customer_count"],
        dimensions=["gender"],
    )
    sql = compose(intent)
    assert "GROUP BY gender" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 2


def test_with_income_filter(db_path):
    intent = ParsedIntent(
        metrics=["customer_count"],
        filters={"income_level": "high"},
    )
    sql = compose(intent)
    assert "income_level = 'high'" in sql
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_data_metrics_customer_count.py -v`

- [ ] **Step 3: 扩 `_values.py` 加 `CUSTOMER_FILTER_VALUES`**

```python
# xs_abi/data/metrics/_values.py 末尾追加：
CUSTOMER_FILTER_VALUES = MappingProxyType({
    "gender": frozenset({"M", "F", "OTHER"}),
    "income_level": frozenset({"low", "mid", "high"}),
    "credit_score_bin": frozenset({"1", "2", "3", "4", "5"}),
})
```

- [ ] **Step 4: 写 composer**

```python
# xs_abi/data/metrics/customer_count.py
"""客户数：COUNT(DISTINCT cust_id) FROM dim_customer.

valid_dimensions 含派生 dim age_bin（用 CASE WHEN 表达式）.
"""
from __future__ import annotations

from types import MappingProxyType

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import CUSTOMER_FILTER_VALUES

_AGE_BIN_EXPR = (
    "CASE WHEN age < 25 THEN '<25' "
    "WHEN age < 35 THEN '25-35' "
    "WHEN age < 45 THEN '35-45' "
    "WHEN age < 55 THEN '45-55' "
    "ELSE '55+' END"
)

_SPEC = MetricSpec(
    name="customer_count",
    table="dim_customer",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=(),
    time_col="register_date",
    valid_filter_keys=("gender", "income_level", "credit_score_bin", "province", "city"),
    valid_dimensions=("age_bin", "gender", "province", "city", "income_level", "credit_score_bin", "tag_group"),
    valid_filter_values=CUSTOMER_FILTER_VALUES,
    dim_expressions=MappingProxyType({
        "age_bin": _AGE_BIN_EXPR,
    }),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 5: 运行测试确认通过**

Run: `pytest tests/test_data_metrics_customer_count.py -v`
Expected: 4 PASS

- [ ] **Step 6: 注册 + Commit**

```bash
git add xs_abi/data/metrics/customer_count.py xs_abi/data/metrics/_values.py tests/test_data_metrics_customer_count.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): customer_count A composer with derived age_bin dim"
```

---

## Task 14 — M5: composer `new_customer_count.py`

**Files:**
- Create: `xs_abi/data/metrics/new_customer_count.py`
- Create: `tests/test_data_metrics_new_customer_count.py`
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_data_metrics_new_customer_count.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.new_customer_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_time_range(db_path):
    intent = ParsedIntent(
        metrics=["new_customer_count"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "COUNT(*)" in sql
    assert "FROM dim_customer" in sql
    assert "register_date BETWEEN" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_dim_by_gender(db_path):
    intent = ParsedIntent(
        metrics=["new_customer_count"],
        dimensions=["gender"],
        time_range={"start": "2026-01-01", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY gender" in sql
```

- [ ] **Step 2: 写 composer**

```python
# xs_abi/data/metrics/new_customer_count.py
"""新客数：COUNT(*) FROM dim_customer where register_date in [start, end]."""
from __future__ import annotations

from types import MappingProxyType

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import CUSTOMER_FILTER_VALUES
from xs_abi.data.metrics.customer_count import _AGE_BIN_EXPR

_SPEC = MetricSpec(
    name="new_customer_count",
    table="dim_customer",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="register_date",
    valid_filter_keys=("gender", "income_level", "province", "city"),
    valid_dimensions=("age_bin", "gender", "province", "city", "income_level", "register_date"),
    valid_filter_values=CUSTOMER_FILTER_VALUES,
    dim_expressions=MappingProxyType({
        "age_bin": _AGE_BIN_EXPR,
    }),
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 3: 运行测试确认通过 + 注册 + Commit**

Run: `pytest tests/test_data_metrics_new_customer_count.py -v`

注册 `__init__.py`，然后：

```bash
git add xs_abi/data/metrics/new_customer_count.py tests/test_data_metrics_new_customer_count.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): new_customer_count A composer (time-range filtered count)"
```

---

## Task 15 — M5: composer `collection_case_count.py`

**Files:**
- Create: `xs_abi/data/metrics/collection_case_count.py`
- Create: `tests/test_data_metrics_collection_case_count.py`
- Modify: `xs_abi/data/metrics/_values.py` 扩 COLLECTION_FILTER_VALUES 加 product_type
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 扩 `COLLECTION_FILTER_VALUES`**

```python
# xs_abi/data/metrics/_values.py 中 COLLECTION_FILTER_VALUES 改为：
COLLECTION_FILTER_VALUES = MappingProxyType({
    "enter_stage": frozenset({"M1", "M2", "M3", "M3+"}),
    "product_type": frozenset({"CC", "CL", "AUTO"}),
})
```

- [ ] **Step 2: 写测试**

```python
# tests/test_data_metrics_collection_case_count.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.collection_case_count import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(metrics=["collection_case_count"])
    sql = compose(intent)
    assert "COUNT(*)" in sql
    assert "FROM dwd_collection_case" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert rows[0][0] >= 0


def test_dim_by_stage(db_path):
    intent = ParsedIntent(
        metrics=["collection_case_count"],
        dimensions=["enter_stage"],
    )
    sql = compose(intent)
    assert "GROUP BY enter_stage" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1
```

- [ ] **Step 3: 写 composer**

```python
# xs_abi/data/metrics/collection_case_count.py
"""催收案件数：COUNT(*) FROM dwd_collection_case."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import COLLECTION_FILTER_VALUES

_SPEC = MetricSpec(
    name="collection_case_count",
    table="dwd_collection_case",
    agg_expr="COUNT(*)",
    default_where=(),
    time_col="enter_date",
    valid_filter_keys=("enter_stage", "product_type"),
    valid_dimensions=("enter_stage", "product_type"),
    valid_filter_values=COLLECTION_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 运行测试 + 注册 + Commit**

```bash
git add xs_abi/data/metrics/collection_case_count.py xs_abi/data/metrics/_values.py tests/test_data_metrics_collection_case_count.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): collection_case_count A composer"
```

---

## Task 16 — M5: composer `model_psi.py`

**Files:**
- Create: `xs_abi/data/metrics/model_psi.py`
- Create: `tests/test_data_metrics_model_psi.py`
- Modify: `xs_abi/data/metrics/_values.py` 加 MODEL_MONITOR_FILTER_VALUES
- Modify: `xs_abi/data/metrics/__init__.py`

- [ ] **Step 1: 加 `MODEL_MONITOR_FILTER_VALUES` 到 `_values.py`**

```python
# 末尾追加：
MODEL_MONITOR_FILTER_VALUES = MappingProxyType({
    "model_name": frozenset({"model_v1", "model_v2", "model_v3"}),
})
```

- [ ] **Step 2: 写测试**

```python
# tests/test_data_metrics_model_psi.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_psi import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar(db_path):
    intent = ParsedIntent(
        metrics=["model_psi"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "AVG(psi)" in sql
    assert "FROM dws_model_monitor_daily" in sql
    assert "model_name = 'model_v2'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1


def test_dim_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_psi"],
        dimensions=["model_name"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY model_name" in sql
```

- [ ] **Step 3: 写 composer**

```python
# xs_abi/data/metrics/model_psi.py
"""模型 PSI：AVG(psi) FROM dws_model_monitor_daily."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import MODEL_MONITOR_FILTER_VALUES

_SPEC = MetricSpec(
    name="model_psi",
    table="dws_model_monitor_daily",
    agg_expr="AVG(psi)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=("model_name",),
    valid_filter_values=MODEL_MONITOR_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 4: 运行测试 + 注册 + Commit**

```bash
git add xs_abi/data/metrics/model_psi.py xs_abi/data/metrics/_values.py tests/test_data_metrics_model_psi.py xs_abi/data/metrics/__init__.py
git commit -m "feat(metrics): model_psi A composer"
```

---

## Task 17 — M4: 改造 `model_v2_ks` → `model_ks`（含 manifest 同步 + 临时双名）

**Files:**
- Create: `xs_abi/data/metrics/model_ks.py`
- Create: `tests/test_data_metrics_model_ks.py`
- Delete: `xs_abi/data/metrics/model_v2_ks.py`
- Delete: `tests/test_data_metrics_model_v2_ks.py`
- Modify: `xs_abi/data/metrics/__init__.py`（注册 model_ks + 临时双名 model_v2_ks）
- Modify: `xs_abi/data/manifest.py`（generator 改 metric 名 + 加 model_v1/v3 entries）
- Modify: `data/ground_truth/manifest.yml`（重新生成）

- [ ] **Step 1: 写新 model_ks composer**

```python
# xs_abi/data/metrics/model_ks.py
"""模型 KS：AVG(ks) FROM dws_model_monitor_daily.

无默认 model_name —— 通过 dim/filter 指定；改造自原 model_v2_ks.
"""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import MODEL_MONITOR_FILTER_VALUES

_SPEC = MetricSpec(
    name="model_ks",
    table="dws_model_monitor_daily",
    agg_expr="AVG(ks)",
    default_where=(),
    time_col="stat_date",
    valid_filter_keys=("model_name",),
    valid_dimensions=("model_name",),
    valid_filter_values=MODEL_MONITOR_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

- [ ] **Step 2: 写新测试**

```python
# tests/test_data_metrics_model_ks.py
from __future__ import annotations

import duckdb
import pytest
from pathlib import Path

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics.model_ks import compose


@pytest.fixture(scope="module")
def db_path() -> Path:
    return Path("duckdb/xs_abi.duckdb")


def test_scalar_with_explicit_model(db_path):
    intent = ParsedIntent(
        metrics=["model_ks"],
        filters={"model_name": "model_v2"},
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "AVG(ks)" in sql
    assert "model_name = 'model_v2'" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) == 1
    assert rows[0][0] is not None


def test_dim_by_model(db_path):
    intent = ParsedIntent(
        metrics=["model_ks"],
        dimensions=["model_name"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "GROUP BY model_name" in sql
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(sql).fetchall()
    assert len(rows) >= 1


def test_no_default_model_no_filter(db_path):
    """改造点：不指定 model_name 时不再硬编 model_v2."""
    intent = ParsedIntent(
        metrics=["model_ks"],
        time_range={"start": "2026-03-31", "end": "2026-03-31"},
    )
    sql = compose(intent)
    assert "model_name" not in sql.split("WHERE", 1)[1] if "WHERE" in sql else True
```

- [ ] **Step 3: 运行新测试通过**

Run: `pytest tests/test_data_metrics_model_ks.py -v`
Expected: 3 PASS

- [ ] **Step 4: 改 `__init__.py` 加 model_ks 注册 + 临时双名**

```python
# xs_abi/data/metrics/__init__.py
# 加 import：
from xs_abi.data.metrics.model_ks import compose as _model_ks
# COMPOSERS dict 改：
COMPOSERS = {
    ...
    "model_ks": _model_ks,
    "model_v2_ks": _model_ks,  # 临时双名兼容，下版删
}
# 删除原 from xs_abi.data.metrics.model_v2_ks import compose as _model_v2_ks
```

- [ ] **Step 5: 修改 manifest.py 把 model_v2_ks 改 model_ks 并加 model_v1/v3 entries**

修改 `xs_abi/data/manifest.py` 中的 `# === KS 衰减...===` 段：

```python
# === KS 衰减（model_v2 现有 + model_v1/v3 全新）===
# model_v2: 现有 2 个时间点
for d in ["2025-12-31", "2026-03-31"]:
    filters = {"stat_date": d, "model_name": "model_v2"}
    sql = METRIC_SQL["model_ks"](filters)
    val = con.execute(sql).fetchone()[0] or 0.0
    known_values.append({
        "metric": "model_ks",
        "filters": filters,
        "expected_value": round(float(val), 4),
        "tolerance": 0.02,
    })
# model_v1 和 model_v3 各 1 个新切片
for model in ["model_v1", "model_v3"]:
    filters = {"stat_date": "2026-03-31", "model_name": model}
    try:
        sql = METRIC_SQL["model_ks"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
    except Exception:
        # 造数侧可能没 model_v1/v3 数据 — 暂时跳过
        continue
    known_values.append({
        "metric": "model_ks",
        "filters": filters,
        "expected_value": round(float(val), 4),
        "tolerance": 0.02,
    })
```

注意 `xs_abi/data/metric_sql.py` 是 compat shim，需要确认它把 `model_ks` 名字 dispatch 到 `model_ks.compose`（通过 `__init__.py::COMPOSERS["model_ks"]`）。

- [ ] **Step 6: 重新生成 manifest**

```bash
xs-abi data manifest
```

Expected: 输出含 `metric: model_ks` 多条 entry，旧 `model_v2_ks` 字符串不再出现

- [ ] **Step 7: 跑 verify 确认全过**

```bash
xs-abi data verify
```

Expected: 全过（含 model_ks 各 model_name 切片）

- [ ] **Step 8: 删除旧文件**

```bash
git rm xs_abi/data/metrics/model_v2_ks.py tests/test_data_metrics_model_v2_ks.py
```

如果有 cassette 引用了 model_v2_ks 的题目，重录该 cassette（先 grep 确认）。

- [ ] **Step 9: 跑全套测试确认无回归**

Run: `pytest -v`
Expected: 现有测试全 PASS（双名兼容，旧调用 `COMPOSERS["model_v2_ks"]` 仍能拿到 composer）

- [ ] **Step 10: Commit**

```bash
git add xs_abi/data/metrics/model_ks.py tests/test_data_metrics_model_ks.py xs_abi/data/metrics/__init__.py xs_abi/data/manifest.py data/ground_truth/manifest.yml
git commit -m "refactor(metrics): model_v2_ks → model_ks (model_name 解耦为 dim) + manifest 同步 + 临时双名兼容"
```

---

## Task 18 — M6: manifest.py 加 8 个新 metric 的 generator block

**Files:**
- Modify: `xs_abi/data/manifest.py`
- Modify: `data/ground_truth/manifest.yml`（重新生成）

- [ ] **Step 1: 在 `generate_manifest` 函数体内追加 8 个 generator block**

参考现有 m3 / new_loan_amount / approval_rate 等模式。在 `con.close()` 之前插入：

```python
# === overdue_rate_m1 (3 切片：总体 + CL + AUTO) ===
for filters in [
    {"stat_date": "2026-03-31"},
    {"stat_date": "2026-03-31", "product_type": "CL"},
    {"stat_date": "2026-03-31", "product_type": "AUTO"},
]:
    sql = METRIC_SQL["overdue_rate_m1"](filters)
    val = con.execute(sql).fetchone()[0] or 0.0
    known_values.append({
        "metric": "overdue_rate_m1",
        "filters": filters,
        "expected_value": round(float(val), 6),
        "tolerance": 0.003,
    })

# === reject_rate (4 个月) ===
for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
    filters = {"month": month}
    sql = METRIC_SQL["reject_rate"](filters)
    val = con.execute(sql).fetchone()[0] or 0.0
    known_values.append({
        "metric": "reject_rate",
        "filters": filters,
        "expected_value": round(float(val), 6),
        "tolerance": 0.005,
    })

# === apply_count (4 个月) ===
for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
    filters = {"month": month}
    sql = METRIC_SQL["apply_count"](filters)
    val = con.execute(sql).fetchone()[0] or 0
    known_values.append({
        "metric": "apply_count",
        "filters": filters,
        "expected_value": float(val),
        "tolerance": 1.0,
    })

# === customer_count (总数 + 4 age_bin) ===
for filters in [
    {},  # 总数
    {"age_bin": "<25"},
    {"age_bin": "25-35"},
    {"age_bin": "35-45"},
    {"age_bin": "45-55"},
]:
    sql = METRIC_SQL["customer_count"](filters)
    val = con.execute(sql).fetchone()[0] or 0
    known_values.append({
        "metric": "customer_count",
        "filters": filters,
        "expected_value": float(val),
        "tolerance": 1.0,
    })

# === new_customer_count (4 个月) ===
for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
    filters = {"month": month}
    sql = METRIC_SQL["new_customer_count"](filters)
    val = con.execute(sql).fetchone()[0] or 0
    known_values.append({
        "metric": "new_customer_count",
        "filters": filters,
        "expected_value": float(val),
        "tolerance": 1.0,
    })

# === collection_case_count (3 个 stage) ===
for stage in ["M1", "M2", "M3"]:
    filters = {"enter_stage": stage}
    sql = METRIC_SQL["collection_case_count"](filters)
    val = con.execute(sql).fetchone()[0] or 0
    known_values.append({
        "metric": "collection_case_count",
        "filters": filters,
        "expected_value": float(val),
        "tolerance": 1.0,
    })

# === model_psi (3 个 stat_date model_v2) ===
for d in ["2025-09-30", "2025-12-31", "2026-03-31"]:
    filters = {"stat_date": d, "model_name": "model_v2"}
    sql = METRIC_SQL["model_psi"](filters)
    val = con.execute(sql).fetchone()[0] or 0.0
    known_values.append({
        "metric": "model_psi",
        "filters": filters,
        "expected_value": round(float(val), 4),
        "tolerance": 0.05,
    })
```

注意：`METRIC_SQL["X"](filters)` 调用方式假设 `xs_abi/data/metric_sql.py` compat shim 把 dict filters 转为 ParsedIntent。如果接口不一致，参考 `manifest.py` 中现有 metric 调用方式（如 `overdue_rate_m3`）。

- [ ] **Step 2: 重新生成 manifest**

```bash
xs-abi data manifest
```

Expected: manifest.yml 包含 ~48 条 entries（现有 20 + 新 28；其中 model_v2_ks → model_ks 改名 2 条 + 新增 model_ks 2 条）

- [ ] **Step 3: 跑 verify 确认 48/48 全过**

```bash
xs-abi data verify
```

Expected: `验证通过 48/48`（具体数字取决于 model_v1/v3 是否有数据）

- [ ] **Step 4: 修任何 verify 失败的 entry**

如果某 entry 数值偏差 → 检查造数侧（`xs_abi/data/generators/`）是否如预期；不要为了过测试硬调 tolerance。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/manifest.py data/ground_truth/manifest.yml
git commit -m "feat(manifest): 加 8 个新 metric 的 generator + ~28 条新 entries (total 48)"
```

---

## Task 19 — M7: result_chart.py 加 pie / funnel / bar_stacked / bignumber

**Files:**
- Modify: `xs_abi/app/components/result_chart.py`
- Modify: `tests/test_app_chart_picker.py`（如果不存在则改 test_agents_viz_picker.py 或新建）

- [ ] **Step 1: 在 `result_chart.py` 加 4 个 ECharts option 函数**

在 `build_echart_option` 之前 / 之后追加：

```python
def _pie_option(columns: list[str], rows: list[list]) -> dict:
    """环形饼图 — 单维分类构成."""
    if not rows or len(columns) < 2:
        return {"_skip": True}
    name_col = columns[0]
    value_col = columns[1]
    data = [{"name": str(r[0]), "value": r[1]} for r in rows]
    total = sum(r[1] for r in rows if r[1] is not None)
    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {"orient": "vertical", "right": 10, "top": "middle"},
        "series": [{
            "type": "pie",
            "radius": ["40%", "70%"],
            "center": ["40%", "50%"],
            "label": {"formatter": "{b}\n{d}%"},
            "data": data,
        }],
        "graphic": [{
            "type": "text", "left": "40%", "top": "middle",
            "style": {
                "text": _format_value(total),
                "textAlign": "center",
                "fontSize": 18, "fontWeight": "bold",
                "fill": COLORS["primary"],
            },
        }],
    }


def _funnel_option(columns: list[str], rows: list[list]) -> dict:
    """漏斗图 — stage 流失."""
    if not rows or len(columns) < 2:
        return {"_skip": True}
    sorted_rows = sorted(rows, key=lambda r: r[1] or 0, reverse=True)
    data = [{"name": str(r[0]), "value": r[1]} for r in sorted_rows]
    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c}"},
        "series": [{
            "type": "funnel",
            "left": "10%", "top": 20, "bottom": 20, "width": "80%",
            "min": 0, "sort": "descending", "gap": 2,
            "label": {"show": True, "position": "inside"},
            "labelLine": {"length": 10, "lineStyle": {"width": 1, "type": "solid"}},
            "data": data,
        }],
    }


def _bignumber_option(columns: list[str], rows: list[list]) -> dict:
    """大数字 KPI（PoC 阶段不做同/环比，仅大字号）."""
    if not rows or len(rows[0]) < 1:
        return {"_skip": True}
    value = rows[0][0]
    text = _format_value(value)
    return {
        "graphic": [{
            "type": "text", "left": "center", "top": "middle",
            "style": {
                "text": text,
                "fontSize": 64,
                "fontWeight": "bold",
                "fill": COLORS["primary"],
            },
        }],
    }
```

- [ ] **Step 2: 改 `_bar_option` 加 stacked 参数**

定位 `if chart_type == "bar":` 段，重构为函数 `_bar_option(columns, rows, stacked=False)`：

```python
def _bar_option(columns: list[str], rows: list[list], stacked: bool = False) -> dict:
    """柱状图 — 默认普通柱；stacked=True 为堆叠柱."""
    if not rows:
        return {"_skip": True}
    if not stacked or len(columns) < 3:
        # 单维 bar
        x_data = [str(r[0]) for r in rows]
        y_data = [r[1] if len(r) > 1 else None for r in rows]
        return {
            "xAxis": {"type": "category", "data": x_data},
            "yAxis": {"type": "value"},
            "series": [{"type": "bar", "data": y_data, "itemStyle": {"color": COLORS["primary"]}}],
            "tooltip": {"trigger": "axis"},
            "grid": {"top": 20, "bottom": 40, "left": 50, "right": 20},
        }
    # 堆叠：[dim1, dim2, value]
    dim1_vals = sorted(set(r[0] for r in rows))
    dim2_vals = sorted(set(r[1] for r in rows))
    series = []
    for d2 in dim2_vals:
        s_data = []
        for d1 in dim1_vals:
            v = next((r[2] for r in rows if r[0] == d1 and r[1] == d2), 0)
            s_data.append(v)
        series.append({"name": str(d2), "type": "bar", "stack": "total", "data": s_data})
    return {
        "xAxis": {"type": "category", "data": [str(d) for d in dim1_vals]},
        "yAxis": {"type": "value"},
        "series": series,
        "legend": {"data": [str(d) for d in dim2_vals]},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"top": 40, "bottom": 40, "left": 50, "right": 20},
    }
```

- [ ] **Step 3: 改 `build_echart_option` 主 dispatch 加新分支**

```python
def build_echart_option(columns, rows, chart_type) -> dict:
    if chart_type == "table":         return {"_skip": True}
    if chart_type == "kpi":           return _kpi_option(columns, rows)
    if chart_type == "bignumber":     return _bignumber_option(columns, rows)
    if chart_type == "line":          return _line_option(columns, rows)
    if chart_type == "bar":           return _bar_option(columns, rows, stacked=False)
    if chart_type == "bar_stacked":   return _bar_option(columns, rows, stacked=True)
    if chart_type == "pie":           return _pie_option(columns, rows)
    if chart_type == "funnel":        return _funnel_option(columns, rows)
    return {"_skip": True}
```

注意：把现有 `if chart_type == "kpi":` / `"line"` 内联段改为 `_kpi_option(...)` / `_line_option(...)` 函数提取，便于复用。

- [ ] **Step 4: 加 4 个图表的单测（追加到 tests/test_app_chart_picker.py 或新建 tests/test_app_result_chart.py）**

```python
# tests/test_app_result_chart.py
"""新图表 ECharts option 渲染测试."""
from __future__ import annotations

from xs_abi.app.components.result_chart import build_echart_option


def test_pie_option():
    opt = build_echart_option(
        columns=["product_type", "count"],
        rows=[["CC", 100], ["CL", 200], ["AUTO", 50]],
        chart_type="pie",
    )
    assert opt["series"][0]["type"] == "pie"
    assert len(opt["series"][0]["data"]) == 3
    assert opt["graphic"][0]["style"]["text"]  # 中心总数


def test_funnel_option_sorted_descending():
    opt = build_echart_option(
        columns=["enter_stage", "count"],
        rows=[["M1", 30], ["M2", 100], ["M3", 10]],
        chart_type="funnel",
    )
    series = opt["series"][0]
    assert series["type"] == "funnel"
    # 验证已按 value 降序：M2(100) → M1(30) → M3(10)
    assert [d["name"] for d in series["data"]] == ["M2", "M1", "M3"]


def test_bar_stacked():
    opt = build_echart_option(
        columns=["month", "product_type", "amount"],
        rows=[
            ["2026-01", "CC", 100],
            ["2026-01", "CL", 200],
            ["2026-02", "CC", 150],
            ["2026-02", "CL", 250],
        ],
        chart_type="bar_stacked",
    )
    assert len(opt["series"]) == 2  # 2 product_type
    for s in opt["series"]:
        assert s["stack"] == "total"


def test_bignumber():
    opt = build_echart_option(
        columns=["count"], rows=[[12345]],
        chart_type="bignumber",
    )
    assert opt["graphic"][0]["style"]["fontSize"] == 64
    assert "12,345" in opt["graphic"][0]["style"]["text"] or "1.23万" in opt["graphic"][0]["style"]["text"]
```

- [ ] **Step 5: 运行单测**

Run: `pytest tests/test_app_result_chart.py -v`
Expected: 4 PASS

- [ ] **Step 6: Commit**

```bash
git add xs_abi/app/components/result_chart.py tests/test_app_result_chart.py
git commit -m "feat(app): result_chart 加 pie/funnel/bignumber + bar_stacked"
```

---

## Task 20 — M7: viz_picker.py 加 4 条新规则 + prompt 扩展

**Files:**
- Modify: `xs_abi/agents/viz_picker.py`
- Modify: `xs_abi/agents/prompts/viz_picker.j2`
- Modify: `tests/test_agents_viz_picker.py`

- [ ] **Step 1: 写规则单测（先看现有测试结构）**

```python
# 追加到 tests/test_agents_viz_picker.py
def test_pick_pie_for_categorical_dim_few_rows():
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["product_type", "count"],
        rows=[["CC", 100], ["CL", 200]],
        intent=None,
    )
    assert chart_type == "pie"


def test_pick_funnel_for_stage_dim():
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["enter_stage", "count"],
        rows=[["M1", 100], ["M2", 50], ["M3", 10]],
        intent=None,
    )
    assert chart_type == "funnel"


def test_pick_bar_stacked_for_three_columns():
    from xs_abi.agents.viz_picker import pick_viz
    chart_type, _ = pick_viz(
        columns=["month", "product_type", "amount"],
        rows=[["2026-01", "CC", 100], ["2026-01", "CL", 200]],
        intent=None,
    )
    assert chart_type == "bar_stacked"
```

- [ ] **Step 2: 在 `viz_picker.py` 加 3 条新规则函数（放在 LLM fallback 之前）**

```python
_PIE_DIMS = {
    "product_type", "channel", "region", "gender", "income_level",
    "age_bin", "credit_score_bin", "tag_group", "exit_reason",
    "decision", "score_bin", "model_name", "loan_status",
}

_FUNNEL_DIMS = {"enter_stage", "decision", "apply_status", "exit_reason"}


def _rule_pie(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    if len(columns) == 2 and 1 <= len(rows) <= 10 and columns[0] in _PIE_DIMS:
        from xs_abi.app.components.result_chart import build_echart_option
        return ("pie", build_echart_option(columns, rows, "pie"))
    return None


def _rule_funnel(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    if len(columns) == 2 and rows and columns[0] in _FUNNEL_DIMS:
        from xs_abi.app.components.result_chart import build_echart_option
        return ("funnel", build_echart_option(columns, rows, "funnel"))
    return None


def _rule_bar_stacked(columns: list[str], rows: list[list]) -> tuple[str, dict] | None:
    if len(columns) == 3 and rows:
        from xs_abi.app.components.result_chart import build_echart_option
        return ("bar_stacked", build_echart_option(columns, rows, "bar_stacked"))
    return None
```

- [ ] **Step 3: 把 3 条新规则插到 `pick_viz` 主函数的规则链**

定位 `pick_viz` 函数体，在现有 `_rule_*` 调用之前插：

```python
# 优先级：pie > funnel > bar_stacked > 现有规则
for rule in (_rule_pie, _rule_funnel, _rule_bar_stacked):
    result = rule(columns, rows)
    if result:
        return result
# ... 现有规则继续
```

- [ ] **Step 4: 扩 `viz_picker.j2` prompt 候选枚举**

定位 prompt 文件中"chart_type 可选" / "candidate types" 段落，从 `[kpi, line, bar, table]` 扩为 `[kpi, bignumber, line, bar, bar_stacked, pie, funnel, table]`，每种加一行说明：

```
- kpi / bignumber: 单值（kpi 默认；bignumber 强调对比）
- line: 时间序列趋势
- bar / bar_stacked: 单维 / 二维 GROUP BY
- pie: 单维构成（≤10 行）
- funnel: stage 流失（M1→M2→M3）
- table: 兜底
```

- [ ] **Step 5: 跑 viz_picker 测试**

Run: `pytest tests/test_agents_viz_picker.py -v`
Expected: 现有测试 + 3 个新测试全 PASS

- [ ] **Step 6: Commit**

```bash
git add xs_abi/agents/viz_picker.py xs_abi/agents/prompts/viz_picker.j2 tests/test_agents_viz_picker.py
git commit -m "feat(viz_picker): 加 pie/funnel/bar_stacked 3 条新规则 + LLM 兜底候选扩到 8"
```

---

## Task 21 — M8: 扩展 `sql_composer.py::_SCHEMA_DDL` 加新 9 张表节选

**Files:**
- Modify: `xs_abi/agents/sql_composer.py`

- [ ] **Step 1: 在 `_SCHEMA_DDL` 字符串末尾追加 9 张表节选**

每张表只暴露最常用字段（不必全列出避免 prompt 膨胀）。在现有 4 张表 DDL 之后追加：

```python
_SCHEMA_DDL = """
... 现有 4 张表 ...

-- 客户主表
CREATE TABLE dim_customer (
    cust_id STRING, age INT, gender STRING,
    city STRING, province STRING, income_level STRING,
    credit_score_bin INT, register_date DATE
);

-- 客户标签
CREATE TABLE dim_customer_tag (
    cust_id STRING, tag_group STRING, tag_value STRING,
    effective_date DATE, expire_date DATE
);

-- 产品主表
CREATE TABLE dim_product (
    product_type STRING, product_name STRING,
    product_category STRING, term_months INT, rate_range STRING
);

-- 还款流水
CREATE TABLE dwd_repayment_record (
    loan_id STRING, repayment_date DATE,
    amount DECIMAL(18,2), principal DECIMAL(18,2),
    interest DECIMAL(18,2), penalty DECIMAL(18,2),
    period_no INT, repayment_type STRING
);

-- 模型评分
CREATE TABLE dwd_model_score (
    apply_id STRING, cust_id STRING,
    model_name STRING, model_version STRING,
    score DOUBLE, score_bin INT, score_date DATE
);

-- 策略决策
CREATE TABLE dwd_strategy_decision (
    apply_id STRING, cust_id STRING,
    strategy_name STRING, strategy_version STRING,
    rule_hit STRING, decision STRING, decision_date DATE
);

-- 特征值
CREATE TABLE dwd_feature_value (
    cust_id STRING, apply_date DATE,
    feature_name STRING, feature_value DOUBLE,
    feature_value_str STRING, feature_bin INT
);

-- 催收行为
CREATE TABLE dwd_collection_action (
    action_id STRING, case_id STRING,
    action_date DATE, action_type STRING,
    contact_result STRING,
    promise_date DATE, promise_amount DECIMAL(18,2)
);
""".strip()
```

注意：`dws_model_monitor_daily` 和 `dwd_collection_case` 在现有 DDL 已有，不重复加。

- [ ] **Step 2: 跑 vcr cassette 测试，看是否 prompt 变化导致回放失败**

Run: `pytest tests/test_integration_vcr.py -m "llm_real and integration" -v`
Expected: 5 个 cassette 测试 — 可能部分失败（prompt 变长 → LLM 输出可能微调）

- [ ] **Step 3: 重录失败的 cassette**

Run: `VCR_RECORD_MODE=all pytest tests/test_integration_vcr.py -m "llm_real and integration" -v`
检查每个题的 LLM 输出仍合理（path 正确、SQL 语义正确），不要盲信。

- [ ] **Step 4: Commit**

```bash
git add xs_abi/agents/sql_composer.py tests/cassettes/
git commit -m "feat(sql_composer): _SCHEMA_DDL 扩 9 张新表节选 + cassette 重录"
```

---

## Task 22 — M9: 端到端 UAT（每域 2 题 + 4 图表手测）

**Files:**
- Create: `docs/superpowers/notes/2026-04-XX-phase4c-semantic-expansion-uat.md`

- [ ] **Step 1: 启动 web**

```bash
xs-abi data build       # 重新造数（如果需要）
xs-abi data manifest    # 重新生成 manifest
xs-abi data verify      # 期望 48/48
xs-abi web --port 8080
```

- [ ] **Step 2: 浏览器跑 12 题（每域 2 题）**

打开 `http://localhost:8080`，按下表跑题，记录实际 path / chart_type / 结果合理性 / 失败原因：

| # | 域 | 题 | 期望 path | 期望 chart |
|---|---|---|---|---|
| 1 | asset_quality | 今年三月份消费贷的 M1+ 逾期率 | A | kpi |
| 2 | asset_quality | 平均放款金额按产品类型拆 | C（avg_loan_amount 走 C）| pie 或 bar |
| 3 | credit_application | 上月审批拒绝率 | A | kpi |
| 4 | credit_application | 近 3 个月申请数趋势 | A | line |
| 5 | credit_application | model_v2 最近 KS | A | kpi |
| 6 | credit_application | 各模型 PSI 对比 | A | bar 或 bar_stacked |
| 7 | customer | 客户总数 | A | kpi 或 bignumber |
| 8 | customer | 客户数按年龄段 | A（派生 dim age_bin）| pie |
| 9 | product | 产品组合（仅 dim 验证）| 走 C 路径自由查询 | table |
| 10 | collection | M3 催收回收率 | A | kpi |
| 11 | collection | 催收案件数按 stage | A | funnel |
| 12 | collection | 催收行为类型分布 | C（无 metric，C 路径生成）| pie 或 bar |

- [ ] **Step 3: 写 UAT 报告**

```bash
# 文件名按今天日期，例如 2026-05-04
$EDITOR docs/superpowers/notes/2026-05-04-phase4c-semantic-expansion-uat.md
```

报告含：
- 12 题的 actual path / chart / 结果摘要
- 失败题 / 部分失败题（含哪个 agent 出错、错误归因）
- 4 个新图表（pie/funnel/bar_stacked/bignumber）各显示 1 例的截图描述
- 已知系统问题（如有）

- [ ] **Step 4: 修关键缺陷**

如果有 ≥ 50% 题挂 → 检查相关 composer / Planner prompt（Planner 可能没认识到新 metric）；新加 metric 同义词补全；最坏情况增量补 prompt 提示。

- [ ] **Step 5: Commit UAT 文档**

```bash
git add docs/superpowers/notes/2026-05-04-phase4c-semantic-expansion-uat.md
git commit -m "docs(phase4c): UAT 12 题 + 4 图表验收"
```

---

## Task 23 — M10: README + 顶部进度 + 顶层提交

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 顶部 quote 段加 Phase 4c**

定位 README 顶部：

```markdown
> Phase 4a ✓ 单一 SOT 的 6 个 metric composer + A 路径扩展 + A→C 降级
> Phase 4b ✓ C 路径 Validator + 单轮 Refiner + 前端 error UX
> **Phase 4c ✓ 语义指标库扩充（5 域 / 12 张表全覆盖 / 18 个 metric / 4 个新图表）**
> Phase 4d ⏳ Critic agent
> Phase 4e ⏳ Benchmark 30 题 + Golden SQL 库
```

并改顶部"当前进度"行的日期 / 描述。

- [ ] **Step 2: 业务表清单段标注全部进语义层**

定位"业务表清单（12 张）"段，每行末尾追加"✓"标记表已进语义层；如果格式允许加一列"语义层"列。

- [ ] **Step 3: "已实现的业务故事"段补全**

PSI 漂移 / 模型衰减 / 催收漏斗 3 个故事现在有 metric 可查（model_psi / model_ks / collection_recovery_rate + collection_case_count），更新表格"在数据里怎么看"列。

- [ ] **Step 4: 在 Phase 4b 段末尾追加 Phase 4c 段**

```markdown

## Phase 4c — 语义指标库扩充

把现有 12 张表的能力对齐到语义层，新增 12 个 metric（9 进 A 路径 composer + 3 仅 YAML 走 C 路径），4 个新前端图表（pie/funnel/bar_stacked/bignumber）。

- **5 个 YAML 域文件**：asset_quality（扩）+ customer / product / credit_application / collection（新）
- **18 个 metric**（原 6 + 新 12）：6 metric × 4 形态的 A 路径基础 + 客户 / 产品 / 风控 / 催收专题
- **15+ 新 dimensions**：含 2 个派生维度（age_bin / term_bin）通过 YAML expression 字段实现
- **9 个新/改造 A composer + 3 个仅 YAML 走 C 路径**
- **breaking change**: `model_v2_ks` → `model_ks`，model_name 解耦为 dim
- **manifest 总数 20 → 48**

详见 [`docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`](docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md)。
```

- [ ] **Step 5: 最末段"设计与实施文档"追加 4c 链接**

```markdown
- Phase 4c 设计稿：[`docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`](docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md)
- Phase 4c 实施计划：[`docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md`](docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md)
- Phase 4c UAT 记录：[`docs/superpowers/notes/2026-05-04-phase4c-semantic-expansion-uat.md`](docs/superpowers/notes/2026-05-04-phase4c-semantic-expansion-uat.md)
```

- [ ] **Step 6: 跑全套测试 + verify 最终确认**

```bash
pytest -v
xs-abi schema lint
xs-abi data verify
```

Expected: pytest 全绿（≥ 290）；schema lint 通过；verify 48/48

- [ ] **Step 7: 最终 Commit**

```bash
git add README.md
git commit -m "docs(phase4c): README 更新 + 顶部进度 4c ✓"
```

---

## Self-Review

- ✅ Spec coverage: 5 YAML files (Tasks 4-8) / 9 A composers (Tasks 10-17) / manifest sync (Task 18) / 4 charts + viz_picker (Tasks 19-20) / schema_ddl (Task 21) / UAT (Task 22) / README (Task 23) / pre-tasks (Tasks 1-3) / 删 join (Task 9) — 全部覆盖
- ✅ Type consistency: `Dimension.source` 加 `expression` (Task 2) → `MetricSpec.dim_expressions` (Task 3) → 在 `customer_count.py` 用 (Task 13)；`MODEL_MONITOR_FILTER_VALUES` (Task 16) 在 model_psi 和 model_ks (Task 17) 都用；`CUSTOMER_FILTER_VALUES` (Task 13) 在 new_customer_count (Task 14) 也用
- ✅ Placeholders: 0 个 TBD/TODO/"实现后续"
- ✅ TDD pattern: 每个 composer Task 有 fail test → 实现 → pass test → commit 完整循环

## 关键风险点（执行时注意）

1. **派生 dim 在 GROUP BY 用 alias** —— DuckDB 应该支持（很多 dialect 不支持）；如果 customer_count test_dim_by_age_bin 挂，fallback 用 `GROUP BY <expression>` 而不是 alias
2. **manifest 28 条新 entries 可能数值偏离** —— 不要盲调 tolerance；优先回看 `xs_abi/data/generators/` 是否符合预期
3. **`xs_abi/data/metric_sql.py` compat shim 接口** —— Task 17/18 假设它能 dispatch 新 metric；若失败，先改 compat shim 让 `METRIC_SQL["customer_count"](filters)` 能工作
4. **vcr cassette 在 Task 21 必然失败** —— prompt schema_ddl 变长会让 LLM 输出微变；接受重录但要人工 review
5. **`model_v2_ks` 双名兼容** —— Phase 4d 之前删除别名（在 `__init__.py::COMPOSERS` 删除 `"model_v2_ks": _model_ks`）

## 推荐执行节奏

主线（关键路径）：Tasks 1-2-3 → 4-5-6-7-8 → 10-11-12-13-14-15-16-17 → 18 → 22 → 23
副线（可并行）：Tasks 19-20 与 10-17 同时；Task 21 在 8 之后任意时间
约 7 工作日，1 人并行可压到 5-6 天。
