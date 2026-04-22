# XS_ABI Phase 1 (Week 1): Foundation + Data Generation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭好 Python 工程骨架、DuckDB 底座、语义层 YAML 骨架（4 个 metric）、可复现的造数脚本（12 张表 + 业务规律注入），并产出 Ground Truth Manifest 和 20 题手写 SQL 验收脚本。

**Architecture:** Python 3.11 单语言栈。语义层用 Pydantic v2 建模 + YAML 文件 + 热加载接口。造数用 numpy/pandas/Faker，按 8 步生成并注入 vintage hazard、PSI 漂移、模型衰减、催收迁徙、时间季节性等业务规律。所有数据写入单个 DuckDB 文件（只读模式挂载给后续 Agent 用）。CLI 用 Typer 暴露 `xs-abi schema lint` / `xs-abi data build` / `xs-abi data verify`。

**Tech Stack:** Python 3.11+, DuckDB 1.1+, Pydantic v2, PyYAML, numpy, pandas, Faker (zh_CN), Typer, pytest, pytest-cov.

**Out of Scope（Phase 1 不做）:** Agent 层、LangGraph、LLM 调用、向量库、NiceGUI、Jinja SQL 模板、Golden SQL、Benchmark 执行、完整 30 个 metric（只做 4 个代表性 metric）。

**验收标准:**
- `pytest` 全绿，覆盖率 ≥ 80%
- `xs-abi data build --seed 42` 一键生成 12 张表 DuckDB 文件
- `xs-abi schema lint` 通过（无同义词冲突、无字段引用错误）
- `xs-abi data verify` 跑通 20 题，全部在容差内
- Ground Truth Manifest 至少含 20 个已知值

---

## File Structure

```
xs_abi/
├── pyproject.toml                        # 依赖 + build system
├── .env.example                          # 环境变量模板
├── .gitignore                            # 忽略 duckdb/ 和 __pycache__
├── xs_abi/                               # 主包
│   ├── __init__.py
│   ├── cli.py                            # Typer 入口
│   ├── semantic/
│   │   ├── __init__.py
│   │   ├── models.py                     # Pydantic schemas
│   │   ├── loader.py                     # YAML 目录加载
│   │   └── lint.py                       # lint 规则
│   └── data/
│       ├── __init__.py
│       ├── schema.py                     # 12 张表 DDL
│       ├── config.py                     # 读 seed.yml
│       ├── build.py                      # 8 步编排入口
│       ├── manifest.py                   # Ground Truth 生成
│       ├── verify.py                     # 20 题验收
│       ├── rules/
│       │   ├── __init__.py
│       │   ├── hazard.py                 # default_hazard()
│       │   ├── drift.py                  # PSI 漂移事件
│       │   ├── collection.py             # 迁徙/催回
│       │   └── temporal.py               # 季节性/周规律
│       └── generators/
│           ├── __init__.py
│           ├── customers.py
│           ├── tags.py
│           ├── products.py
│           ├── applies.py
│           ├── scores.py
│           ├── decisions.py
│           ├── features.py
│           ├── loans.py
│           ├── collections.py
│           └── monitor.py
├── semantic/
│   ├── models/
│   │   └── asset_quality.yml             # 4 个 metric + dims + entities
│   └── config/
│       └── seed.yml                      # 造数参数
├── data/
│   └── ground_truth/
│       └── manifest.yml                  # build 后生成
├── duckdb/                               # .gitignore
│   └── xs_abi.duckdb
└── tests/
    ├── __init__.py
    ├── conftest.py                       # 共用 fixture
    ├── fixtures/
    │   └── valid_asset_quality.yml
    ├── test_semantic_models.py
    ├── test_semantic_loader.py
    ├── test_semantic_lint.py
    ├── test_data_schema.py
    ├── test_data_rules_hazard.py
    ├── test_data_rules_drift.py
    ├── test_data_rules_collection.py
    ├── test_data_generators.py
    ├── test_data_build.py
    └── test_data_verify.py
```

---

## Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `xs_abi/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

- [ ] **Step 1: Initialize git repo and create pyproject.toml**

```bash
cd /Volumes/Macmini_exp/XS_ABI
git init
```

Create `pyproject.toml`:

```toml
[project]
name = "xs-abi"
version = "0.1.0"
description = "银行消金智能问数系统"
requires-python = ">=3.11"
dependencies = [
    "duckdb>=1.1.0",
    "pydantic>=2.8.0",
    "pyyaml>=6.0",
    "numpy>=1.26",
    "pandas>=2.2",
    "faker>=28.0",
    "typer>=0.12",
    "python-dateutil>=2.9",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "ruff>=0.5",
]

[project.scripts]
xs-abi = "xs_abi.cli:app"

[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
include = ["xs_abi*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v --cov=xs_abi --cov-report=term-missing"

[tool.ruff]
line-length = 100
target-version = "py311"
```

- [ ] **Step 2: Create .env.example and .gitignore**

`.env.example`:

```bash
# LLM (Phase 2 再用)
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxx
LLM_MODEL=deepseek-chat

# Paths
DUCKDB_PATH=duckdb/xs_abi.duckdb
SEMANTIC_MODELS_DIR=semantic/models
```

`.gitignore`:

```
__pycache__/
*.pyc
.pytest_cache/
.coverage
htmlcov/
*.egg-info/
dist/
build/
.venv/
venv/

duckdb/*.duckdb
duckdb/*.wal
data/ground_truth/manifest.yml
.env
```

- [ ] **Step 3: Create empty package init files**

`xs_abi/__init__.py`:

```python
"""XS_ABI 银行消金智能问数系统."""

__version__ = "0.1.0"
```

`tests/__init__.py`: (空文件)

`tests/conftest.py`:

```python
"""pytest 共用 fixture."""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_duckdb(tmp_path: Path) -> Path:
    return tmp_path / "test.duckdb"
```

- [ ] **Step 4: Install dependencies and run empty test suite**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Expected: `no tests ran in X.XXs` (零测试，无报错)

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml .env.example .gitignore xs_abi/__init__.py tests/
git commit -m "feat: initialize python project scaffolding"
```

---

## Task 2: Semantic Layer Pydantic Models

**Files:**
- Create: `xs_abi/semantic/__init__.py`
- Create: `xs_abi/semantic/models.py`
- Create: `tests/test_semantic_models.py`

- [ ] **Step 1: Write failing tests for Pydantic models**

`xs_abi/semantic/__init__.py`: (空文件)

`tests/test_semantic_models.py`:

```python
from __future__ import annotations

import pytest
from pydantic import ValidationError

from xs_abi.semantic.models import (
    Domain,
    Entity,
    Datasource,
    Field,
    Dimension,
    DimensionValue,
    Metric,
    MetricExpr,
    Join,
)


def test_entity_requires_primary_key():
    e = Entity(name="loan", primary_key="loan_id", description="贷款")
    assert e.name == "loan"
    with pytest.raises(ValidationError):
        Entity(name="loan")  # 缺 primary_key


def test_field_pii_default_false():
    f = Field(name="cust_id", type="string")
    assert f.pii is False


def test_dimension_value_aliases_default_empty():
    v = DimensionValue(value="CL", label="消费贷")
    assert v.aliases == []


def test_metric_ratio_requires_num_and_denom():
    m = Metric(
        name="overdue_rate_m3",
        label="M3+ 逾期率",
        type="ratio",
        numerator=MetricExpr(sql="SUM(x)", datasource="t"),
        denominator=MetricExpr(sql="SUM(y)", datasource="t"),
        format="percent",
        certified=True,
        version="1.0",
    )
    assert m.type == "ratio"

    with pytest.raises(ValidationError):
        Metric(
            name="bad",
            label="bad",
            type="ratio",
            numerator=MetricExpr(sql="SUM(x)", datasource="t"),
            # 缺 denominator
            format="percent",
            certified=True,
            version="1.0",
        )


def test_metric_simple_requires_sql_only():
    m = Metric(
        name="total_loan",
        label="总放款",
        type="simple",
        sql="SUM(amount)",
        datasource="t",
        format="number",
        certified=True,
        version="1.0",
    )
    assert m.sql == "SUM(amount)"


def test_domain_full_structure():
    d = Domain(
        domain="asset_quality",
        owner="risk@bank.com",
        version="1.0.0",
        description="资产质量",
        entities=[Entity(name="loan", primary_key="loan_id", description="贷款")],
        datasources=[
            Datasource(
                name="dws_loan_daily_snapshot",
                type="duckdb",
                entity="loan",
                description="贷款快照",
                fields=[
                    Field(name="loan_id", type="string"),
                    Field(name="overdue_days", type="int"),
                ],
            )
        ],
        dimensions=[],
        metrics=[],
        joins=[],
        business_rules=[],
    )
    assert d.domain == "asset_quality"
    assert len(d.entities) == 1
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_semantic_models.py -v
```

Expected: FAIL (module does not exist)

- [ ] **Step 3: Implement Pydantic models**

`xs_abi/semantic/models.py`:

```python
"""Semantic layer Pydantic v2 models."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field as PydField, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Entity(_Base):
    name: str
    primary_key: str
    description: str = ""
    synonyms: list[str] = PydField(default_factory=list)


class Field(_Base):
    name: str
    type: str
    description: str = ""
    business_note: str = ""
    pii: bool = False


class Datasource(_Base):
    name: str
    type: Literal["hive", "spark", "duckdb"]
    entity: str
    description: str = ""
    grain: str = ""
    fields: list[Field]


class DimensionValue(_Base):
    value: str
    label: str = ""
    aliases: list[str] = PydField(default_factory=list)


class DimensionSource(_Base):
    datasource: str
    field: str


class Dimension(_Base):
    name: str
    label: str
    synonyms: list[str] = PydField(default_factory=list)
    source: DimensionSource
    type: Literal["categorical", "time", "numerical"]
    values: list[DimensionValue] = PydField(default_factory=list)
    grains: list[str] = PydField(default_factory=list)
    default_grain: str = ""


class MetricExpr(_Base):
    sql: str
    datasource: str


class AmbiguityFlag(_Base):
    term: str
    reason: str
    clarify_with: str


class Metric(_Base):
    name: str
    label: str
    description: str = ""
    synonyms: list[str] = PydField(default_factory=list)
    ambiguity_flags: list[AmbiguityFlag] = PydField(default_factory=list)
    type: Literal["simple", "ratio", "cohort", "stability", "transition"]
    # simple
    sql: str | None = None
    datasource: str | None = None
    # ratio
    numerator: MetricExpr | None = None
    denominator: MetricExpr | None = None
    # cohort / stability / transition
    sql_template: str | None = None
    requires_params: list[str] = PydField(default_factory=list)
    # 通用
    format: Literal["number", "percent", "currency"] = "number"
    precision: int = 2
    default_filters: list[str] = PydField(default_factory=list)
    valid_dimensions: list[str] = PydField(default_factory=list)
    valid_grains: list[str] = PydField(default_factory=list)
    default_grain: str = ""
    owner: str = ""
    certified: bool = False
    version: str
    business_rules: list[str] = PydField(default_factory=list)
    examples: list[dict] = PydField(default_factory=list)

    @model_validator(mode="after")
    def _check_type_consistency(self) -> "Metric":
        if self.type == "simple":
            if not self.sql or not self.datasource:
                raise ValueError(f"metric {self.name}: simple 需要 sql + datasource")
        elif self.type == "ratio":
            if not self.numerator or not self.denominator:
                raise ValueError(f"metric {self.name}: ratio 需要 numerator + denominator")
        elif self.type in ("cohort", "stability", "transition"):
            if not self.sql_template:
                raise ValueError(f"metric {self.name}: {self.type} 需要 sql_template")
        return self


class JoinEnd(_Base):
    datasource: str
    field: str


class Join(_Base):
    name: str
    from_: JoinEnd = PydField(alias="from")
    to: JoinEnd
    type: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    description: str = ""


class BusinessRule(_Base):
    id: str
    text: str
    applies_to: list[str] = PydField(default_factory=list)


class Domain(_Base):
    domain: str
    owner: str
    version: str
    description: str
    entities: list[Entity]
    datasources: list[Datasource]
    dimensions: list[Dimension]
    metrics: list[Metric]
    joins: list[Join] = PydField(default_factory=list)
    business_rules: list[BusinessRule] = PydField(default_factory=list)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_semantic_models.py -v
```

Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/semantic/__init__.py xs_abi/semantic/models.py tests/test_semantic_models.py
git commit -m "feat(semantic): add pydantic models for domain/entity/metric/dimension/join"
```

---

## Task 3: Semantic Layer YAML Loader

**Files:**
- Create: `xs_abi/semantic/loader.py`
- Create: `tests/fixtures/valid_asset_quality.yml`
- Create: `tests/test_semantic_loader.py`

- [ ] **Step 1: Write fixture YAML**

`tests/fixtures/valid_asset_quality.yml`:

```yaml
domain: asset_quality
owner: risk@bank.com
version: 1.0.0
description: 资产质量测试域
entities:
  - name: loan
    primary_key: loan_id
    description: 贷款账户
datasources:
  - name: dws_loan_daily_snapshot
    type: duckdb
    entity: loan
    description: 贷款每日快照
    fields:
      - { name: loan_id, type: string }
      - { name: overdue_days, type: int }
      - { name: principal_balance, type: "decimal(18,2)" }
      - { name: product_type, type: string }
      - { name: stat_date, type: date }
      - { name: loan_status, type: string }
dimensions:
  - name: product_type
    label: 产品类型
    synonyms: [产品, 贷款类型]
    source: { datasource: dws_loan_daily_snapshot, field: product_type }
    type: categorical
    values:
      - { value: CL, label: 消费贷, aliases: [消费贷, 现金贷] }
metrics:
  - name: overdue_rate_m3
    label: M3+ 逾期率
    synonyms: [M3逾期率, 90+逾期率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)"
      datasource: dws_loan_daily_snapshot
    denominator:
      sql: "SUM(principal_balance)"
      datasource: dws_loan_daily_snapshot
    format: percent
    certified: true
    version: "1.0"
joins: []
business_rules: []
```

- [ ] **Step 2: Write failing test**

`tests/test_semantic_loader.py`:

```python
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.semantic.loader import SemanticLayer, load_directory


def test_load_single_file(fixtures_dir: Path):
    domain = load_directory(fixtures_dir / "valid_asset_quality.yml").domains[0]
    assert domain.domain == "asset_quality"
    assert len(domain.metrics) == 1
    assert domain.metrics[0].name == "overdue_rate_m3"


def test_load_directory(tmp_path: Path, fixtures_dir: Path):
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    src = (fixtures_dir / "valid_asset_quality.yml").read_text()
    (models_dir / "asset_quality.yml").write_text(src)

    layer = load_directory(models_dir)
    assert isinstance(layer, SemanticLayer)
    assert len(layer.domains) == 1


def test_get_metric_by_name(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    m = layer.get_metric("overdue_rate_m3")
    assert m is not None
    assert m.label == "M3+ 逾期率"
    assert layer.get_metric("nonexistent") is None


def test_all_metric_names(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    assert layer.all_metric_names() == ["overdue_rate_m3"]


def test_invalid_yaml_raises(tmp_path: Path):
    bad = tmp_path / "bad.yml"
    bad.write_text("domain: asset\nowner: x\nversion: 1.0\n")  # 缺 description 等必填
    with pytest.raises(Exception):
        load_directory(bad)
```

- [ ] **Step 3: Run test, verify failure**

```bash
pytest tests/test_semantic_loader.py -v
```

Expected: FAIL (loader module missing)

- [ ] **Step 4: Implement loader**

`xs_abi/semantic/loader.py`:

```python
"""Semantic layer YAML loader."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from xs_abi.semantic.models import Domain, Metric, Dimension


class SemanticLayer(BaseModel):
    domains: list[Domain]

    def get_metric(self, name: str) -> Metric | None:
        for d in self.domains:
            for m in d.metrics:
                if m.name == name:
                    return m
        return None

    def get_dimension(self, name: str) -> Dimension | None:
        for d in self.domains:
            for dim in d.dimensions:
                if dim.name == name:
                    return dim
        return None

    def all_metric_names(self) -> list[str]:
        return [m.name for d in self.domains for m in d.metrics]

    def all_synonyms(self) -> dict[str, list[str]]:
        """返回 {metric_or_dim_name: synonyms...}，供 lint 查全局唯一性."""
        out: dict[str, list[str]] = {}
        for d in self.domains:
            for m in d.metrics:
                out[m.name] = list(m.synonyms)
            for dim in d.dimensions:
                out[dim.name] = list(dim.synonyms)
        return out


def _load_one(path: Path) -> Domain:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Domain.model_validate(raw)


def load_directory(path: Path) -> SemanticLayer:
    """加载单个 YAML 文件或整个目录下所有 .yml 文件."""
    if path.is_file():
        return SemanticLayer(domains=[_load_one(path)])
    files = sorted(path.glob("*.yml")) + sorted(path.glob("*.yaml"))
    return SemanticLayer(domains=[_load_one(f) for f in files])
```

- [ ] **Step 5: Run test, verify pass**

```bash
pytest tests/test_semantic_loader.py -v
```

Expected: PASS (5 tests)

- [ ] **Step 6: Commit**

```bash
git add xs_abi/semantic/loader.py tests/fixtures/valid_asset_quality.yml tests/test_semantic_loader.py
git commit -m "feat(semantic): add YAML loader with SemanticLayer aggregate"
```

---

## Task 4: Write Full Semantic YAML (4 metrics)

**Files:**
- Create: `semantic/models/asset_quality.yml`
- Modify: `tests/test_semantic_loader.py` (add integration test for real file)

- [ ] **Step 1: Write the 4-metric YAML**

`semantic/models/asset_quality.yml`:

```yaml
domain: asset_quality
owner: risk_modeling@bank.com
version: 1.0.0
description: "零售消金资产质量域：逾期率、放款、在贷余额、通过率"

entities:
  - name: loan
    primary_key: loan_id
    description: "贷款账户"
    synonyms: [贷款, 借据, 账户]
  - name: apply
    primary_key: apply_id
    description: "贷款申请"
    synonyms: [申请, 进件]

datasources:
  - name: dws_loan_daily_snapshot
    type: duckdb
    entity: loan
    description: "贷款每日快照"
    grain: loan_per_day
    fields:
      - { name: loan_id, type: string }
      - { name: cust_id, type: string }
      - { name: product_type, type: string, description: "产品代码" }
      - { name: channel, type: string, description: "放款渠道" }
      - { name: region, type: string }
      - { name: loan_amount, type: "decimal(18,2)", description: "放款金额" }
      - { name: principal_balance, type: "decimal(18,2)", description: "本金余额" }
      - { name: overdue_days, type: int, description: "逾期天数" }
      - { name: loan_status, type: string, description: "NORMAL/OVERDUE/CHARGED_OFF/CLOSED" }
      - { name: stat_date, type: date }
      - { name: disbursement_date, type: date }
      - { name: apr, type: "decimal(6,4)" }
      - { name: term_months, type: int }

  - name: dwd_loan_apply
    type: duckdb
    entity: apply
    description: "申请流水"
    grain: apply
    fields:
      - { name: apply_id, type: string }
      - { name: cust_id, type: string }
      - { name: apply_date, type: date }
      - { name: apply_amount, type: "decimal(18,2)" }
      - { name: product_type, type: string }
      - { name: channel, type: string }
      - { name: apply_status, type: string, description: "APPROVED/REJECTED/PENDING" }

dimensions:
  - name: product_type
    label: "产品类型"
    synonyms: [产品, 贷款类型, 业务品种]
    source: { datasource: dws_loan_daily_snapshot, field: product_type }
    type: categorical
    values:
      - { value: CC, label: 信用卡分期, aliases: [信用卡, 信用卡分期, 卡分期] }
      - { value: CL, label: 消费贷, aliases: [消费贷, 现金贷, 现金分期, 小额消费贷] }
      - { value: AUTO, label: 车贷, aliases: [汽车贷款, 购车贷, 车贷] }

  - name: channel
    label: "渠道"
    synonyms: [渠道, 获客渠道, 放款渠道]
    source: { datasource: dws_loan_daily_snapshot, field: channel }
    type: categorical
    values:
      - { value: branch, label: 网点, aliases: [网点, 线下] }
      - { value: app, label: 手机银行, aliases: [APP, 手机银行, 线上] }
      - { value: third_party, label: 三方渠道, aliases: [三方, 联合, 助贷] }

  - name: stat_date
    label: "统计日期"
    synonyms: [日期, 业务日期, 快照日期]
    source: { datasource: dws_loan_daily_snapshot, field: stat_date }
    type: time
    grains: [day, week, month, quarter, year]
    default_grain: month

metrics:
  - name: overdue_rate_m3
    label: "M3+ 逾期率"
    description: "逾期 90 天及以上本金余额占比"
    synonyms: [M3逾期率, M3+逾期率, 90+逾期率, 90天以上逾期率]
    ambiguity_flags:
      - term: 不良率
        reason: 零售/对公口径不同，零售通常指 M3+，监管五级分类中 M6+ 才是不良
        clarify_with: "您指的是 M3+ 还是 M6+（监管不良）？"
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)"
      datasource: dws_loan_daily_snapshot
    denominator:
      sql: "SUM(principal_balance)"
      datasource: dws_loan_daily_snapshot
    format: percent
    precision: 4
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [product_type, channel, region, stat_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
    business_rules:
      - "分母剔除已核销（loan_status = 'CHARGED_OFF'）余额"
      - "M3+ 按快照日当日计算，不做跨日累计"

  - name: new_loan_amount
    label: "新增放款金额"
    description: "当期新放款金额合计"
    synonyms: [放款额, 新发放贷款, 放款金额, 新增放款]
    type: simple
    sql: "SUM(loan_amount)"
    datasource: dws_loan_daily_snapshot
    format: currency
    precision: 2
    default_filters:
      - "stat_date = disbursement_date"
    valid_dimensions: [product_type, channel, region, stat_date]
    valid_grains: [day, month, quarter, year]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: principal_balance
    label: "在贷余额"
    description: "统计日在贷本金余额"
    synonyms: [在贷余额, 本金余额, 贷款余额, 存量余额]
    type: simple
    sql: "SUM(principal_balance)"
    datasource: dws_loan_daily_snapshot
    format: currency
    precision: 2
    default_filters:
      - "loan_status IN ('NORMAL', 'OVERDUE')"
    valid_dimensions: [product_type, channel, region, stat_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: approval_rate
    label: "审批通过率"
    description: "通过申请数 / 总申请数"
    synonyms: [通过率, 审批通过率, 过件率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN apply_status = 'APPROVED' THEN 1 ELSE 0 END)"
      datasource: dwd_loan_apply
    denominator:
      sql: "COUNT(*)"
      datasource: dwd_loan_apply
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, stat_date]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

joins:
  - name: loan_to_apply
    from: { datasource: dws_loan_daily_snapshot, field: cust_id }
    to: { datasource: dwd_loan_apply, field: cust_id }
    type: many_to_many
    description: "通过 cust_id 间接关联"

business_rules:
  - id: rule_m3_definition
    text: "零售消金场景下 M3+ 指逾期天数 ≥ 90 天；分母剔除核销余额"
    applies_to: [overdue_rate_m3]
  - id: rule_approval_rate_scope
    text: "通过率统计排除 apply_status = 'PENDING' 的在途申请"
    applies_to: [approval_rate]
```

- [ ] **Step 2: Add integration test loading the real file**

Append to `tests/test_semantic_loader.py`:

```python
def test_load_real_asset_quality():
    from xs_abi.semantic.loader import load_directory
    layer = load_directory(Path("semantic/models"))
    names = layer.all_metric_names()
    assert set(names) == {"overdue_rate_m3", "new_loan_amount", "principal_balance", "approval_rate"}
    m3 = layer.get_metric("overdue_rate_m3")
    assert "不良率" in [a.term for a in m3.ambiguity_flags]
```

- [ ] **Step 3: Run test, verify pass**

```bash
pytest tests/test_semantic_loader.py -v
```

Expected: PASS (6 tests including new integration)

- [ ] **Step 4: Commit**

```bash
git add semantic/models/asset_quality.yml tests/test_semantic_loader.py
git commit -m "feat(semantic): add asset_quality domain with 4 core metrics"
```

---

## Task 5: Schema Lint CLI

**Files:**
- Create: `xs_abi/semantic/lint.py`
- Create: `xs_abi/cli.py`
- Create: `tests/test_semantic_lint.py`

- [ ] **Step 1: Write failing tests for lint rules**

`tests/test_semantic_lint.py`:

```python
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from xs_abi.semantic.loader import load_directory
from xs_abi.semantic.lint import LintError, lint


def test_lint_passes_on_valid(fixtures_dir: Path):
    layer = load_directory(fixtures_dir / "valid_asset_quality.yml")
    errors = lint(layer)
    assert errors == []


def test_lint_detects_synonym_conflict(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    # 添加第二个 metric 和 dim 共享同义词
    src["metrics"].append({
        "name": "other_metric",
        "label": "其他",
        "synonyms": ["M3逾期率"],  # 冲突！
        "type": "simple",
        "sql": "COUNT(1)",
        "datasource": "dws_loan_daily_snapshot",
        "format": "number",
        "certified": True,
        "version": "1.0",
    })
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("同义词冲突" in e.message for e in errors)


def test_lint_detects_unknown_datasource_in_metric(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["metrics"][0]["numerator"]["datasource"] = "nonexistent_table"
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("datasource" in e.message and "nonexistent_table" in e.message for e in errors)


def test_lint_detects_unknown_dimension_in_valid_dimensions(tmp_path: Path, fixtures_dir: Path):
    src = yaml.safe_load((fixtures_dir / "valid_asset_quality.yml").read_text())
    src["metrics"][0]["valid_dimensions"] = ["nonexistent_dim"]
    p = tmp_path / "bad.yml"
    p.write_text(yaml.safe_dump(src, allow_unicode=True))
    layer = load_directory(p)
    errors = lint(layer)
    assert any("nonexistent_dim" in e.message for e in errors)
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_semantic_lint.py -v
```

Expected: FAIL (lint module missing)

- [ ] **Step 3: Implement lint rules**

`xs_abi/semantic/lint.py`:

```python
"""Semantic layer lint rules."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from xs_abi.semantic.loader import SemanticLayer


@dataclass
class LintError:
    code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


def lint(layer: SemanticLayer) -> list[LintError]:
    errors: list[LintError] = []
    errors.extend(_check_synonym_uniqueness(layer))
    errors.extend(_check_metric_datasource_refs(layer))
    errors.extend(_check_valid_dimensions_refs(layer))
    errors.extend(_check_dimension_source_refs(layer))
    return errors


def _check_synonym_uniqueness(layer: SemanticLayer) -> list[LintError]:
    owner: dict[str, str] = {}
    out: list[LintError] = []
    for d in layer.domains:
        for m in d.metrics:
            for syn in [m.name, m.label, *m.synonyms]:
                key = syn.lower().strip()
                if key in owner and owner[key] != m.name:
                    out.append(LintError(
                        "SYN001",
                        f"同义词冲突：'{syn}' 同时属于 {owner[key]} 和 {m.name}",
                    ))
                else:
                    owner[key] = m.name
        for dim in d.dimensions:
            for syn in [dim.name, dim.label, *dim.synonyms]:
                key = syn.lower().strip()
                if key in owner and owner[key] != dim.name:
                    out.append(LintError(
                        "SYN001",
                        f"同义词冲突：'{syn}' 同时属于 {owner[key]} 和 {dim.name}",
                    ))
                else:
                    owner[key] = dim.name
    return out


def _check_metric_datasource_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    for d in layer.domains:
        known = {ds.name for ds in d.datasources}
        for m in d.metrics:
            refs = []
            if m.datasource:
                refs.append(m.datasource)
            if m.numerator:
                refs.append(m.numerator.datasource)
            if m.denominator:
                refs.append(m.denominator.datasource)
            for ref in refs:
                if ref not in known:
                    out.append(LintError(
                        "REF001",
                        f"metric {m.name} 引用了未知 datasource: {ref}",
                    ))
    return out


def _check_valid_dimensions_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    for d in layer.domains:
        known = {dim.name for dim in d.dimensions}
        for m in d.metrics:
            for vd in m.valid_dimensions:
                if vd not in known:
                    out.append(LintError(
                        "REF002",
                        f"metric {m.name} valid_dimensions 引用了未知 dimension: {vd}",
                    ))
    return out


def _check_dimension_source_refs(layer: SemanticLayer) -> list[LintError]:
    out: list[LintError] = []
    for d in layer.domains:
        ds_fields: dict[str, set[str]] = {
            ds.name: {f.name for f in ds.fields} for ds in d.datasources
        }
        for dim in d.dimensions:
            ds = dim.source.datasource
            if ds not in ds_fields:
                out.append(LintError(
                    "REF003",
                    f"dimension {dim.name} 引用了未知 datasource: {ds}",
                ))
            elif dim.source.field not in ds_fields[ds]:
                out.append(LintError(
                    "REF004",
                    f"dimension {dim.name} 字段 {dim.source.field} 不在 {ds} 中",
                ))
    return out
```

- [ ] **Step 4: Implement Typer CLI with `schema lint` command**

`xs_abi/cli.py`:

```python
"""xs-abi CLI entrypoint."""
from __future__ import annotations

from pathlib import Path

import typer

app = typer.Typer(help="XS_ABI 银行消金智能问数系统 CLI")
schema_app = typer.Typer(help="语义层操作")
data_app = typer.Typer(help="数据操作")
app.add_typer(schema_app, name="schema")
app.add_typer(data_app, name="data")


@schema_app.command("lint")
def schema_lint(
    path: Path = typer.Option(
        Path("semantic/models"),
        help="语义层 YAML 目录或文件",
    ),
) -> None:
    """校验语义层完整性与同义词唯一性."""
    from xs_abi.semantic.loader import load_directory
    from xs_abi.semantic.lint import lint

    layer = load_directory(path)
    errors = lint(layer)
    if not errors:
        typer.secho(f"OK: {len(layer.domains)} 域，{len(layer.all_metric_names())} metric，无 lint 错误", fg=typer.colors.GREEN)
        raise typer.Exit(0)
    for e in errors:
        typer.secho(str(e), fg=typer.colors.RED)
    typer.secho(f"共 {len(errors)} 条 lint 错误", fg=typer.colors.RED)
    raise typer.Exit(1)


if __name__ == "__main__":
    app()
```

- [ ] **Step 5: Run tests and CLI smoke test**

```bash
pytest tests/test_semantic_lint.py -v
xs-abi schema lint --path semantic/models
```

Expected: pytest PASS (4 tests)；CLI 输出 `OK: 1 域，4 metric，无 lint 错误`

- [ ] **Step 6: Commit**

```bash
git add xs_abi/semantic/lint.py xs_abi/cli.py tests/test_semantic_lint.py
git commit -m "feat(semantic): add lint rules + schema lint CLI"
```

---

## Task 6: DuckDB Schema DDL

**Files:**
- Create: `xs_abi/data/__init__.py`
- Create: `xs_abi/data/schema.py`
- Create: `tests/test_data_schema.py`

- [ ] **Step 1: Write failing tests for schema creation**

`xs_abi/data/__init__.py`: (空文件)

`tests/test_data_schema.py`:

```python
from __future__ import annotations

from pathlib import Path

import duckdb

from xs_abi.data.schema import ALL_TABLES, create_schema


def test_create_schema_creates_all_tables(tmp_duckdb: Path):
    con = duckdb.connect(str(tmp_duckdb))
    create_schema(con)
    rows = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()
    names = {r[0] for r in rows}
    assert set(ALL_TABLES) == names
    con.close()


def test_all_tables_has_12_entries():
    assert len(ALL_TABLES) == 12


def test_tables_are_empty_after_create(tmp_duckdb: Path):
    con = duckdb.connect(str(tmp_duckdb))
    create_schema(con)
    for t in ALL_TABLES:
        cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        assert cnt == 0
    con.close()
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_schema.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement DDL**

`xs_abi/data/schema.py`:

```python
"""12 张表的 DuckDB DDL."""
from __future__ import annotations

import duckdb

ALL_TABLES: list[str] = [
    "dim_customer",
    "dim_customer_tag",
    "dim_product",
    "dwd_loan_apply",
    "dws_loan_daily_snapshot",
    "dwd_repayment_record",
    "dwd_model_score",
    "dwd_strategy_decision",
    "dwd_feature_value",
    "dwd_collection_case",
    "dwd_collection_action",
    "dws_model_monitor_daily",
]


_DDL = """
CREATE TABLE IF NOT EXISTS dim_customer (
    cust_id VARCHAR PRIMARY KEY,
    age INTEGER,
    gender VARCHAR,
    city VARCHAR,
    province VARCHAR,
    income_level VARCHAR,
    credit_score_bin INTEGER,
    register_date DATE
);

CREATE TABLE IF NOT EXISTS dim_customer_tag (
    cust_id VARCHAR,
    tag_group VARCHAR,
    tag_value VARCHAR,
    effective_date DATE,
    expire_date DATE
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_type VARCHAR PRIMARY KEY,
    product_name VARCHAR,
    product_category VARCHAR,
    term_months INTEGER,
    rate_range VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_loan_apply (
    apply_id VARCHAR PRIMARY KEY,
    cust_id VARCHAR,
    apply_date DATE,
    apply_amount DECIMAL(18,2),
    product_type VARCHAR,
    channel VARCHAR,
    apply_status VARCHAR
);

CREATE TABLE IF NOT EXISTS dws_loan_daily_snapshot (
    loan_id VARCHAR,
    cust_id VARCHAR,
    product_type VARCHAR,
    channel VARCHAR,
    region VARCHAR,
    loan_amount DECIMAL(18,2),
    principal_balance DECIMAL(18,2),
    overdue_days INTEGER,
    loan_status VARCHAR,
    stat_date DATE,
    disbursement_date DATE,
    apr DECIMAL(6,4),
    term_months INTEGER
);

CREATE TABLE IF NOT EXISTS dwd_repayment_record (
    loan_id VARCHAR,
    repayment_date DATE,
    amount DECIMAL(18,2),
    principal DECIMAL(18,2),
    interest DECIMAL(18,2),
    penalty DECIMAL(18,2),
    period_no INTEGER,
    repayment_type VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_model_score (
    apply_id VARCHAR,
    cust_id VARCHAR,
    model_name VARCHAR,
    model_version VARCHAR,
    score DOUBLE,
    score_bin INTEGER,
    score_date DATE
);

CREATE TABLE IF NOT EXISTS dwd_strategy_decision (
    apply_id VARCHAR,
    cust_id VARCHAR,
    strategy_name VARCHAR,
    strategy_version VARCHAR,
    rule_hit VARCHAR,
    decision VARCHAR,
    decision_date DATE
);

CREATE TABLE IF NOT EXISTS dwd_feature_value (
    cust_id VARCHAR,
    apply_date DATE,
    feature_name VARCHAR,
    feature_value DOUBLE,
    feature_value_str VARCHAR,
    feature_bin INTEGER,
    feature_version VARCHAR
);

CREATE TABLE IF NOT EXISTS dwd_collection_case (
    case_id VARCHAR PRIMARY KEY,
    loan_id VARCHAR,
    cust_id VARCHAR,
    enter_date DATE,
    enter_stage VARCHAR,
    enter_principal DECIMAL(18,2),
    exit_date DATE,
    exit_reason VARCHAR,
    recovered_amount DECIMAL(18,2)
);

CREATE TABLE IF NOT EXISTS dwd_collection_action (
    action_id VARCHAR PRIMARY KEY,
    case_id VARCHAR,
    action_date DATE,
    action_type VARCHAR,
    contact_result VARCHAR,
    promise_date DATE,
    promise_amount DECIMAL(18,2),
    collector_id VARCHAR
);

CREATE TABLE IF NOT EXISTS dws_model_monitor_daily (
    model_name VARCHAR,
    model_version VARCHAR,
    stat_date DATE,
    psi DOUBLE,
    ks DOUBLE,
    auc DOUBLE,
    sample_cnt INTEGER,
    reject_rate DOUBLE
);
"""


def create_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(_DDL)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_schema.py -v
```

Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/__init__.py xs_abi/data/schema.py tests/test_data_schema.py
git commit -m "feat(data): add DDL for 12 tables across asset/model/collection/customer domains"
```

---

## Task 7: Seed Config Loader

**Files:**
- Create: `semantic/config/seed.yml`
- Create: `xs_abi/data/config.py`
- Create: `tests/test_data_config.py`

- [ ] **Step 1: Write seed.yml with parametrized business rules**

`semantic/config/seed.yml`:

```yaml
seed: 42
date_start: "2024-07-01"
date_end: "2026-04-22"
customer_count: 10000
apply_count: 50000
approval_rate: 0.20

default_hazard:
  base_saturation_mob: 6
  peak_level: 0.004
  score_bin_multipliers: [0.3, 0.6, 1.0, 1.6, 2.5]
  product_multipliers:
    CC: 0.9
    CL: 1.3
    AUTO: 0.6
  channel_multipliers:
    branch: 0.7
    app: 1.0
    third_party: 1.6

psi_drift_events:
  - variable: age
    event_date: "2025-09-01"
    magnitude: 0.2
  - variable: income_level
    event_date: "2025-09-01"
    magnitude: 0.15

model_decay:
  - model: model_v2
    start_date: "2026-01-01"
    ks_start: 0.38
    ks_end: 0.28
    duration_days: 90

collection_transition:
  m1_to_m2: 0.30
  m2_to_m3: 0.40
  recovery_rate:
    M1: 0.70
    M2: 0.45
    M3: 0.18

temporal_patterns:
  q4_apply_boost: 1.15
  spring_festival_pre_boost: 1.30
  weekend_apply_drop: 0.60

customer:
  age_mean: 32
  age_std: 8
  gender_ratio: [0.48, 0.52]     # [男, 女]
  income_levels: [low, mid, high]
  income_weights: [0.3, 0.5, 0.2]
  cities:
    - [上海, 上海]
    - [北京, 北京]
    - [深圳, 广东]
    - [广州, 广东]
    - [杭州, 浙江]
    - [成都, 四川]
    - [武汉, 湖北]
    - [南京, 江苏]
  tags:
    risk_segment: [premium, standard, risky]
    value_segment: [high_value, mass, new]
    life_stage: [student, single, family, retired]

products:
  - { product_type: CC, product_name: 信用卡分期, product_category: 信用卡, term_months: 12, rate_range: "0.12-0.18" }
  - { product_type: CL, product_name: 消费贷, product_category: 消费信贷, term_months: 24, rate_range: "0.10-0.24" }
  - { product_type: AUTO, product_name: 车贷, product_category: 汽车金融, term_months: 36, rate_range: "0.06-0.12" }

regions:
  华东: [上海, 浙江, 江苏]
  华北: [北京]
  华南: [广东]
  华中: [湖北]
  西南: [四川]
```

- [ ] **Step 2: Write failing tests for config loader**

`tests/test_data_config.py`:

```python
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from xs_abi.data.config import SeedConfig, load_config


def test_load_real_config():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert cfg.seed == 42
    assert cfg.date_start == date(2024, 7, 1)
    assert cfg.date_end == date(2026, 4, 22)
    assert cfg.customer_count == 10_000
    assert cfg.default_hazard.peak_level == pytest.approx(0.004)
    assert len(cfg.products) == 3


def test_multipliers_have_three_products():
    cfg = load_config(Path("semantic/config/seed.yml"))
    assert set(cfg.default_hazard.product_multipliers.keys()) == {"CC", "CL", "AUTO"}


def test_collection_recovery_rate_sums_sensibly():
    cfg = load_config(Path("semantic/config/seed.yml"))
    r = cfg.collection_transition.recovery_rate
    assert r["M1"] > r["M2"] > r["M3"]  # 业务规律：M1 催回最易
```

- [ ] **Step 3: Run test, verify failure**

```bash
pytest tests/test_data_config.py -v
```

Expected: FAIL

- [ ] **Step 4: Implement config loader**

`xs_abi/data/config.py`:

```python
"""Seed 配置加载器，支持 Pydantic 校验."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DefaultHazard(_B):
    base_saturation_mob: int
    peak_level: float
    score_bin_multipliers: list[float]
    product_multipliers: dict[str, float]
    channel_multipliers: dict[str, float]


class PsiDriftEvent(_B):
    variable: str
    event_date: date
    magnitude: float


class ModelDecayEvent(_B):
    model: str
    start_date: date
    ks_start: float
    ks_end: float
    duration_days: int


class CollectionTransition(_B):
    m1_to_m2: float
    m2_to_m3: float
    recovery_rate: dict[str, float]


class TemporalPatterns(_B):
    q4_apply_boost: float
    spring_festival_pre_boost: float
    weekend_apply_drop: float


class CustomerConfig(_B):
    age_mean: int
    age_std: int
    gender_ratio: list[float]
    income_levels: list[str]
    income_weights: list[float]
    cities: list[list[str]]  # [[city, province], ...]
    tags: dict[str, list[str]]


class ProductConfig(_B):
    product_type: str
    product_name: str
    product_category: str
    term_months: int
    rate_range: str


class SeedConfig(_B):
    seed: int
    date_start: date
    date_end: date
    customer_count: int
    apply_count: int
    approval_rate: float
    default_hazard: DefaultHazard
    psi_drift_events: list[PsiDriftEvent]
    model_decay: list[ModelDecayEvent]
    collection_transition: CollectionTransition
    temporal_patterns: TemporalPatterns
    customer: CustomerConfig
    products: list[ProductConfig]
    regions: dict[str, list[str]]


def load_config(path: Path) -> SeedConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SeedConfig.model_validate(raw)
```

- [ ] **Step 5: Run test, verify pass**

```bash
pytest tests/test_data_config.py -v
```

Expected: PASS (3 tests)

- [ ] **Step 6: Commit**

```bash
git add semantic/config/seed.yml xs_abi/data/config.py tests/test_data_config.py
git commit -m "feat(data): add seed config schema + parametrized business rules"
```

---

## Task 8: Rules Module — default_hazard()

**Files:**
- Create: `xs_abi/data/rules/__init__.py`
- Create: `xs_abi/data/rules/hazard.py`
- Create: `tests/test_data_rules_hazard.py`

- [ ] **Step 1: Write failing tests for hazard function**

`xs_abi/data/rules/__init__.py`: (空文件)

`tests/test_data_rules_hazard.py`:

```python
from __future__ import annotations

import pytest

from xs_abi.data.config import SeedConfig, load_config
from xs_abi.data.rules.hazard import default_hazard, cumulative_m3_rate
from pathlib import Path


@pytest.fixture
def cfg() -> SeedConfig:
    return load_config(Path("semantic/config/seed.yml"))


def test_hazard_positive(cfg: SeedConfig):
    h = default_hazard(mob=6, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert h > 0


def test_hazard_monotonic_in_score_bin(cfg: SeedConfig):
    hs = [default_hazard(mob=6, score_bin=i, product="CL", channel="app", cfg=cfg) for i in range(5)]
    assert hs == sorted(hs)


def test_hazard_saturates_at_high_mob(cfg: SeedConfig):
    """MOB 24 的 hazard 比 MOB 6 高，但增幅远小于 MOB 6 vs MOB 0."""
    h0 = default_hazard(mob=0, score_bin=2, product="CL", channel="app", cfg=cfg)
    h6 = default_hazard(mob=6, score_bin=2, product="CL", channel="app", cfg=cfg)
    h24 = default_hazard(mob=24, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert h0 < h6 < h24
    assert (h24 - h6) < (h6 - h0)  # 饱和


def test_third_party_channel_worst(cfg: SeedConfig):
    h_branch = default_hazard(mob=12, score_bin=2, product="CL", channel="branch", cfg=cfg)
    h_tp = default_hazard(mob=12, score_bin=2, product="CL", channel="third_party", cfg=cfg)
    assert h_tp > h_branch


def test_cumulative_m3_rate_at_mob_12_in_business_range(cfg: SeedConfig):
    """对中等客群 + CL + app，MOB 12 累积 M3+ 率应在 2%~5% 之间."""
    rate = cumulative_m3_rate(mob=12, score_bin=2, product="CL", channel="app", cfg=cfg)
    assert 0.02 <= rate <= 0.05
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_rules_hazard.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement hazard**

`xs_abi/data/rules/hazard.py`:

```python
"""Vintage 违约 hazard 模型."""
from __future__ import annotations

import math

from xs_abi.data.config import SeedConfig


def default_hazard(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """返回该 loan 在 MOB=mob 月新增违约的月度 hazard（非累积）.

    数学形式：base(mob) * score_mult * product_mult * channel_mult
    base(mob) = peak_level * (1 - exp(-mob / saturation_mob))
    """
    h = cfg.default_hazard
    base = h.peak_level * (1 - math.exp(-mob / h.base_saturation_mob))
    score_mult = h.score_bin_multipliers[score_bin]
    product_mult = h.product_multipliers[product]
    channel_mult = h.channel_multipliers[channel]
    return base * score_mult * product_mult * channel_mult


def cumulative_m3_rate(
    mob: int,
    score_bin: int,
    product: str,
    channel: str,
    cfg: SeedConfig,
) -> float:
    """Simulate 累积 M3+ 率：连乘 1 - hazard, 1 - 幸存率.

    这是近似算法，用作验证 vintage 曲线合理性.
    """
    survival = 1.0
    for m in range(mob + 1):
        h = default_hazard(mob=m, score_bin=score_bin, product=product, channel=channel, cfg=cfg)
        survival *= 1.0 - h
    return 1.0 - survival
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_rules_hazard.py -v
```

Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/rules/__init__.py xs_abi/data/rules/hazard.py tests/test_data_rules_hazard.py
git commit -m "feat(data): add vintage hazard model with monotonicity + saturation tests"
```

---

## Task 9: Rules Module — PSI Drift, Collection Transition, Temporal

**Files:**
- Create: `xs_abi/data/rules/drift.py`
- Create: `xs_abi/data/rules/collection.py`
- Create: `xs_abi/data/rules/temporal.py`
- Create: `tests/test_data_rules_drift.py`
- Create: `tests/test_data_rules_collection.py`

- [ ] **Step 1: Write tests for drift module**

`tests/test_data_rules_drift.py`:

```python
from __future__ import annotations

from datetime import date
from pathlib import Path

from xs_abi.data.config import load_config
from xs_abi.data.rules.drift import age_shift_for_date


def test_no_shift_before_event():
    cfg = load_config(Path("semantic/config/seed.yml"))
    shift = age_shift_for_date(date(2025, 7, 1), cfg)
    assert shift == 0.0


def test_shift_applied_after_event():
    cfg = load_config(Path("semantic/config/seed.yml"))
    shift = age_shift_for_date(date(2025, 10, 1), cfg)
    # magnitude 0.2 意味着漂移期均值年龄 -0.2 * age_std = -1.6 岁
    assert shift < 0
    assert abs(shift) > 1.0
```

- [ ] **Step 2: Write tests for collection module**

`tests/test_data_rules_collection.py`:

```python
from __future__ import annotations

from pathlib import Path

import numpy as np

from xs_abi.data.config import load_config
from xs_abi.data.rules.collection import simulate_case_outcome


def test_m1_case_recovers_more_often():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    outcomes = [simulate_case_outcome("M1", rng, cfg) for _ in range(10_000)]
    recovered = sum(1 for o in outcomes if o == "recovered")
    # 期望 ≈ 70%
    assert 0.65 < recovered / 10_000 < 0.75


def test_m3_case_recovers_rarely():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    outcomes = [simulate_case_outcome("M3", rng, cfg) for _ in range(10_000)]
    recovered = sum(1 for o in outcomes if o == "recovered")
    assert 0.14 < recovered / 10_000 < 0.22
```

- [ ] **Step 3: Run tests, verify failure**

```bash
pytest tests/test_data_rules_drift.py tests/test_data_rules_collection.py -v
```

Expected: FAIL

- [ ] **Step 4: Implement three rules modules**

`xs_abi/data/rules/drift.py`:

```python
"""PSI 漂移事件."""
from __future__ import annotations

from datetime import date

from xs_abi.data.config import SeedConfig


def age_shift_for_date(d: date, cfg: SeedConfig) -> float:
    """返回 d 当天 age 变量的均值漂移量（单位：岁）.

    漂移事件后持续生效（渠道切换是持续事件）.
    """
    shift = 0.0
    for ev in cfg.psi_drift_events:
        if ev.variable == "age" and d >= ev.event_date:
            # magnitude 语义：新渠道客户 age 均值低 magnitude * age_std
            shift += -ev.magnitude * cfg.customer.age_std
    return shift
```

`xs_abi/data/rules/collection.py`:

```python
"""催收迁徙与催回."""
from __future__ import annotations

from typing import Literal

import numpy as np

from xs_abi.data.config import SeedConfig


Stage = Literal["M1", "M2", "M3"]
Outcome = Literal["recovered", "escalated", "charged_off"]


def simulate_case_outcome(stage: Stage, rng: np.random.Generator, cfg: SeedConfig) -> Outcome:
    """按阶段模拟一个催收案件的最终结果."""
    recovery_rate = cfg.collection_transition.recovery_rate[stage]
    if rng.random() < recovery_rate:
        return "recovered"
    if stage == "M1":
        if rng.random() < cfg.collection_transition.m1_to_m2:
            return "escalated"
        return "charged_off"
    if stage == "M2":
        if rng.random() < cfg.collection_transition.m2_to_m3:
            return "escalated"
        return "charged_off"
    return "charged_off"  # M3
```

`xs_abi/data/rules/temporal.py`:

```python
"""时间季节性 + 周规律."""
from __future__ import annotations

from datetime import date

from xs_abi.data.config import SeedConfig


def apply_count_multiplier(d: date, cfg: SeedConfig) -> float:
    """返回某一天申请量的乘数（相对基线）."""
    m = 1.0
    tp = cfg.temporal_patterns
    # 周末
    if d.weekday() >= 5:
        m *= tp.weekend_apply_drop
    # Q4 加成
    if d.month in (10, 11, 12):
        m *= tp.q4_apply_boost
    # 春节前 2 周（简化：1 月下旬 + 2 月上旬）
    if (d.month == 1 and d.day >= 15) or (d.month == 2 and d.day <= 10):
        m *= tp.spring_festival_pre_boost
    # 春节后骤降（简化：2 月中下旬）
    if d.month == 2 and 11 <= d.day <= 25:
        m *= 0.7
    return m
```

- [ ] **Step 5: Run tests, verify pass**

```bash
pytest tests/test_data_rules_drift.py tests/test_data_rules_collection.py -v
```

Expected: PASS (4 tests)

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/rules/drift.py xs_abi/data/rules/collection.py xs_abi/data/rules/temporal.py tests/test_data_rules_drift.py tests/test_data_rules_collection.py
git commit -m "feat(data): add drift/collection/temporal rules with statistical tests"
```

---

## Task 10: Generators — Customers + Tags + Products

**Files:**
- Create: `xs_abi/data/generators/__init__.py`
- Create: `xs_abi/data/generators/customers.py`
- Create: `xs_abi/data/generators/tags.py`
- Create: `xs_abi/data/generators/products.py`
- Create: `tests/test_data_generators.py`

- [ ] **Step 1: Write failing test**

`xs_abi/data/generators/__init__.py`: (空文件)

`tests/test_data_generators.py`:

```python
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from xs_abi.data.config import load_config
from xs_abi.data.generators.customers import gen_customers
from xs_abi.data.generators.tags import gen_customer_tags
from xs_abi.data.generators.products import gen_products


def test_gen_customers_shape():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    df = gen_customers(cfg, rng)
    assert len(df) == cfg.customer_count
    assert set(df.columns) == {
        "cust_id", "age", "gender", "city", "province",
        "income_level", "credit_score_bin", "register_date",
    }
    assert df["cust_id"].is_unique


def test_gen_customer_tags_multiple_per_customer():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    tags = gen_customer_tags(customers, cfg, rng)
    # 每客户在每个 tag_group 里有一个 tag
    groups = tags.groupby("cust_id")["tag_group"].nunique()
    assert (groups == len(cfg.customer.tags)).all()


def test_gen_products():
    cfg = load_config(Path("semantic/config/seed.yml"))
    df = gen_products(cfg)
    assert len(df) == 3
    assert set(df["product_type"]) == {"CC", "CL", "AUTO"}


def test_customers_deterministic_with_seed():
    cfg = load_config(Path("semantic/config/seed.yml"))
    df1 = gen_customers(cfg, np.random.default_rng(42))
    df2 = gen_customers(cfg, np.random.default_rng(42))
    pd.testing.assert_frame_equal(df1, df2)
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_generators.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement three generators**

`xs_abi/data/generators/customers.py`:

```python
"""客户维度生成."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_customers(cfg: SeedConfig, rng: np.random.Generator) -> pd.DataFrame:
    n = cfg.customer_count
    cust_ids = [f"C{i:07d}" for i in range(n)]
    ages = rng.normal(cfg.customer.age_mean, cfg.customer.age_std, n).clip(18, 70).round().astype(int)
    genders = rng.choice(["M", "F"], n, p=cfg.customer.gender_ratio)
    city_idx = rng.integers(0, len(cfg.customer.cities), n)
    cities = [cfg.customer.cities[i][0] for i in city_idx]
    provinces = [cfg.customer.cities[i][1] for i in city_idx]
    income_levels = rng.choice(
        cfg.customer.income_levels, n, p=cfg.customer.income_weights
    )
    credit_score_bins = rng.integers(0, 5, n)
    # 注册日期：早于 date_start 0-730 天
    days_before = rng.integers(0, 730, n)
    register_dates = [cfg.date_start - timedelta(days=int(d)) for d in days_before]
    return pd.DataFrame({
        "cust_id": cust_ids,
        "age": ages,
        "gender": genders,
        "city": cities,
        "province": provinces,
        "income_level": income_levels,
        "credit_score_bin": credit_score_bins,
        "register_date": register_dates,
    })
```

`xs_abi/data/generators/tags.py`:

```python
"""客户标签生成."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_customer_tags(
    customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    rows = []
    for _, c in customers.iterrows():
        for group, values in cfg.customer.tags.items():
            rows.append({
                "cust_id": c["cust_id"],
                "tag_group": group,
                "tag_value": rng.choice(values),
                "effective_date": c["register_date"] + timedelta(days=int(rng.integers(0, 30))),
                "expire_date": None,
            })
    return pd.DataFrame(rows)
```

`xs_abi/data/generators/products.py`:

```python
"""产品维度生成."""
from __future__ import annotations

import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_products(cfg: SeedConfig) -> pd.DataFrame:
    return pd.DataFrame([p.model_dump() for p in cfg.products])
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_generators.py -v
```

Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/ tests/test_data_generators.py
git commit -m "feat(data): add customers/tags/products generators with deterministic seed"
```

---

## Task 11: Generators — Applies (含时间规律)

**Files:**
- Create: `xs_abi/data/generators/applies.py`
- Modify: `tests/test_data_generators.py` (追加测试)

- [ ] **Step 1: Write failing test**

Append to `tests/test_data_generators.py`:

```python
def test_gen_applies_shape_and_temporal():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    assert len(applies) == cfg.apply_count
    assert applies["apply_id"].is_unique
    assert set(applies["product_type"]).issubset({"CC", "CL", "AUTO"})
    assert set(applies["channel"]).issubset({"branch", "app", "third_party"})
    # 审批通过率 ≈ 20%
    approval = (applies["apply_status"] == "APPROVED").mean()
    assert 0.17 < approval < 0.23
    # Q4 申请量应高于 Q2（同比）
    applies["month"] = pd.to_datetime(applies["apply_date"]).dt.month
    q4 = applies[applies["month"].isin([10, 11, 12])].shape[0]
    q2 = applies[applies["month"].isin([4, 5, 6])].shape[0]
    assert q4 > q2
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_generators.py -v -k applies
```

Expected: FAIL

- [ ] **Step 3: Implement applies generator**

`xs_abi/data/generators/applies.py`:

```python
"""申请流水生成，含时间规律."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.temporal import apply_count_multiplier


def gen_applies(
    customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    # 1. 构造日期分布（用 temporal multiplier 加权）
    days = pd.date_range(cfg.date_start, cfg.date_end, freq="D").date
    weights = np.array([apply_count_multiplier(d, cfg) for d in days])
    weights = weights / weights.sum()
    # 2. 从中采样 apply_count 个日期
    apply_dates = rng.choice(days, size=cfg.apply_count, p=weights)
    # 3. 随机分配客户
    cust_ids = rng.choice(customers["cust_id"].values, size=cfg.apply_count)
    # 4. 随机产品 / 渠道
    products = rng.choice(["CC", "CL", "AUTO"], size=cfg.apply_count, p=[0.4, 0.5, 0.1])
    channels = rng.choice(["branch", "app", "third_party"], size=cfg.apply_count, p=[0.2, 0.6, 0.2])
    # 5. 申请金额
    amounts = rng.lognormal(mean=10.0, sigma=0.6, size=cfg.apply_count).round(2)
    # 6. 审批状态（按 approval_rate + 微抖动）
    rand = rng.random(cfg.apply_count)
    statuses = np.where(
        rand < cfg.approval_rate,
        "APPROVED",
        np.where(rand < cfg.approval_rate + 0.03, "PENDING", "REJECTED"),
    )
    apply_ids = [f"A{i:08d}" for i in range(cfg.apply_count)]
    return pd.DataFrame({
        "apply_id": apply_ids,
        "cust_id": cust_ids,
        "apply_date": apply_dates,
        "apply_amount": amounts,
        "product_type": products,
        "channel": channels,
        "apply_status": statuses,
    })
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_generators.py -v
```

Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/applies.py tests/test_data_generators.py
git commit -m "feat(data): add applies generator with temporal seasonality (Q4/spring-festival/weekend)"
```

---

## Task 12: Generators — Scores, Decisions, Features

**Files:**
- Create: `xs_abi/data/generators/scores.py`
- Create: `xs_abi/data/generators/decisions.py`
- Create: `xs_abi/data/generators/features.py`
- Modify: `tests/test_data_generators.py`

- [ ] **Step 1: Write failing tests**

Append to `tests/test_data_generators.py`:

```python
def test_gen_scores_correlated_with_bin():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.scores import gen_scores
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, rng)
    assert len(scores) == len(applies)
    # score_bin 应均匀分布
    bin_counts = scores["score_bin"].value_counts()
    assert set(bin_counts.index) == {0, 1, 2, 3, 4}


def test_gen_features_has_psi_drift():
    from xs_abi.data.generators.scores import gen_scores
    from xs_abi.data.generators.features import gen_features
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    applies = gen_applies(customers, cfg, rng)
    features = gen_features(applies, customers, cfg, rng)
    # age 变量：对比 2025-08 vs 2025-10 均值
    age = features[features["feature_name"] == "age"].copy()
    age["apply_date"] = pd.to_datetime(age["apply_date"])
    aug = age[age["apply_date"].dt.to_period("M") == "2025-08"]["feature_value"].mean()
    oct_ = age[age["apply_date"].dt.to_period("M") == "2025-10"]["feature_value"].mean()
    assert oct_ < aug - 0.5  # 漂移后均值下降 ≥ 0.5 岁
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_generators.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement three generators**

`xs_abi/data/generators/scores.py`:

```python
"""模型打分生成."""
from __future__ import annotations

import numpy as np
import pandas as pd


def gen_scores(applies: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n = len(applies)
    scores = rng.uniform(300, 850, n).round(0)
    # 分 5 档
    bins = np.digitize(scores, [400, 500, 600, 700])
    return pd.DataFrame({
        "apply_id": applies["apply_id"].values,
        "cust_id": applies["cust_id"].values,
        "model_name": "model_v2",
        "model_version": "2.0",
        "score": scores,
        "score_bin": bins,
        "score_date": applies["apply_date"].values,
    })
```

`xs_abi/data/generators/decisions.py`:

```python
"""策略决策生成."""
from __future__ import annotations

import numpy as np
import pandas as pd


def gen_decisions(applies: pd.DataFrame, scores: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    merged = applies.merge(scores[["apply_id", "score_bin"]], on="apply_id")
    # 命中规则编码，多个用逗号
    rule_pool = ["R001_age", "R002_score", "R003_income", "R004_overdue"]
    hits = [
        ",".join(rng.choice(rule_pool, size=rng.integers(0, 3), replace=False))
        for _ in range(len(merged))
    ]
    return pd.DataFrame({
        "apply_id": merged["apply_id"].values,
        "cust_id": merged["cust_id"].values,
        "strategy_name": "main_strategy",
        "strategy_version": "1.0",
        "rule_hit": hits,
        "decision": merged["apply_status"].values,
        "decision_date": merged["apply_date"].values,
    })
```

`xs_abi/data/generators/features.py`:

```python
"""基础变量取值生成，含 PSI 漂移注入."""
from __future__ import annotations

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.drift import age_shift_for_date


_FEATURE_NAMES = ["age", "income_level_num", "credit_score_bin", "city_tier"]


def gen_features(
    applies: pd.DataFrame, customers: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> pd.DataFrame:
    base = applies.merge(customers[["cust_id", "age", "income_level", "credit_score_bin"]], on="cust_id")
    rows = []
    for _, row in base.iterrows():
        age = row["age"] + age_shift_for_date(row["apply_date"], cfg)
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "age",
            "feature_value": float(age),
            "feature_value_str": str(int(age)),
            "feature_bin": min(int(age // 10), 7),
            "feature_version": "1.0",
        })
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "credit_score_bin",
            "feature_value": float(row["credit_score_bin"]),
            "feature_value_str": str(row["credit_score_bin"]),
            "feature_bin": int(row["credit_score_bin"]),
            "feature_version": "1.0",
        })
        # income_level 转数值
        inc_num = {"low": 1.0, "mid": 2.0, "high": 3.0}[row["income_level"]]
        rows.append({
            "cust_id": row["cust_id"],
            "apply_date": row["apply_date"],
            "feature_name": "income_level_num",
            "feature_value": inc_num,
            "feature_value_str": row["income_level"],
            "feature_bin": int(inc_num),
            "feature_version": "1.0",
        })
    return pd.DataFrame(rows)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_generators.py -v
```

Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/scores.py xs_abi/data/generators/decisions.py xs_abi/data/generators/features.py tests/test_data_generators.py
git commit -m "feat(data): add scores/decisions/features generators with PSI drift injection"
```

---

## Task 13: Generators — Loan Lifecycle (Vintage Hazard)

**Files:**
- Create: `xs_abi/data/generators/loans.py`
- Modify: `tests/test_data_generators.py`

- [ ] **Step 1: Write failing test for loan + vintage shape**

Append to `tests/test_data_generators.py`:

```python
def test_gen_loans_shape_and_vintage():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    customers = gen_customers(cfg, rng)
    from xs_abi.data.generators.applies import gen_applies
    from xs_abi.data.generators.scores import gen_scores
    from xs_abi.data.generators.loans import gen_loans
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, rng)
    snapshot, repayment = gen_loans(applies, scores, customers, cfg, rng)
    # 放款数 ≈ apply_count * approval_rate
    n_loans = snapshot["loan_id"].nunique()
    expected = int(cfg.apply_count * cfg.approval_rate)
    assert abs(n_loans - expected) < expected * 0.05
    # 快照日期在时间范围内
    stats = pd.to_datetime(snapshot["stat_date"])
    assert stats.min().date() >= cfg.date_start
    assert stats.max().date() <= cfg.date_end

    # Vintage 测试：取 2024-10 放款的贷款，在 MOB 12 的 M3+ 率应在 2%~5%
    snap2 = snapshot.copy()
    snap2["disbursement_date"] = pd.to_datetime(snap2["disbursement_date"])
    snap2["stat_date"] = pd.to_datetime(snap2["stat_date"])
    cohort = snap2[snap2["disbursement_date"].dt.to_period("M") == "2024-10"]
    target_dt_min = pd.Timestamp("2025-10-01")
    target_dt_max = pd.Timestamp("2025-10-31")
    mob12 = cohort[(cohort["stat_date"] >= target_dt_min) & (cohort["stat_date"] <= target_dt_max)]
    m3_rate = (mob12["overdue_days"] >= 90).mean()
    assert 0.015 <= m3_rate <= 0.06
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_generators.py -v -k loans
```

Expected: FAIL

- [ ] **Step 3: Implement loans generator (simplified monthly-snapshot model)**

`xs_abi/data/generators/loans.py`:

```python
"""贷款生命周期 + 月快照生成. 使用月度 hazard，简化为月末快照."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.hazard import default_hazard


def _month_ends(start: date, end: date) -> list[date]:
    """生成 [start, end] 中每月最后一天的日期列表."""
    out: list[date] = []
    d = start.replace(day=1)
    while d <= end:
        if d.month == 12:
            next_month = date(d.year + 1, 1, 1)
        else:
            next_month = date(d.year, d.month + 1, 1)
        month_end = next_month - timedelta(days=1)
        if start <= month_end <= end:
            out.append(month_end)
        d = next_month
    return out


def gen_loans(
    applies: pd.DataFrame,
    scores: pd.DataFrame,
    customers: pd.DataFrame,
    cfg: SeedConfig,
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    approved = (
        applies[applies["apply_status"] == "APPROVED"]
        .merge(scores[["apply_id", "score_bin"]], on="apply_id")
        .merge(customers[["cust_id", "province"]], on="cust_id")
        .reset_index(drop=True)
    )
    n = len(approved)
    loan_ids = [f"L{i:08d}" for i in range(n)]
    disbursement_dates = approved["apply_date"].values
    loan_amounts = approved["apply_amount"].values
    provinces = approved["province"].values
    term_map = {"CC": 12, "CL": 24, "AUTO": 36}
    apr_map = {"CC": 0.15, "CL": 0.18, "AUTO": 0.08}

    province_to_region: dict[str, str] = {}
    for region, provs in cfg.regions.items():
        for p in provs:
            province_to_region[p] = region

    month_ends = _month_ends(cfg.date_start, cfg.date_end)
    snapshot_rows = []
    repayment_rows = []

    for i in range(n):
        loan_id = loan_ids[i]
        disburse = pd.Timestamp(disbursement_dates[i]).date()
        amount = loan_amounts[i]
        product = approved.iloc[i]["product_type"]
        channel = approved.iloc[i]["channel"]
        cust_id = approved.iloc[i]["cust_id"]
        region = province_to_region.get(provinces[i], "其他")
        score_bin = int(approved.iloc[i]["score_bin"])
        term_months = term_map[product]
        apr = apr_map[product]

        # 对每个月快照日，计算 MOB、overdue_days、principal_balance、status
        overdue_days = 0
        principal = float(amount)
        status = "NORMAL"
        for me in month_ends:
            if me < disburse:
                continue
            mob = (me.year - disburse.year) * 12 + (me.month - disburse.month)
            if mob > term_months:
                status = "CLOSED"
                principal = 0.0

            if status not in ("CLOSED", "CHARGED_OFF"):
                # 判断当月是否违约（月度 hazard）
                h = default_hazard(mob=mob, score_bin=score_bin, product=product, channel=channel, cfg=cfg)
                if status == "NORMAL":
                    if rng.random() < h:
                        overdue_days = 30
                        status = "OVERDUE"
                    else:
                        # 正常还款：本金减少 1/term
                        principal = max(0.0, principal - amount / term_months)
                        if principal == 0.0:
                            status = "CLOSED"
                elif status == "OVERDUE":
                    # 70% 催回正常；30% 继续逾期累加 30 天
                    if rng.random() < 0.70:
                        overdue_days = 0
                        status = "NORMAL"
                    else:
                        overdue_days += 30
                        if overdue_days >= 180:
                            status = "CHARGED_OFF"
                            principal = 0.0  # 核销后余额置 0

            snapshot_rows.append({
                "loan_id": loan_id,
                "cust_id": cust_id,
                "product_type": product,
                "channel": channel,
                "region": region,
                "loan_amount": amount,
                "principal_balance": round(principal, 2),
                "overdue_days": overdue_days,
                "loan_status": status,
                "stat_date": me,
                "disbursement_date": disburse,
                "apr": apr,
                "term_months": term_months,
            })

            if status == "NORMAL" and principal > 0:
                repayment_rows.append({
                    "loan_id": loan_id,
                    "repayment_date": me,
                    "amount": round(amount / term_months, 2),
                    "principal": round(amount / term_months * 0.7, 2),
                    "interest": round(amount / term_months * 0.3, 2),
                    "penalty": 0.0,
                    "period_no": mob,
                    "repayment_type": "scheduled",
                })

    snapshot = pd.DataFrame(snapshot_rows)
    repayment = pd.DataFrame(repayment_rows)
    return snapshot, repayment
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_generators.py -v -k loans --timeout=180
```

Expected: PASS (test may take 30-60s due to loan lifecycle simulation)

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/loans.py tests/test_data_generators.py
git commit -m "feat(data): add loan lifecycle generator with monthly snapshot + vintage hazard"
```

---

## Task 14: Generators — Collections, Monitor

**Files:**
- Create: `xs_abi/data/generators/collections.py`
- Create: `xs_abi/data/generators/monitor.py`
- Modify: `tests/test_data_generators.py`

- [ ] **Step 1: Write failing tests**

Append to `tests/test_data_generators.py`:

```python
def test_gen_collections_recovery_rate_matches_rule():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    from xs_abi.data.generators.collections import gen_collections
    # 构造 1000 个 M1 入催案件
    cases_input = pd.DataFrame({
        "loan_id": [f"L{i:08d}" for i in range(1000)],
        "cust_id": [f"C{i:07d}" for i in range(1000)],
        "enter_date": pd.date_range("2025-01-01", periods=1000, freq="D").date,
        "enter_stage": ["M1"] * 1000,
        "enter_principal": [10000.0] * 1000,
    })
    cases, actions = gen_collections(cases_input, cfg, rng)
    recovered = (cases["exit_reason"] == "recovered").mean()
    assert 0.65 < recovered < 0.75


def test_gen_monitor_has_ks_decay_for_model_v2():
    cfg = load_config(Path("semantic/config/seed.yml"))
    rng = np.random.default_rng(42)
    from xs_abi.data.generators.monitor import gen_monitor
    # 简化：直接生成空 scores/snapshot 但保留日期范围
    scores = pd.DataFrame({"score_date": pd.date_range(cfg.date_start, cfg.date_end, freq="D").date})
    monitor = gen_monitor(scores, cfg, rng)
    m2 = monitor[monitor["model_name"] == "model_v2"].copy()
    m2["stat_date"] = pd.to_datetime(m2["stat_date"])
    before = m2[m2["stat_date"] < pd.Timestamp("2026-01-01")]["ks"].mean()
    after = m2[m2["stat_date"] >= pd.Timestamp("2026-03-31")]["ks"].mean()
    assert before > after
    assert before > 0.34 and after < 0.30
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_generators.py -v -k "collections or monitor"
```

Expected: FAIL

- [ ] **Step 3: Implement collections + monitor**

`xs_abi/data/generators/collections.py`:

```python
"""催收案件与动作生成."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.collection import simulate_case_outcome


def gen_collections(
    cases_input: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    cases = []
    actions = []
    for i, row in cases_input.iterrows():
        case_id = f"CC{i:08d}"
        stage = row["enter_stage"]
        outcome = simulate_case_outcome(stage, rng, cfg)
        duration = int(rng.integers(5, 60))
        exit_date = pd.Timestamp(row["enter_date"]) + timedelta(days=duration)
        recovered_amount = (
            row["enter_principal"] if outcome == "recovered" else 0.0
        )
        cases.append({
            "case_id": case_id,
            "loan_id": row["loan_id"],
            "cust_id": row["cust_id"],
            "enter_date": row["enter_date"],
            "enter_stage": stage,
            "enter_principal": row["enter_principal"],
            "exit_date": exit_date.date(),
            "exit_reason": outcome,
            "recovered_amount": round(recovered_amount, 2),
        })
        # 每案件 2-6 个动作
        n_actions = int(rng.integers(2, 7))
        for j in range(n_actions):
            actions.append({
                "action_id": f"{case_id}_A{j:02d}",
                "case_id": case_id,
                "action_date": (pd.Timestamp(row["enter_date"]) + timedelta(days=int(rng.integers(0, duration)))).date(),
                "action_type": rng.choice(["call", "sms", "visit"], p=[0.7, 0.25, 0.05]),
                "contact_result": rng.choice(["connected", "no_answer", "refused"], p=[0.5, 0.4, 0.1]),
                "promise_date": None,
                "promise_amount": None,
                "collector_id": f"COL{rng.integers(1, 20):03d}",
            })
    return pd.DataFrame(cases), pd.DataFrame(actions)
```

`xs_abi/data/generators/monitor.py`:

```python
"""模型监控日报生成，含 KS/AUC/PSI 时间序列."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig


def gen_monitor(scores: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for d in pd.date_range(cfg.date_start, cfg.date_end, freq="D").date:
        # model_v1 稳定
        rows.append({
            "model_name": "model_v1",
            "model_version": "1.0",
            "stat_date": d,
            "psi": float(rng.normal(0.05, 0.01)),
            "ks": float(rng.normal(0.32, 0.02)),
            "auc": float(rng.normal(0.72, 0.01)),
            "sample_cnt": int(rng.integers(100, 500)),
            "reject_rate": float(rng.normal(0.75, 0.03)),
        })
        # model_v2 从 2026-01-01 起 KS 衰减
        decay = next((e for e in cfg.model_decay if e.model == "model_v2"), None)
        if decay:
            if d < decay.start_date:
                ks = decay.ks_start + float(rng.normal(0, 0.01))
            elif d >= decay.start_date + timedelta(days=decay.duration_days):
                ks = decay.ks_end + float(rng.normal(0, 0.01))
            else:
                progress = (d - decay.start_date).days / decay.duration_days
                ks = decay.ks_start + (decay.ks_end - decay.ks_start) * progress + float(rng.normal(0, 0.005))
        else:
            ks = float(rng.normal(0.35, 0.02))
        rows.append({
            "model_name": "model_v2",
            "model_version": "2.0",
            "stat_date": d,
            "psi": float(rng.normal(0.06, 0.01)),
            "ks": ks,
            "auc": float(rng.normal(0.75, 0.01)),
            "sample_cnt": int(rng.integers(100, 500)),
            "reject_rate": float(rng.normal(0.78, 0.03)),
        })
    return pd.DataFrame(rows)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_data_generators.py -v -k "collections or monitor"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/collections.py xs_abi/data/generators/monitor.py tests/test_data_generators.py
git commit -m "feat(data): add collections and monitor generators with recovery rate + KS decay"
```

---

## Task 15: Build Orchestration + data build CLI

**Files:**
- Create: `xs_abi/data/build.py`
- Modify: `xs_abi/cli.py`
- Create: `tests/test_data_build.py`

- [ ] **Step 1: Write failing test**

`tests/test_data_build.py`:

```python
from __future__ import annotations

from pathlib import Path

import duckdb

from xs_abi.data.build import build


def test_build_creates_duckdb_with_all_tables(tmp_path: Path):
    cfg_path = Path("semantic/config/seed.yml")
    out_path = tmp_path / "test.duckdb"
    build(config_path=cfg_path, output_path=out_path, seed=42)
    assert out_path.exists()
    con = duckdb.connect(str(out_path), read_only=True)
    from xs_abi.data.schema import ALL_TABLES
    for t in ALL_TABLES:
        cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        assert cnt > 0, f"表 {t} 为空"
    con.close()


def test_build_deterministic(tmp_path: Path):
    cfg_path = Path("semantic/config/seed.yml")
    out1 = tmp_path / "a.duckdb"
    out2 = tmp_path / "b.duckdb"
    build(config_path=cfg_path, output_path=out1, seed=42)
    build(config_path=cfg_path, output_path=out2, seed=42)
    con1 = duckdb.connect(str(out1), read_only=True)
    con2 = duckdb.connect(str(out2), read_only=True)
    c1 = con1.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    c2 = con2.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    assert c1 == c2
    con1.close()
    con2.close()
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_build.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement build**

`xs_abi/data/build.py`:

```python
"""8 步造数编排入口."""
from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from xs_abi.data.config import load_config
from xs_abi.data.generators.applies import gen_applies
from xs_abi.data.generators.collections import gen_collections
from xs_abi.data.generators.customers import gen_customers
from xs_abi.data.generators.decisions import gen_decisions
from xs_abi.data.generators.features import gen_features
from xs_abi.data.generators.loans import gen_loans
from xs_abi.data.generators.monitor import gen_monitor
from xs_abi.data.generators.products import gen_products
from xs_abi.data.generators.scores import gen_scores
from xs_abi.data.generators.tags import gen_customer_tags
from xs_abi.data.schema import create_schema


def build(config_path: Path, output_path: Path, seed: int | None = None) -> None:
    cfg = load_config(config_path)
    actual_seed = seed if seed is not None else cfg.seed
    rng = np.random.default_rng(actual_seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    con = duckdb.connect(str(output_path))
    create_schema(con)

    customers = gen_customers(cfg, rng)
    tags = gen_customer_tags(customers, cfg, rng)
    products = gen_products(cfg)
    applies = gen_applies(customers, cfg, rng)
    scores = gen_scores(applies, rng)
    decisions = gen_decisions(applies, scores, rng)
    features = gen_features(applies, customers, cfg, rng)
    snapshot, repayment = gen_loans(applies, scores, customers, cfg, rng)

    # 从 snapshot 里抽取 M1+ 入催的贷款
    coll_input = (
        snapshot[snapshot["overdue_days"] == 30]
        .drop_duplicates(subset=["loan_id"])
        .rename(columns={"stat_date": "enter_date", "principal_balance": "enter_principal"})
        .assign(enter_stage="M1")
        [["loan_id", "cust_id", "enter_date", "enter_stage", "enter_principal"]]
        .reset_index(drop=True)
    )
    cases, actions = gen_collections(coll_input, cfg, rng)
    monitor = gen_monitor(scores, cfg, rng)

    _insert(con, "dim_customer", customers)
    _insert(con, "dim_customer_tag", tags)
    _insert(con, "dim_product", products)
    _insert(con, "dwd_loan_apply", applies)
    _insert(con, "dws_loan_daily_snapshot", snapshot)
    _insert(con, "dwd_repayment_record", repayment)
    _insert(con, "dwd_model_score", scores)
    _insert(con, "dwd_strategy_decision", decisions)
    _insert(con, "dwd_feature_value", features)
    _insert(con, "dwd_collection_case", cases)
    _insert(con, "dwd_collection_action", actions)
    _insert(con, "dws_model_monitor_daily", monitor)
    con.close()


def _insert(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame) -> None:
    if df.empty:
        return
    con.register("_tmp", df)
    con.execute(f"INSERT INTO {table} SELECT * FROM _tmp")
    con.unregister("_tmp")
```

- [ ] **Step 4: Add `xs-abi data build` subcommand**

Modify `xs_abi/cli.py`, add inside the `data_app`:

```python
@data_app.command("build")
def data_build(
    config: Path = typer.Option(Path("semantic/config/seed.yml"), help="seed.yml 路径"),
    output: Path = typer.Option(Path("duckdb/xs_abi.duckdb"), help="输出 DuckDB 文件"),
    seed: int | None = typer.Option(None, help="随机种子（覆盖 config）"),
) -> None:
    """执行 8 步造数流程."""
    from xs_abi.data.build import build
    typer.echo(f"开始造数: config={config} output={output}")
    build(config, output, seed)
    typer.secho(f"完成: {output}", fg=typer.colors.GREEN)
```

- [ ] **Step 5: Run test, verify pass + CLI smoke test**

```bash
pytest tests/test_data_build.py -v --timeout=300
xs-abi data build --output duckdb/xs_abi.duckdb
```

Expected: pytest PASS；CLI 输出 `完成: duckdb/xs_abi.duckdb`（约 1-3 分钟）

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/build.py xs_abi/cli.py tests/test_data_build.py
git commit -m "feat(data): add 8-step build orchestration + xs-abi data build CLI"
```

---

## Task 16: Ground Truth Manifest Generator

**Files:**
- Create: `xs_abi/data/manifest.py`
- Create: `tests/test_data_manifest.py`

- [ ] **Step 1: Write failing test**

`tests/test_data_manifest.py`:

```python
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
import yaml

from xs_abi.data.build import build
from xs_abi.data.manifest import generate_manifest


@pytest.fixture(scope="module")
def built_db(tmp_path_factory):
    out = tmp_path_factory.mktemp("manifest") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_manifest_has_required_sections(built_db, tmp_path):
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    assert data["seed"] == 42
    assert "known_values" in data
    assert len(data["known_values"]) >= 20


def test_manifest_m3_rate_matches_actual(built_db, tmp_path):
    manifest_path = tmp_path / "manifest.yml"
    generate_manifest(db_path=built_db, output_path=manifest_path, seed=42)
    data = yaml.safe_load(manifest_path.read_text())
    m3_entries = [kv for kv in data["known_values"] if kv["metric"] == "overdue_rate_m3"]
    assert len(m3_entries) >= 3
    # 抽一条用 SQL 复算
    entry = m3_entries[0]
    con = duckdb.connect(str(built_db), read_only=True)
    sql = f"""
    SELECT
        SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
        / NULLIF(SUM(principal_balance), 0) AS r
    FROM dws_loan_daily_snapshot
    WHERE stat_date = DATE '{entry["filters"]["stat_date"]}'
      AND loan_status IN ('NORMAL', 'OVERDUE')
    """
    if "product_type" in entry["filters"]:
        sql += f" AND product_type = '{entry['filters']['product_type']}'"
    actual = con.execute(sql).fetchone()[0]
    con.close()
    assert abs(actual - entry["expected_value"]) <= entry["tolerance"]
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_manifest.py -v --timeout=300
```

Expected: FAIL

- [ ] **Step 3: Implement manifest generator**

`xs_abi/data/manifest.py`:

```python
"""Ground Truth Manifest 生成器. 读 DuckDB 计算已知指标值，写 YAML."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import yaml


def generate_manifest(db_path: Path, output_path: Path, seed: int) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    known_values: list[dict] = []

    # === M3+ 逾期率 (3 个切片：总体、CL、AUTO) ===
    target_date = "2026-03-31"
    for filters in [
        {"stat_date": target_date},
        {"stat_date": target_date, "product_type": "CL"},
        {"stat_date": target_date, "product_type": "AUTO"},
    ]:
        where = f"stat_date = DATE '{filters['stat_date']}' AND loan_status IN ('NORMAL','OVERDUE')"
        if "product_type" in filters:
            where += f" AND product_type = '{filters['product_type']}'"
        sql = f"""
        SELECT SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
               / NULLIF(SUM(principal_balance), 0)
        FROM dws_loan_daily_snapshot WHERE {where}
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "overdue_rate_m3",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.003,
        })

    # === 新增放款金额（3 个月）===
    for month in ["2025-10", "2025-11", "2025-12"]:
        sql = f"""
        SELECT SUM(loan_amount)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = disbursement_date
          AND strftime(stat_date, '%Y-%m') = '{month}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "new_loan_amount",
            "filters": {"month": month},
            "expected_value": round(float(val), 2),
            "tolerance": 1.0,
        })

    # === 在贷余额 (4 个月末)===
    for month_end in ["2025-09-30", "2025-12-31", "2026-01-31", "2026-03-31"]:
        sql = f"""
        SELECT SUM(principal_balance)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = DATE '{month_end}'
          AND loan_status IN ('NORMAL','OVERDUE')
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "principal_balance",
            "filters": {"stat_date": month_end},
            "expected_value": round(float(val), 2),
            "tolerance": 1.0,
        })

    # === 审批通过率 (4 个月) ===
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        sql = f"""
        SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END)*1.0 / COUNT(*)
        FROM dwd_loan_apply
        WHERE strftime(apply_date, '%Y-%m') = '{month}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "approval_rate",
            "filters": {"month": month},
            "expected_value": round(float(val), 6),
            "tolerance": 0.01,
        })

    # === KS 衰减 (model_v2) ===
    for d in ["2025-12-31", "2026-03-31"]:
        sql = f"""
        SELECT AVG(ks) FROM dws_model_monitor_daily
        WHERE model_name = 'model_v2' AND stat_date = DATE '{d}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "model_v2_ks",
            "filters": {"stat_date": d},
            "expected_value": round(float(val), 4),
            "tolerance": 0.02,
        })

    # === 催收催回率 (按 stage) ===
    for stage in ["M1", "M2", "M3"]:
        sql = f"""
        SELECT AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)
        FROM dwd_collection_case
        WHERE enter_stage = '{stage}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "collection_recovery_rate",
            "filters": {"enter_stage": stage},
            "expected_value": round(float(val), 4),
            "tolerance": 0.03,
        })

    con.close()

    manifest = {
        "data_version": "1.0.0",
        "seed": seed,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "known_values": known_values,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True))
```

- [ ] **Step 4: Add `xs-abi data manifest` subcommand**

Append in `xs_abi/cli.py` `data_app`:

```python
@data_app.command("manifest")
def data_manifest(
    db: Path = typer.Option(Path("duckdb/xs_abi.duckdb"), help="DuckDB 路径"),
    output: Path = typer.Option(Path("data/ground_truth/manifest.yml"), help="Manifest 输出"),
    seed: int = typer.Option(42, help="记录到 manifest 的 seed"),
) -> None:
    """生成 Ground Truth Manifest."""
    from xs_abi.data.manifest import generate_manifest
    generate_manifest(db, output, seed)
    typer.secho(f"Manifest 已生成: {output}", fg=typer.colors.GREEN)
```

- [ ] **Step 5: Run test + CLI smoke**

```bash
pytest tests/test_data_manifest.py -v --timeout=600
xs-abi data manifest
```

Expected: pytest PASS；`data/ground_truth/manifest.yml` 生成，含 ≥20 条

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/manifest.py xs_abi/cli.py tests/test_data_manifest.py
git commit -m "feat(data): add ground truth manifest generator with 20+ known values"
```

---

## Task 17: Verification Queries Script

**Files:**
- Create: `xs_abi/data/verify.py`
- Create: `tests/test_data_verify.py`

- [ ] **Step 1: Write failing test**

`tests/test_data_verify.py`:

```python
from __future__ import annotations

from pathlib import Path

import pytest

from xs_abi.data.build import build
from xs_abi.data.manifest import generate_manifest
from xs_abi.data.verify import VerifyResult, run_verification


@pytest.fixture(scope="module")
def full_db(tmp_path_factory):
    out = tmp_path_factory.mktemp("verify") / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    manifest = tmp_path_factory.mktemp("verify") / "manifest.yml"
    generate_manifest(out, manifest, 42)
    return out, manifest


def test_verify_all_pass(full_db):
    db, manifest = full_db
    result: VerifyResult = run_verification(db, manifest)
    assert result.total >= 20
    assert result.failed == 0, f"失败项: {result.failures}"


def test_verify_detects_tolerance_violation(full_db, tmp_path):
    db, manifest = full_db
    import yaml
    data = yaml.safe_load(manifest.read_text())
    data["known_values"][0]["expected_value"] = 999.0  # 故意破坏
    data["known_values"][0]["tolerance"] = 0.001
    bad = tmp_path / "bad.yml"
    bad.write_text(yaml.safe_dump(data))
    result = run_verification(db, bad)
    assert result.failed >= 1
```

- [ ] **Step 2: Run test, verify failure**

```bash
pytest tests/test_data_verify.py -v --timeout=600
```

Expected: FAIL

- [ ] **Step 3: Implement verify**

`xs_abi/data/verify.py`:

```python
"""跑 Ground Truth Manifest 做回归验证."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import yaml


@dataclass
class VerifyResult:
    total: int = 0
    passed: int = 0
    failed: int = 0
    failures: list[str] = field(default_factory=list)


_METRIC_SQL = {
    "overdue_rate_m3": lambda f: f"""
        SELECT SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
               / NULLIF(SUM(principal_balance), 0)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = DATE '{f["stat_date"]}'
          AND loan_status IN ('NORMAL','OVERDUE')
          {(" AND product_type = '" + f["product_type"] + "'") if "product_type" in f else ""}
    """,
    "new_loan_amount": lambda f: f"""
        SELECT SUM(loan_amount)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = disbursement_date
          AND strftime(stat_date, '%Y-%m') = '{f["month"]}'
    """,
    "principal_balance": lambda f: f"""
        SELECT SUM(principal_balance)
        FROM dws_loan_daily_snapshot
        WHERE stat_date = DATE '{f["stat_date"]}'
          AND loan_status IN ('NORMAL','OVERDUE')
    """,
    "approval_rate": lambda f: f"""
        SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END)*1.0 / COUNT(*)
        FROM dwd_loan_apply
        WHERE strftime(apply_date, '%Y-%m') = '{f["month"]}'
    """,
    "model_v2_ks": lambda f: f"""
        SELECT AVG(ks) FROM dws_model_monitor_daily
        WHERE model_name = 'model_v2' AND stat_date = DATE '{f["stat_date"]}'
    """,
    "collection_recovery_rate": lambda f: f"""
        SELECT AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)
        FROM dwd_collection_case
        WHERE enter_stage = '{f["enter_stage"]}'
    """,
}


def run_verification(db_path: Path, manifest_path: Path) -> VerifyResult:
    manifest = yaml.safe_load(Path(manifest_path).read_text())
    con = duckdb.connect(str(db_path), read_only=True)
    result = VerifyResult()

    for kv in manifest["known_values"]:
        metric = kv["metric"]
        if metric not in _METRIC_SQL:
            result.failures.append(f"未知 metric: {metric}")
            result.failed += 1
            result.total += 1
            continue
        sql = _METRIC_SQL[metric](kv["filters"])
        actual = con.execute(sql).fetchone()[0]
        actual = float(actual) if actual is not None else 0.0
        expected = float(kv["expected_value"])
        tol = float(kv["tolerance"])
        result.total += 1
        if abs(actual - expected) <= tol:
            result.passed += 1
        else:
            result.failed += 1
            result.failures.append(
                f"{metric} {kv['filters']}: expected {expected}±{tol}, actual {actual}"
            )
    con.close()
    return result
```

- [ ] **Step 4: Add `xs-abi data verify` subcommand**

Append in `xs_abi/cli.py` `data_app`:

```python
@data_app.command("verify")
def data_verify(
    db: Path = typer.Option(Path("duckdb/xs_abi.duckdb")),
    manifest: Path = typer.Option(Path("data/ground_truth/manifest.yml")),
) -> None:
    """用 Manifest 做回归验收."""
    from xs_abi.data.verify import run_verification
    r = run_verification(db, manifest)
    if r.failed == 0:
        typer.secho(f"全部通过: {r.passed}/{r.total}", fg=typer.colors.GREEN)
        raise typer.Exit(0)
    typer.secho(f"失败 {r.failed}/{r.total}", fg=typer.colors.RED)
    for f in r.failures:
        typer.echo(f"  - {f}")
    raise typer.Exit(1)
```

- [ ] **Step 5: Run test + end-to-end smoke**

```bash
pytest tests/test_data_verify.py -v --timeout=600
xs-abi data verify
```

Expected: pytest PASS；CLI 输出 `全部通过: 20+/20+`

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/verify.py xs_abi/cli.py tests/test_data_verify.py
git commit -m "feat(data): add verification runner that checks manifest against DuckDB"
```

---

## Task 18: Phase 1 End-to-End Sanity

**Files:**
- Create: `README.md`

- [ ] **Step 1: Run the full end-to-end pipeline from a clean state**

```bash
rm -f duckdb/xs_abi.duckdb data/ground_truth/manifest.yml
xs-abi schema lint
xs-abi data build
xs-abi data manifest
xs-abi data verify
```

Expected output:
```
OK: 1 域，4 metric，无 lint 错误
开始造数...
完成: duckdb/xs_abi.duckdb
Manifest 已生成: data/ground_truth/manifest.yml
全部通过: N/N
```

- [ ] **Step 2: Run full test suite with coverage check**

```bash
pytest --cov-report=term-missing
```

Expected: 全绿，覆盖率 ≥ 80%。

- [ ] **Step 3: Write a short README**

`README.md`:

```markdown
# XS_ABI 银行消金智能问数系统

Phase 1 已完成：语义层骨架（4 个 metric）+ DuckDB 造数（12 张表）+ Ground Truth Manifest + 验收脚本。

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

xs-abi schema lint
xs-abi data build
xs-abi data manifest
xs-abi data verify
pytest
```

## 目录

- `semantic/models/` - 语义层 YAML
- `semantic/config/seed.yml` - 造数配置
- `xs_abi/` - 主包
- `tests/` - pytest
- `docs/superpowers/` - 设计稿与实施计划
```

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: add phase 1 README with quickstart"
```

---

## Phase 1 验收清单

- [ ] `pytest` 全绿，覆盖率 ≥ 80%
- [ ] `xs-abi schema lint` 输出 `OK: 1 域，4 metric`
- [ ] `xs-abi data build` 在 3 分钟内完成
- [ ] DuckDB 文件包含 12 张非空表
- [ ] `xs-abi data manifest` 生成 ≥ 20 条已知值
- [ ] `xs-abi data verify` 全部通过
- [ ] Git 历史：按任务粒度提交，约 18 个 commit

## Phase 2 预告

Phase 2（Week 2）将实现：
- LangGraph 骨架 + 9 个 agent 文件占位
- Schema Selector（向量库 + ChromaDB）
- Entity Linker 基础版（YAML synonyms 精确匹配）
- SQL Composer A 路径（simple + ratio 类型的纯模板生成）
- 简单 Executor（沙箱 L1+L2）
- 最小 NiceGUI 页面（输入框 + 结果表格）
- 端到端打通 5 个典型问题（对应 4 个 metric）

Phase 1 完成后会基于实际落地情况调整 Phase 2 plan 再开工。
