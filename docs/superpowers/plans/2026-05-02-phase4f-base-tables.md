# Phase 4f — 语义底表库 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 引入 6 张 dwm 宽表（DuckDB View）+ 5 个 metric 迁移 + strategy_hit_rate 升 A + 13 个新 metric（首逾 6 / 放款人数 2 / 在逾 2 / 授信 3）+ lint 三规则 + metric_groups 增量。

**Architecture:** 新增原表 `dwd_credit_grant`；`semantic/views/*.sql` 6 个 view 用 CREATE OR REPLACE VIEW 落库；`xs_abi/data/metrics/*.py` 旧 metric 改 datasource、新 metric 一文件一 metric；`semantic/lint` 加 3 个 dwm 规则；planner 加新 metric 识别；测试矩阵覆盖 view 创建/字段断言/一致性/A composer/golden case。

**Tech Stack:** Python 3.11+ / DuckDB / Pydantic v2 / sqlglot / pytest / NiceGUI / LangGraph

**Spec reference:** `docs/superpowers/specs/2026-05-02-xs-abi-phase4f-base-tables-design.md`

---

## File Structure

### Created
```
semantic/views/_registry.yml                       # view 元数据索引
semantic/views/dwm_disbursement.sql                # 放款宽表
semantic/views/dwm_application.sql                 # 申请宽表
semantic/views/dwm_repayment.sql                   # 还款宽表
semantic/views/dwm_fpd.sql                         # 首逾宽表
semantic/views/dwm_current_overdue.sql             # 在逾宽表
semantic/views/dwm_credit_line.sql                 # 授信宽表
xs_abi/data/views.py                               # view loader
xs_abi/data/generators/credit_grant.py             # 授信原表造数
xs_abi/data/metrics/avg_loan_amount.py             # A composer (新)
xs_abi/data/metrics/strategy_hit_rate.py           # A composer (升)
xs_abi/data/metrics/disbursement_customer_count.py
xs_abi/data/metrics/first_disbursement_customer_count.py
xs_abi/data/metrics/fpd_d1_count.py
xs_abi/data/metrics/fpd_d7_count.py
xs_abi/data/metrics/fpd_d30_count.py
xs_abi/data/metrics/fpd_d1_rate.py
xs_abi/data/metrics/fpd_d7_rate.py
xs_abi/data/metrics/fpd_d30_rate.py
xs_abi/data/metrics/current_overdue_count.py
xs_abi/data/metrics/overdue_balance.py
xs_abi/data/metrics/credit_grant_amount.py
xs_abi/data/metrics/credit_grant_count.py
xs_abi/data/metrics/credit_utilization.py
tests/data/test_credit_grant_generator.py
tests/data/test_views.py
tests/data/test_views_schema.py
tests/data/test_dwm_consistency.py
tests/data/metrics/test_phase4f_metrics.py         # 12 个新 metric 单测
tests/test_semantic_lint_dwm.py                    # 3 个 dwm lint 规则
tests/golden/cases/phase4f.yml                     # 12+3 个 NL2SQL golden
```

### Modified
```
xs_abi/data/schema.py                              # +dwd_credit_grant DDL
xs_abi/data/config.py                              # +CreditGrantConfig
xs_abi/data/build.py                               # +generate_credit_grant + create_dwm_views
xs_abi/data/metrics/__init__.py                    # COMPOSERS dict +14
xs_abi/data/metrics/new_loan_amount.py             # table → dwm_disbursement
xs_abi/data/metrics/apply_count.py                 # table → dwm_application
xs_abi/data/metrics/approval_rate.py               # table → dwm_application
xs_abi/data/metrics/reject_rate.py                 # table → dwm_application
semantic/config/seed.yml                           # +credit_grant block
semantic/models/asset_quality.yml                  # 5 metric datasource 改 + 13 新 metric + metric_groups
semantic/models/credit_application.yml             # strategy_hit_rate 改 datasource
xs_abi/cli/commands/semantic_lint.py               # +3 个 dwm 规则
xs_abi/agents/prompts/planner.j2                   # 加新 metric 识别例
README.md                                          # 顶部进度条 4f ✓
```

---

# M1 — 造数 + dwd_credit_grant 表

## Task 1: dwd_credit_grant DDL

**Files:**
- Modify: `xs_abi/data/schema.py`

- [ ] **Step 1: 写失败测试**

新建 `tests/data/test_credit_grant_generator.py`：

```python
"""dwd_credit_grant schema + generator 单测."""
import duckdb
import pytest

from xs_abi.data.schema import ALL_TABLES, create_schema


def test_dwd_credit_grant_in_all_tables():
    assert "dwd_credit_grant" in ALL_TABLES


def test_dwd_credit_grant_create_schema(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    create_schema(con)
    cols = {r[0] for r in con.execute("DESCRIBE dwd_credit_grant").fetchall()}
    expected = {"grant_id", "cust_id", "product_type", "credit_limit",
                "used_amount", "grant_date", "expire_date", "status"}
    assert cols >= expected
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
source /Users/yzq/.venvs/xs_abi/bin/activate
pytest tests/data/test_credit_grant_generator.py -v
```

期望：`KeyError: 'dwd_credit_grant'` 或 `Table not found`。

- [ ] **Step 3: 加 DDL + 加入 ALL_TABLES**

修改 `xs_abi/data/schema.py`：

`ALL_TABLES` 列表末尾追加：

```python
    "dws_model_monitor_daily",
    "dwd_credit_grant",
]
```

`_DDL` 末尾在 `dws_model_monitor_daily` 表后追加：

```sql
CREATE TABLE IF NOT EXISTS dwd_credit_grant (
    grant_id      VARCHAR PRIMARY KEY,
    cust_id       VARCHAR NOT NULL,
    product_type  VARCHAR NOT NULL,
    credit_limit  DECIMAL(18,2) NOT NULL,
    used_amount   DECIMAL(18,2) DEFAULT 0,
    grant_date    DATE NOT NULL,
    expire_date   DATE,
    status        VARCHAR NOT NULL
);
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_credit_grant_generator.py -v
```

期望：2 PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/schema.py tests/data/test_credit_grant_generator.py
git commit -m "feat(phase4f): +dwd_credit_grant DDL (8 fields)"
```

---

## Task 2: CreditGrantConfig + seed.yml

**Files:**
- Modify: `xs_abi/data/config.py`
- Modify: `semantic/config/seed.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_credit_grant_generator.py`：

```python
from pathlib import Path
from xs_abi.data.config import load_config


def test_credit_grant_config_loads():
    cfg = load_config(Path("semantic/config/seed.yml"))
    cg = cfg.credit_grant
    assert set(cg.grant_probabilities.keys()) == {"CC", "CL", "AUTO"}
    assert cg.status_distribution["ACTIVE"] >= 0.9
    assert len(cg.score_multiplier) == 5  # 5 个 score_bin
    assert cg.base_limits  # income_level → product → base limit
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_credit_grant_generator.py::test_credit_grant_config_loads -v
```

期望：`AttributeError: 'SeedConfig' object has no attribute 'credit_grant'`。

- [ ] **Step 3: 加 CreditGrantConfig + 装入 SeedConfig**

修改 `xs_abi/data/config.py`，在 `SeedConfig` 上方加：

```python
class CreditGrantConfig(_Base):
    grant_probabilities: dict[str, float]    # CC/CL/AUTO → prob
    score_multiplier: list[float] = Field(min_length=5, max_length=5)
    status_distribution: dict[str, float]    # ACTIVE/EXPIRED/FROZEN → prob
    base_limits: dict[str, dict[str, float]] # income_level → product → base
    expire_days: int = 730

    @model_validator(mode="after")
    def _check(self) -> "CreditGrantConfig":
        if abs(sum(self.status_distribution.values()) - 1.0) > 1e-6:
            raise ValueError("status_distribution 必须和为 1.0")
        for p, v in self.grant_probabilities.items():
            if not 0 <= v <= 1:
                raise ValueError(f"grant_probabilities[{p}]={v} 超界")
        return self
```

`SeedConfig` 末尾加字段：

```python
    regions: dict[str, list[str]]
    credit_grant: CreditGrantConfig    # 新增
```

修改 `semantic/config/seed.yml`，末尾追加：

```yaml
credit_grant:
  grant_probabilities:
    CC: 0.7
    CL: 0.5
    AUTO: 0.3
  score_multiplier: [1.6, 1.2, 1.0, 0.8, 0.6]   # 5 bin: 高→低
  status_distribution:
    ACTIVE: 0.95
    EXPIRED: 0.04
    FROZEN: 0.01
  base_limits:
    high:    { CC: 50000, CL: 200000, AUTO: 500000 }
    middle:  { CC: 30000, CL: 100000, AUTO: 300000 }
    low:     { CC: 10000, CL: 50000,  AUTO: 100000 }
  expire_days: 730
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_credit_grant_generator.py::test_credit_grant_config_loads -v
```

期望：PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/config.py semantic/config/seed.yml \
        tests/data/test_credit_grant_generator.py
git commit -m "feat(phase4f): +CreditGrantConfig + seed.yml block"
```

---

## Task 3: credit_grant 造数器

**Files:**
- Create: `xs_abi/data/generators/credit_grant.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_credit_grant_generator.py`：

```python
import numpy as np
import pandas as pd

from xs_abi.data.generators.credit_grant import gen_credit_grant
from xs_abi.data.config import CreditGrantConfig


def test_gen_credit_grant_shape_and_invariants():
    cfg = CreditGrantConfig(
        grant_probabilities={"CC": 1.0, "CL": 1.0, "AUTO": 1.0},  # 全发
        score_multiplier=[1.6, 1.2, 1.0, 0.8, 0.6],
        status_distribution={"ACTIVE": 1.0, "EXPIRED": 0.0, "FROZEN": 0.0},
        base_limits={"high":   {"CC": 50000, "CL": 200000, "AUTO": 500000},
                     "middle": {"CC": 30000, "CL": 100000, "AUTO": 300000},
                     "low":    {"CC": 10000, "CL": 50000,  "AUTO": 100000}},
        expire_days=730,
    )
    customers = pd.DataFrame({
        "cust_id": ["C001", "C002"],
        "income_level": ["high", "low"],
        "credit_score_bin": [1, 5],
        "register_date": [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-06-01")],
    })
    loans = pd.DataFrame({
        "cust_id": ["C001"],
        "product_type": ["CC"],
        "loan_status": ["NORMAL"],
        "principal_balance": [10000.0],
    })
    rng = np.random.default_rng(42)

    df = gen_credit_grant(customers, loans, cfg, rng)

    assert len(df) == 2 * 3  # 2 客户 × 3 产品（全发）
    assert {"grant_id", "cust_id", "product_type", "credit_limit",
            "used_amount", "grant_date", "expire_date", "status"} <= set(df.columns)
    # 主键唯一
    assert df["grant_id"].is_unique
    # used_amount 来自 loans
    c001_cc = df[(df.cust_id == "C001") & (df.product_type == "CC")].iloc[0]
    assert c001_cc.used_amount == 10000.0
    c002_cc = df[(df.cust_id == "C002") & (df.product_type == "CC")].iloc[0]
    assert c002_cc.used_amount == 0.0
    # credit_limit > 0
    assert (df["credit_limit"] > 0).all()
    # status 全 ACTIVE
    assert (df["status"] == "ACTIVE").all()


def test_gen_credit_grant_used_only_normal_overdue():
    """CHARGED_OFF/CLOSED 的 loan 不计入 used_amount."""
    cfg = CreditGrantConfig(
        grant_probabilities={"CC": 1.0, "CL": 0.0, "AUTO": 0.0},
        score_multiplier=[1.0]*5,
        status_distribution={"ACTIVE": 1.0, "EXPIRED": 0.0, "FROZEN": 0.0},
        base_limits={"middle": {"CC": 30000, "CL": 100000, "AUTO": 300000}},
        expire_days=730,
    )
    customers = pd.DataFrame({
        "cust_id": ["C001"],
        "income_level": ["middle"],
        "credit_score_bin": [3],
        "register_date": [pd.Timestamp("2024-01-01")],
    })
    loans = pd.DataFrame({
        "cust_id": ["C001", "C001", "C001"],
        "product_type": ["CC", "CC", "CC"],
        "loan_status": ["NORMAL", "CHARGED_OFF", "OVERDUE"],
        "principal_balance": [5000.0, 7000.0, 3000.0],
    })
    rng = np.random.default_rng(0)
    df = gen_credit_grant(customers, loans, cfg, rng)
    assert df.iloc[0].used_amount == 8000.0  # NORMAL + OVERDUE
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_credit_grant_generator.py -v
```

期望：`ModuleNotFoundError: xs_abi.data.generators.credit_grant`。

- [ ] **Step 3: 写 generator**

新建 `xs_abi/data/generators/credit_grant.py`：

```python
"""授信表造数：每个 (cust_id, product_type) 按概率发一笔，used_amount 派生自 loans."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.config import CreditGrantConfig


_PRODUCTS = ("CC", "CL", "AUTO")
_STATUSES = ("ACTIVE", "EXPIRED", "FROZEN")


def gen_credit_grant(
    customers: pd.DataFrame,
    loans: pd.DataFrame,
    cfg: CreditGrantConfig,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """返回 dwd_credit_grant DataFrame。

    used_amount = SUM(principal_balance) over loans
                  WHERE loan_status IN ('NORMAL','OVERDUE')
                  GROUP BY (cust_id, product_type)
    """
    used_idx: dict[tuple[str, str], float] = (
        loans[loans["loan_status"].isin(["NORMAL", "OVERDUE"])]
        .groupby(["cust_id", "product_type"])["principal_balance"]
        .sum().to_dict()
    )

    status_probs = [cfg.status_distribution.get(s, 0.0) for s in _STATUSES]

    rows: list[dict] = []
    for cust in customers.itertuples(index=False):
        for product in _PRODUCTS:
            if rng.random() > cfg.grant_probabilities.get(product, 0.0):
                continue
            level_map = cfg.base_limits.get(cust.income_level, {})
            base = level_map.get(product)
            if base is None:
                continue
            # credit_score_bin 是 1-5；list 索引 0-4
            score_bin = int(getattr(cust, "credit_score_bin", 3))
            mult_idx = max(0, min(4, score_bin - 1))
            credit_limit = round(base * cfg.score_multiplier[mult_idx], 2)
            used = float(used_idx.get((cust.cust_id, product), 0.0))
            status = str(rng.choice(_STATUSES, p=status_probs))
            grant_date = pd.Timestamp(cust.register_date).date()
            expire_date = grant_date + timedelta(days=cfg.expire_days)
            rows.append({
                "grant_id": f"GRT_{cust.cust_id}_{product}",
                "cust_id": cust.cust_id,
                "product_type": product,
                "credit_limit": credit_limit,
                "used_amount": min(used, credit_limit),  # 不超过额度
                "grant_date": grant_date,
                "expire_date": expire_date,
                "status": status,
            })
    return pd.DataFrame(rows)
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_credit_grant_generator.py -v
```

期望：4 PASS（含前面 schema/config 测试）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/generators/credit_grant.py \
        tests/data/test_credit_grant_generator.py
git commit -m "feat(phase4f): credit_grant generator (used_amount 派生 from loans)"
```

---

## Task 4: build.py 接入 credit_grant

**Files:**
- Modify: `xs_abi/data/build.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_credit_grant_generator.py` 末尾：

```python
def test_build_emits_credit_grant_rows(tmp_path):
    """完整 build 后 dwd_credit_grant 应有数据."""
    from pathlib import Path
    import duckdb
    from xs_abi.data.build import build

    out = tmp_path / "test.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)

    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM dwd_credit_grant").fetchone()[0]
    assert n > 5000, f"credit_grant 行数过少: {n}"

    # 主键唯一
    dup = con.execute(
        "SELECT grant_id, COUNT(*) FROM dwd_credit_grant "
        "GROUP BY grant_id HAVING COUNT(*) > 1"
    ).fetchall()
    assert dup == [], f"grant_id 重复: {dup[:3]}"
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_credit_grant_generator.py::test_build_emits_credit_grant_rows -v
```

期望：`Table 'dwd_credit_grant' is empty` 或类似（没接入 build）。

- [ ] **Step 3: 接入 build.py**

修改 `xs_abi/data/build.py`：

import 段加：

```python
from xs_abi.data.generators.credit_grant import gen_credit_grant
```

`monitor = gen_monitor(scores, cfg, rng)` 之后追加：

```python
        # 11: 授信表（依赖 customers + loans 派生 used_amount）
        credit_grants = gen_credit_grant(customers, snapshot, cfg.credit_grant, rng)
```

`_insert(con, "dws_model_monitor_daily", monitor)` 之后追加：

```python
        _insert(con, "dwd_credit_grant", credit_grants)
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_credit_grant_generator.py -v
```

期望：5 PASS。

- [ ] **Step 5: 跑现有测试集 + verify**

```bash
pytest tests/ -q 2>&1 | tail -5
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
```

期望：现有 366 PASS（+5 新）；verify 49/49 OK（未引入回归）。

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/build.py tests/data/test_credit_grant_generator.py
git commit -m "feat(phase4f): build.py 接入 credit_grant 造数"
```

---

# M2 — 6 view 落地 + lint 集成

## Task 5: views.py loader + _registry.yml

**Files:**
- Create: `xs_abi/data/views.py`
- Create: `semantic/views/_registry.yml`
- Create: `tests/data/test_views.py`

- [ ] **Step 1: 写失败测试（loader 接口）**

新建 `tests/data/test_views.py`：

```python
"""dwm view loader 单测."""
from pathlib import Path

import pytest

from xs_abi.data.views import load_registry, ViewMeta


def test_load_registry_returns_list_of_view_meta():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    assert len(reg) >= 1
    assert all(isinstance(v, ViewMeta) for v in reg)
    names = {v.name for v in reg}
    assert "dwm_disbursement" in names  # 至少有一个


def test_view_meta_fields():
    reg = load_registry(Path("semantic/views/_registry.yml"))
    by_name = {v.name: v for v in reg}
    d = by_name["dwm_disbursement"]
    assert d.source == "dwm_disbursement.sql"
    assert "dws_loan_daily_snapshot" in d.base_tables
    assert {f.name for f in d.fields} >= {"loan_id", "cust_id", "disbursement_amount"}
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py -v
```

期望：`ModuleNotFoundError: xs_abi.data.views`。

- [ ] **Step 3: 写 loader + 占位 _registry.yml**

新建 `xs_abi/data/views.py`：

```python
"""DuckDB View loader：读 _registry.yml + .sql 文件，按依赖顺序 CREATE OR REPLACE."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import duckdb
import yaml


@dataclass(frozen=True)
class ViewField:
    name: str
    type: str = "string"


@dataclass(frozen=True)
class ViewMeta:
    name: str
    source: str
    base_tables: list[str] = field(default_factory=list)
    fields: list[ViewField] = field(default_factory=list)


def load_registry(path: Path) -> list[ViewMeta]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    out: list[ViewMeta] = []
    for entry in raw:
        fields_raw = entry.get("fields") or []
        out.append(ViewMeta(
            name=entry["name"],
            source=entry["source"],
            base_tables=list(entry.get("base_tables") or []),
            fields=[ViewField(name=f["name"], type=f.get("type", "string"))
                    for f in fields_raw],
        ))
    return out


def create_dwm_views(
    con: duckdb.DuckDBPyConnection,
    registry: Sequence[ViewMeta],
    views_dir: Path,
) -> None:
    """按 registry 顺序读 .sql + CREATE OR REPLACE VIEW <name> AS <sql>."""
    for v in registry:
        sql_path = views_dir / v.source
        sql = sql_path.read_text(encoding="utf-8").strip().rstrip(";")
        con.execute(f"CREATE OR REPLACE VIEW {v.name} AS {sql}")
```

新建 `semantic/views/_registry.yml`（占位，仅 dwm_disbursement 一项；后续 task 补全）：

```yaml
- name: dwm_disbursement
  source: dwm_disbursement.sql
  base_tables: [dws_loan_daily_snapshot, dim_customer, dim_product]
  fields:
    - { name: loan_id, type: string }
    - { name: cust_id, type: string }
    - { name: disbursement_amount, type: decimal }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：2 PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/views.py semantic/views/_registry.yml tests/data/test_views.py
git commit -m "feat(phase4f): views.py loader + _registry.yml 骨架"
```

---

## Task 6: dwm_disbursement.sql

**Files:**
- Create: `semantic/views/dwm_disbursement.sql`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
import duckdb

from xs_abi.data.build import build
from xs_abi.data.views import create_dwm_views


def _seed_db(tmp_path):
    out = tmp_path / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_dwm_disbursement_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, [r for r in reg if r.name == "dwm_disbursement"],
                    Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_disbursement").fetchone()[0]
    assert n > 1000, f"dwm_disbursement 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_disbursement").fetchall()}
    assert {"loan_id", "cust_id", "disbursement_amount", "product_type",
            "channel", "region", "is_first_loan", "disbursement_month"} <= cols
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_disbursement_creatable_and_nonempty -v
```

期望：`Catalog Error: Table with name dwm_disbursement does not exist` 或 view 创建失败（因 .sql 不存在）。

- [ ] **Step 3: 写 dwm_disbursement.sql**

新建 `semantic/views/dwm_disbursement.sql`：

```sql
WITH first_loan AS (
    SELECT
        loan_id,
        cust_id,
        ROW_NUMBER() OVER (
            PARTITION BY cust_id ORDER BY disbursement_date, loan_id
        ) AS loan_seq
    FROM (
        SELECT DISTINCT loan_id, cust_id, disbursement_date
        FROM dws_loan_daily_snapshot
    )
),
disb AS (
    SELECT DISTINCT
        s.loan_id, s.cust_id,
        s.disbursement_date,
        s.loan_amount AS disbursement_amount,
        s.loan_status,
        s.term_months,
        s.apr AS interest_rate,
        s.product_type,
        s.channel,
        s.region
    FROM dws_loan_daily_snapshot s
    WHERE s.stat_date = s.disbursement_date
)
SELECT
    d.loan_id, d.cust_id,
    d.disbursement_date,
    d.disbursement_amount,
    strftime(d.disbursement_date, '%Y-%m')                                  AS disbursement_month,
    strftime(d.disbursement_date, '%Y') || '-Q' ||
        CAST(EXTRACT(QUARTER FROM d.disbursement_date) AS VARCHAR)          AS disbursement_quarter,
    d.loan_status, d.term_months, d.interest_rate,
    d.product_type, p.product_name,
    d.channel,
    CASE
      WHEN c.age < 25         THEN '<25'
      WHEN c.age < 35         THEN '25-35'
      WHEN c.age < 45         THEN '35-45'
      WHEN c.age < 55         THEN '45-55'
      ELSE '55+'
    END                                                                     AS age_bin,
    c.gender,
    d.region,
    c.income_level,
    CAST(c.credit_score_bin AS VARCHAR)                                     AS credit_score_bin,
    (fl.loan_seq = 1)                                                       AS is_first_loan
FROM disb d
LEFT JOIN dim_customer c USING (cust_id)
LEFT JOIN dim_product  p USING (product_type)
LEFT JOIN first_loan   fl USING (loan_id, cust_id)
```

更新 `semantic/views/_registry.yml` `dwm_disbursement` 的 fields 段（替换占位）：

```yaml
- name: dwm_disbursement
  source: dwm_disbursement.sql
  base_tables: [dws_loan_daily_snapshot, dim_customer, dim_product]
  fields:
    - { name: loan_id, type: string }
    - { name: cust_id, type: string }
    - { name: disbursement_date, type: date }
    - { name: disbursement_amount, type: decimal }
    - { name: disbursement_month, type: string }
    - { name: disbursement_quarter, type: string }
    - { name: loan_status, type: string }
    - { name: term_months, type: int }
    - { name: interest_rate, type: decimal }
    - { name: product_type, type: string }
    - { name: product_name, type: string }
    - { name: channel, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
    - { name: credit_score_bin, type: string }
    - { name: is_first_loan, type: boolean }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：3 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_disbursement.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_disbursement view (19 cols)"
```

---

## Task 7: dwm_application.sql

**Files:**
- Create: `semantic/views/dwm_application.sql`
- Modify: `semantic/views/_registry.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
def test_dwm_application_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_application").fetchone()[0]
    assert n > 10_000, f"dwm_application 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_application").fetchall()}
    assert {"apply_id", "cust_id", "apply_date", "apply_status",
            "strategy_decision", "latest_score", "score_bin",
            "product_type", "channel", "is_first_apply"} <= cols
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_application_creatable_and_nonempty -v
```

期望：`Table dwm_application does not exist`。

- [ ] **Step 3: 写 dwm_application.sql + 更新 _registry.yml**

新建 `semantic/views/dwm_application.sql`：

```sql
WITH latest_score AS (
    SELECT apply_id, MAX(score) AS latest_score, MAX(score_bin) AS score_bin
    FROM dwd_model_score
    GROUP BY apply_id
),
strategy AS (
    SELECT apply_id, ANY_VALUE(decision) AS strategy_decision
    FROM dwd_strategy_decision
    GROUP BY apply_id
),
first_apply AS (
    SELECT
        apply_id,
        ROW_NUMBER() OVER (
            PARTITION BY cust_id ORDER BY apply_date, apply_id
        ) AS apply_seq
    FROM dwd_loan_apply
)
SELECT
    a.apply_id, a.cust_id,
    a.apply_date,
    strftime(a.apply_date, '%Y-%m')                                         AS apply_month,
    a.apply_amount,
    a.apply_status,
    s.strategy_decision,
    ls.latest_score,
    CAST(ls.score_bin AS VARCHAR)                                           AS score_bin,
    a.product_type,
    a.channel,
    CASE
      WHEN c.age < 25  THEN '<25'
      WHEN c.age < 35  THEN '25-35'
      WHEN c.age < 45  THEN '35-45'
      WHEN c.age < 55  THEN '45-55'
      ELSE '55+'
    END                                                                     AS age_bin,
    c.gender,
    c.province                                                              AS region,
    c.income_level,
    CAST(c.credit_score_bin AS VARCHAR)                                     AS credit_score_bin,
    (fa.apply_seq = 1)                                                      AS is_first_apply
FROM dwd_loan_apply a
LEFT JOIN latest_score ls USING (apply_id)
LEFT JOIN strategy     s  USING (apply_id)
LEFT JOIN first_apply  fa USING (apply_id)
LEFT JOIN dim_customer c  USING (cust_id)
```

`semantic/views/_registry.yml` 末尾追加：

```yaml
- name: dwm_application
  source: dwm_application.sql
  base_tables: [dwd_loan_apply, dwd_model_score, dwd_strategy_decision, dim_customer]
  fields:
    - { name: apply_id, type: string }
    - { name: cust_id, type: string }
    - { name: apply_date, type: date }
    - { name: apply_month, type: string }
    - { name: apply_amount, type: decimal }
    - { name: apply_status, type: string }
    - { name: strategy_decision, type: string }
    - { name: latest_score, type: decimal }
    - { name: score_bin, type: string }
    - { name: product_type, type: string }
    - { name: channel, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
    - { name: credit_score_bin, type: string }
    - { name: is_first_apply, type: boolean }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：4 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_application.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_application view (17 cols)"
```

---

## Task 8: dwm_repayment.sql

**Files:**
- Create: `semantic/views/dwm_repayment.sql`
- Modify: `semantic/views/_registry.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
def test_dwm_repayment_creatable_and_nonempty(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_repayment").fetchone()[0]
    assert n > 50_000, f"dwm_repayment 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_repayment").fetchall()}
    assert {"loan_id", "cust_id", "repay_date", "repay_amount",
            "disbursement_date", "mob", "product_type", "channel"} <= cols
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_repayment_creatable_and_nonempty -v
```

期望：`Table dwm_repayment does not exist`。

- [ ] **Step 3: 写 dwm_repayment.sql + 更新 _registry.yml**

新建 `semantic/views/dwm_repayment.sql`（嵌套引用 dwm_disbursement）：

```sql
SELECT
    r.loan_id || '_' || CAST(r.period_no AS VARCHAR)                        AS repay_id,
    r.loan_id,
    d.cust_id,
    r.repayment_date                                                        AS repay_date,
    r.amount                                                                AS repay_amount,
    strftime(r.repayment_date, '%Y-%m')                                     AS repay_month,
    d.disbursement_date,
    d.disbursement_amount,
    date_diff('day',   d.disbursement_date, r.repayment_date)               AS days_since_disbursement,
    date_diff('month', d.disbursement_date, r.repayment_date)               AS mob,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level
FROM dwd_repayment_record r
JOIN dwm_disbursement     d USING (loan_id)
```

`semantic/views/_registry.yml` 末尾追加：

```yaml
- name: dwm_repayment
  source: dwm_repayment.sql
  base_tables: [dwd_repayment_record, dwm_disbursement]
  fields:
    - { name: repay_id, type: string }
    - { name: loan_id, type: string }
    - { name: cust_id, type: string }
    - { name: repay_date, type: date }
    - { name: repay_amount, type: decimal }
    - { name: repay_month, type: string }
    - { name: disbursement_date, type: date }
    - { name: disbursement_amount, type: decimal }
    - { name: days_since_disbursement, type: int }
    - { name: mob, type: int }
    - { name: product_type, type: string }
    - { name: channel, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
```

注意 `dwm_repayment` 必须排在 `dwm_disbursement` 之后（嵌套依赖），_registry.yml 已是这个顺序。

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：5 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_repayment.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_repayment view (16 cols, 嵌套依赖 dwm_disbursement)"
```

---

## Task 9: dwm_fpd.sql

**Files:**
- Create: `semantic/views/dwm_fpd.sql`
- Modify: `semantic/views/_registry.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
def test_dwm_fpd_creatable_with_three_thresholds(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_fpd").fetchone()[0]
    assert n > 1000, f"dwm_fpd 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_fpd").fetchall()}
    assert {"loan_id", "cust_id", "first_fpd1_date",
            "first_fpd7_date", "first_fpd30_date",
            "mob_at_fpd1", "mob_at_fpd7", "mob_at_fpd30",
            "product_type", "channel"} <= cols
    # 子集关系：D30+ ≤ D7+ ≤ D1+
    n1 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd1_date IS NOT NULL").fetchone()[0]
    n7 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd7_date IS NOT NULL").fetchone()[0]
    n30 = con.execute("SELECT COUNT(*) FROM dwm_fpd WHERE first_fpd30_date IS NOT NULL").fetchone()[0]
    assert n30 <= n7 <= n1, f"D30+={n30} D7+={n7} D1+={n1}"
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_fpd_creatable_with_three_thresholds -v
```

期望：`Table dwm_fpd does not exist`。

- [ ] **Step 3: 写 dwm_fpd.sql + 更新 _registry.yml**

新建 `semantic/views/dwm_fpd.sql`：

```sql
WITH fpd_dates AS (
    SELECT
        loan_id,
        ANY_VALUE(cust_id)            AS cust_id,
        ANY_VALUE(disbursement_date)  AS disbursement_date,
        MIN(CASE WHEN overdue_days >= 1  THEN stat_date END) AS first_fpd1_date,
        MIN(CASE WHEN overdue_days >= 7  THEN stat_date END) AS first_fpd7_date,
        MIN(CASE WHEN overdue_days >= 30 THEN stat_date END) AS first_fpd30_date
    FROM dws_loan_daily_snapshot
    GROUP BY loan_id
)
SELECT
    f.loan_id, f.cust_id,
    f.disbursement_date,
    strftime(f.disbursement_date, '%Y-%m')                                  AS disbursement_month,
    f.first_fpd1_date,
    f.first_fpd7_date,
    f.first_fpd30_date,
    date_diff('month', f.disbursement_date, f.first_fpd1_date)              AS mob_at_fpd1,
    date_diff('month', f.disbursement_date, f.first_fpd7_date)              AS mob_at_fpd7,
    date_diff('month', f.disbursement_date, f.first_fpd30_date)             AS mob_at_fpd30,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level,
    d.credit_score_bin
FROM fpd_dates f
LEFT JOIN dwm_disbursement d USING (loan_id)
```

`semantic/views/_registry.yml` 末尾追加：

```yaml
- name: dwm_fpd
  source: dwm_fpd.sql
  base_tables: [dws_loan_daily_snapshot, dwm_disbursement]
  fields:
    - { name: loan_id, type: string }
    - { name: cust_id, type: string }
    - { name: disbursement_date, type: date }
    - { name: disbursement_month, type: string }
    - { name: first_fpd1_date, type: date }
    - { name: first_fpd7_date, type: date }
    - { name: first_fpd30_date, type: date }
    - { name: mob_at_fpd1, type: int }
    - { name: mob_at_fpd7, type: int }
    - { name: mob_at_fpd30, type: int }
    - { name: product_type, type: string }
    - { name: channel, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
    - { name: credit_score_bin, type: string }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：6 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_fpd.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_fpd view (D1/D7/D30 三阈值, 17 cols)"
```

---

## Task 10: dwm_current_overdue.sql

**Files:**
- Create: `semantic/views/dwm_current_overdue.sql`
- Modify: `semantic/views/_registry.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
def test_dwm_current_overdue_creatable_with_dual_stage(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_current_overdue").fetchone()[0]
    assert n > 1000, f"dwm_current_overdue 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_current_overdue").fetchall()}
    assert {"loan_id", "cust_id", "is_currently_overdue", "overdue_days",
            "overdue_balance", "overdue_stage_basic", "overdue_stage_fine"} <= cols
    # basic stage 取值 5 段
    basic = {r[0] for r in con.execute(
        "SELECT DISTINCT overdue_stage_basic FROM dwm_current_overdue"
    ).fetchall()}
    assert basic <= {"M0", "M1", "M2", "M3", "M3+"}
    # fine stage 取值 7 段
    fine = {r[0] for r in con.execute(
        "SELECT DISTINCT overdue_stage_fine FROM dwm_current_overdue"
    ).fetchall()}
    assert fine <= {"M0", "M1", "M2", "M3", "M4", "M5", "M6+"}
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_current_overdue_creatable_with_dual_stage -v
```

期望：`Table dwm_current_overdue does not exist`。

- [ ] **Step 3: 写 dwm_current_overdue.sql + 更新 _registry.yml**

新建 `semantic/views/dwm_current_overdue.sql`（取最新快照日 per loan）：

```sql
WITH latest AS (
    SELECT
        loan_id,
        MAX(stat_date) AS snapshot_date
    FROM dws_loan_daily_snapshot
    WHERE loan_status IN ('NORMAL', 'OVERDUE')
    GROUP BY loan_id
),
snap AS (
    SELECT
        s.loan_id,
        s.cust_id,
        s.stat_date AS snapshot_date,
        s.overdue_days,
        s.principal_balance,
        CASE WHEN s.overdue_days > 0 THEN s.principal_balance ELSE 0 END AS overdue_balance
    FROM dws_loan_daily_snapshot s
    JOIN latest l USING (loan_id, snapshot_date)
)
SELECT
    snap.loan_id, snap.cust_id,
    snap.snapshot_date,
    (snap.overdue_days > 0)            AS is_currently_overdue,
    snap.overdue_days,
    snap.overdue_balance,
    snap.principal_balance,
    CASE
      WHEN snap.overdue_days = 0       THEN 'M0'
      WHEN snap.overdue_days <= 30     THEN 'M1'
      WHEN snap.overdue_days <= 60     THEN 'M2'
      WHEN snap.overdue_days <= 90     THEN 'M3'
      ELSE 'M3+'
    END                                AS overdue_stage_basic,
    CASE
      WHEN snap.overdue_days = 0       THEN 'M0'
      WHEN snap.overdue_days <= 30     THEN 'M1'
      WHEN snap.overdue_days <= 60     THEN 'M2'
      WHEN snap.overdue_days <= 90     THEN 'M3'
      WHEN snap.overdue_days <= 120    THEN 'M4'
      WHEN snap.overdue_days <= 150    THEN 'M5'
      ELSE 'M6+'
    END                                AS overdue_stage_fine,
    d.product_type,
    d.channel,
    d.age_bin,
    d.gender,
    d.region,
    d.income_level
FROM snap
LEFT JOIN dwm_disbursement d USING (loan_id)
```

`semantic/views/_registry.yml` 末尾追加：

```yaml
- name: dwm_current_overdue
  source: dwm_current_overdue.sql
  base_tables: [dws_loan_daily_snapshot, dwm_disbursement]
  fields:
    - { name: loan_id, type: string }
    - { name: cust_id, type: string }
    - { name: snapshot_date, type: date }
    - { name: is_currently_overdue, type: boolean }
    - { name: overdue_days, type: int }
    - { name: overdue_balance, type: decimal }
    - { name: principal_balance, type: decimal }
    - { name: overdue_stage_basic, type: string }
    - { name: overdue_stage_fine, type: string }
    - { name: product_type, type: string }
    - { name: channel, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：7 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_current_overdue.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_current_overdue view (双 stage 5/7 段, 15 cols)"
```

---

## Task 11: dwm_credit_line.sql

**Files:**
- Create: `semantic/views/dwm_credit_line.sql`
- Modify: `semantic/views/_registry.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/test_views.py`：

```python
def test_dwm_credit_line_creatable_and_utilization(tmp_path):
    db = _seed_db(tmp_path)
    con = duckdb.connect(str(db))
    reg = load_registry(Path("semantic/views/_registry.yml"))
    create_dwm_views(con, reg, Path("semantic/views"))
    n = con.execute("SELECT COUNT(*) FROM dwm_credit_line").fetchone()[0]
    assert n > 5000, f"dwm_credit_line 行数过少: {n}"
    cols = {r[0] for r in con.execute("DESCRIBE dwm_credit_line").fetchall()}
    assert {"grant_id", "cust_id", "product_type", "credit_limit",
            "used_amount", "available_amount", "utilization_rate",
            "status", "grant_month"} <= cols
    # utilization_rate ∈ [0, 1]
    bad = con.execute(
        "SELECT COUNT(*) FROM dwm_credit_line "
        "WHERE utilization_rate < 0 OR utilization_rate > 1"
    ).fetchone()[0]
    assert bad == 0, f"utilization_rate 越界 {bad} 行"
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_views.py::test_dwm_credit_line_creatable_and_utilization -v
```

期望：`Table dwm_credit_line does not exist`。

- [ ] **Step 3: 写 dwm_credit_line.sql + 更新 _registry.yml**

新建 `semantic/views/dwm_credit_line.sql`：

```sql
SELECT
    g.grant_id, g.cust_id, g.product_type,
    g.credit_limit, g.used_amount,
    (g.credit_limit - g.used_amount)                                        AS available_amount,
    CASE WHEN g.credit_limit > 0
         THEN g.used_amount * 1.0 / g.credit_limit
         ELSE 0
    END                                                                     AS utilization_rate,
    g.grant_date, g.expire_date, g.status,
    strftime(g.grant_date, '%Y-%m')                                         AS grant_month,
    CASE
      WHEN c.age < 25  THEN '<25'
      WHEN c.age < 35  THEN '25-35'
      WHEN c.age < 45  THEN '35-45'
      WHEN c.age < 55  THEN '45-55'
      ELSE '55+'
    END                                                                     AS age_bin,
    c.gender,
    c.province                                                              AS region,
    c.income_level,
    CAST(c.credit_score_bin AS VARCHAR)                                     AS credit_score_bin
FROM dwd_credit_grant g
LEFT JOIN dim_customer c USING (cust_id)
```

`semantic/views/_registry.yml` 末尾追加：

```yaml
- name: dwm_credit_line
  source: dwm_credit_line.sql
  base_tables: [dwd_credit_grant, dim_customer]
  fields:
    - { name: grant_id, type: string }
    - { name: cust_id, type: string }
    - { name: product_type, type: string }
    - { name: credit_limit, type: decimal }
    - { name: used_amount, type: decimal }
    - { name: available_amount, type: decimal }
    - { name: utilization_rate, type: decimal }
    - { name: grant_date, type: date }
    - { name: expire_date, type: date }
    - { name: status, type: string }
    - { name: grant_month, type: string }
    - { name: age_bin, type: string }
    - { name: gender, type: string }
    - { name: region, type: string }
    - { name: income_level, type: string }
    - { name: credit_score_bin, type: string }
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_views.py -v
```

期望：8 PASS。

- [ ] **Step 5: Commit**

```bash
git add semantic/views/dwm_credit_line.sql semantic/views/_registry.yml \
        tests/data/test_views.py
git commit -m "feat(phase4f): dwm_credit_line view (16 cols)"
```

---

## Task 12: build.py 接入 create_dwm_views + consistency 测试

**Files:**
- Modify: `xs_abi/data/build.py`
- Create: `tests/data/test_dwm_consistency.py`

- [ ] **Step 1: 写失败测试**

新建 `tests/data/test_dwm_consistency.py`：

```python
"""dwm view 一致性校验：行数等于原表 DISTINCT id 数 + 子集关系."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.data.build import build


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("dwm_consistency") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_dwm_disbursement_matches_dws_distinct_loans(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_disbursement").fetchone()[0]
    dws_n = con.execute(
        "SELECT COUNT(DISTINCT loan_id) FROM dws_loan_daily_snapshot"
    ).fetchone()[0]
    assert dwm_n == dws_n, f"dwm_disbursement={dwm_n}, dws DISTINCT loan_id={dws_n}"
    con.close()


def test_dwm_application_row_count_matches_apply(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_application").fetchone()[0]
    apply_n = con.execute("SELECT COUNT(*) FROM dwd_loan_apply").fetchone()[0]
    assert dwm_n == apply_n
    con.close()


def test_dwm_fpd_subset_relationship(db):
    """D30+ 笔数 ≤ D7+ 笔数 ≤ D1+ 笔数（首逾阈值越严格命中越少）."""
    con = duckdb.connect(str(db), read_only=True)
    n1, n7, n30 = con.execute("""
        SELECT
            COUNT(*) FILTER (WHERE first_fpd1_date IS NOT NULL),
            COUNT(*) FILTER (WHERE first_fpd7_date IS NOT NULL),
            COUNT(*) FILTER (WHERE first_fpd30_date IS NOT NULL)
        FROM dwm_fpd
    """).fetchone()
    assert n30 <= n7 <= n1, f"D30+={n30} D7+={n7} D1+={n1}"
    con.close()


def test_dwm_credit_line_matches_dwd(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_credit_line").fetchone()[0]
    dwd_n = con.execute("SELECT COUNT(*) FROM dwd_credit_grant").fetchone()[0]
    assert dwm_n == dwd_n
    con.close()


def test_dwm_repayment_matches_dwd(db):
    con = duckdb.connect(str(db), read_only=True)
    dwm_n = con.execute("SELECT COUNT(*) FROM dwm_repayment").fetchone()[0]
    dwd_n = con.execute(
        "SELECT COUNT(*) FROM dwd_repayment_record r "
        "WHERE EXISTS (SELECT 1 FROM dwm_disbursement d WHERE d.loan_id=r.loan_id)"
    ).fetchone()[0]
    assert dwm_n == dwd_n
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/test_dwm_consistency.py -v
```

期望：`Table 'dwm_disbursement' is empty` 或类似（因 build.py 还没自动创建 view）。

- [ ] **Step 3: build.py 末尾追加 create_dwm_views**

修改 `xs_abi/data/build.py`：

import 段加：

```python
from xs_abi.data.views import create_dwm_views, load_registry
```

`_insert(con, "dwd_credit_grant", credit_grants)` 之后追加：

```python
        # 12: dwm 宽表层（按 _registry.yml 顺序 CREATE OR REPLACE VIEW）
        registry = load_registry(Path("semantic/views/_registry.yml"))
        create_dwm_views(con, registry, Path("semantic/views"))
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/test_dwm_consistency.py -v
pytest tests/data/test_views.py -v
```

期望：consistency 5 PASS，views 8 PASS。

- [ ] **Step 5: 跑全集 + verify**

```bash
pytest tests/ -q 2>&1 | tail -5
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
```

期望：现有 PASS 数量增加；verify 49/49 OK（M3 之前 metric 没变，verify 不应回归）。

- [ ] **Step 6: Commit**

```bash
git add xs_abi/data/build.py tests/data/test_dwm_consistency.py
git commit -m "feat(phase4f): build.py 接入 create_dwm_views + consistency 测试"
```

---

# M3 — 5 metric 迁移 + strategy_hit_rate 升 A

## Task 13: 迁移 new_loan_amount → dwm_disbursement

**Files:**
- Modify: `xs_abi/data/metrics/new_loan_amount.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

新建 `tests/data/metrics/test_phase4f_metrics.py`：

```python
"""Phase 4f 新增/迁移 metric 单测：composer 出 SQL + DuckDB 跑得通."""
from pathlib import Path

import duckdb
import pytest

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.build import build
from xs_abi.data.metrics import COMPOSERS


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    out = tmp_path_factory.mktemp("phase4f_metrics") / "t.duckdb"
    build(Path("semantic/config/seed.yml"), out, seed=42)
    return out


def test_new_loan_amount_uses_dwm_disbursement_and_supports_channel(db):
    intent = ParsedIntent(
        metrics=["new_loan_amount"],
        dimensions=["channel"],
        filters={},
    )
    sql = COMPOSERS["new_loan_amount"](intent)
    assert "dwm_disbursement" in sql
    # 之前 channel 在 valid_dimensions 内但 dws 表查不出来；现在能跑通
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 至少多渠道
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_new_loan_amount_uses_dwm_disbursement_and_supports_channel -v
```

期望：sql 含 `dws_loan_daily_snapshot` 而非 `dwm_disbursement`，断言失败。

- [ ] **Step 3: 改 composer + yml**

修改 `xs_abi/data/metrics/new_loan_amount.py`：

```python
"""新增放款金额：SUM(disbursement_amount) FROM dwm_disbursement (Phase 4f 迁移)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="new_loan_amount",
    table="dwm_disbursement",
    agg_expr="SUM(disbursement_amount)",
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `semantic/models/asset_quality.yml` 中 `new_loan_amount` 的 datasource + valid_dimensions（行号附近，改 `datasource:`、`default_filters:`、`valid_dimensions:` 三段）：

```yaml
  - name: new_loan_amount
    label: "新增放款金额"
    description: "当期新放款金额合计"
    synonyms: [放款额, 新发放贷款, 放款金额, 新增放款]
    type: simple
    sql: "SUM(disbursement_amount)"
    datasource: dwm_disbursement
    format: currency
    precision: 2
    default_filters: []
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, disbursement_month]
    valid_grains: [day, month, quarter, year]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.1"
```

- [ ] **Step 4: 跑测看通过 + 现有验证不破**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_new_loan_amount_uses_dwm_disbursement_and_supports_channel -v
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
```

期望：新测 PASS；verify 仍 49/49（new_loan_amount 月度切片相同值）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/new_loan_amount.py semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): new_loan_amount 迁移 dwm_disbursement (新增 channel/region/age_bin 维度)"
```

---

## Task 14: 新增 avg_loan_amount A composer

**Files:**
- Create: `xs_abi/data/metrics/avg_loan_amount.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_avg_loan_amount_uses_dwm_disbursement(db):
    intent = ParsedIntent(metrics=["avg_loan_amount"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["avg_loan_amount"](intent)
    assert "AVG(disbursement_amount)" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2  # 多产品类型
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_avg_loan_amount_uses_dwm_disbursement -v
```

期望：`KeyError: 'avg_loan_amount'`（不在 COMPOSERS）。

- [ ] **Step 3: 写 composer + 注册**

新建 `xs_abi/data/metrics/avg_loan_amount.py`：

```python
"""平均放款金额：AVG(disbursement_amount) FROM dwm_disbursement."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="avg_loan_amount",
    table="dwm_disbursement",
    agg_expr="AVG(disbursement_amount)",
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`：

import 段（按字母序）插入：

```python
from xs_abi.data.metrics.avg_loan_amount import compose as _avg_loan_amount
```

`COMPOSERS` dict 插入：

```python
    "avg_loan_amount": _avg_loan_amount,
```

修改 `semantic/models/asset_quality.yml` 中 `avg_loan_amount` 段：

```yaml
  - name: avg_loan_amount
    label: "平均放款金额"
    description: "当期放款户均金额（按 loan_id 计）"
    synonyms: [户均放款, 平均放款, 平均借款, 户均贷款金额]
    type: simple
    sql: "AVG(disbursement_amount)"
    datasource: dwm_disbursement
    format: currency
    precision: 2
    default_filters: []
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, disbursement_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.1"
    business_rules:
      - "户均金额波动大；本 metric 仅返回均值"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_avg_loan_amount_uses_dwm_disbursement -v
```

期望：PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/avg_loan_amount.py xs_abi/data/metrics/__init__.py \
        semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): avg_loan_amount A composer (dwm_disbursement)"
```

---

## Task 15: 迁移 apply_count + approval_rate + reject_rate → dwm_application

**Files:**
- Modify: `xs_abi/data/metrics/apply_count.py`
- Modify: `xs_abi/data/metrics/approval_rate.py`
- Modify: `xs_abi/data/metrics/reject_rate.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_apply_count_uses_dwm_application_supports_region(db):
    intent = ParsedIntent(metrics=["apply_count"], dimensions=["region"], filters={})
    sql = COMPOSERS["apply_count"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_approval_rate_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["approval_rate"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["approval_rate"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_reject_rate_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["reject_rate"], dimensions=["channel"], filters={})
    sql = COMPOSERS["reject_rate"](intent)
    assert "dwm_application" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "apply_count or approval_rate or reject_rate" -v
```

期望：sql 含 `dwd_loan_apply` 而非 `dwm_application`，断言失败。

- [ ] **Step 3: 改三个 composer**

修改 `xs_abi/data/metrics/apply_count.py`：把 `_SPEC` 改为：

```python
_SPEC = MetricSpec(
    name="apply_count",
    table="dwm_application",
    agg_expr="COUNT(DISTINCT apply_id)",
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "apply_status", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "apply_status", "region", "income_level", "age_bin", "score_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)
```

修改 `xs_abi/data/metrics/approval_rate.py`：把 `_SPEC` 改为：

```python
_SPEC = MetricSpec(
    name="approval_rate",
    table="dwm_application",
    agg_expr=(
        "SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "score_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)
```

修改 `xs_abi/data/metrics/reject_rate.py` 类似（`apply_status='REJECTED'`）：

```python
_SPEC = MetricSpec(
    name="reject_rate",
    table="dwm_application",
    agg_expr=(
        "SUM(CASE WHEN apply_status='REJECTED' THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "score_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)
```

修改 `semantic/models/asset_quality.yml` 中 `apply_count`、`approval_rate`、`reject_rate` 三段，把 datasource 改成 `dwm_application` 并扩 valid_dimensions：

```yaml
  - name: apply_count
    ...
    datasource: dwm_application
    valid_dimensions: [product_type, channel, apply_status, region, income_level, age_bin, score_bin, apply_month]
    version: "1.1"

  - name: approval_rate
    ...
    numerator:
      sql: "SUM(CASE WHEN apply_status = 'APPROVED' THEN 1 ELSE 0 END)"
      datasource: dwm_application
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_application
    valid_dimensions: [product_type, channel, region, income_level, age_bin, score_bin, apply_month]
    version: "1.1"

  - name: reject_rate
    ...
    numerator:
      sql: "SUM(CASE WHEN apply_status = 'REJECTED' THEN 1 ELSE 0 END)"
      datasource: dwm_application
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_application
    valid_dimensions: [product_type, channel, region, income_level, age_bin, score_bin, apply_month]
    version: "1.1"
```

- [ ] **Step 4: 跑测 + verify**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "apply_count or approval_rate or reject_rate" -v
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
```

期望：3 PASS；verify 49/49 OK（值不变，因 dwm_application 行数 == dwd_loan_apply）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/apply_count.py xs_abi/data/metrics/approval_rate.py \
        xs_abi/data/metrics/reject_rate.py semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): apply_count/approval_rate/reject_rate 迁移 dwm_application"
```

---

## Task 16: strategy_hit_rate 升 A

**Files:**
- Create: `xs_abi/data/metrics/strategy_hit_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/credit_application.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_strategy_hit_rate_a_path_uses_dwm_application(db):
    intent = ParsedIntent(metrics=["strategy_hit_rate"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["strategy_hit_rate"](intent)
    assert "dwm_application" in sql
    assert "strategy_decision" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    # ratio ∈ [0, 1]
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_strategy_hit_rate_a_path_uses_dwm_application -v
```

期望：`KeyError: 'strategy_hit_rate'`。

- [ ] **Step 3: 写 composer + 注册 + 改 yml**

新建 `xs_abi/data/metrics/strategy_hit_rate.py`：

```python
"""策略命中率：决策有 strategy_decision 的占比 (升 A 路径)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import APPLY_FILTER_VALUES

_SPEC = MetricSpec(
    name="strategy_hit_rate",
    table="dwm_application",
    agg_expr=(
        "SUM(CASE WHEN strategy_decision IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="apply_date",
    valid_filter_keys=("product_type", "channel", "region", "score_bin"),
    valid_dimensions=("product_type", "channel", "region", "score_bin", "income_level", "age_bin"),
    valid_filter_values=APPLY_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`，import 段加：

```python
from xs_abi.data.metrics.strategy_hit_rate import compose as _strategy_hit_rate
```

COMPOSERS dict 加：

```python
    "strategy_hit_rate": _strategy_hit_rate,
```

修改 `semantic/models/credit_application.yml` 中 `strategy_hit_rate` 段（替换原 ratio 定义）：

```yaml
  - name: strategy_hit_rate
    label: "策略命中率"
    description: "命中具体策略的决策数 / 申请总数"
    synonyms: [策略命中率, 规则命中率, 策略覆盖率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN strategy_decision IS NOT NULL THEN 1 ELSE 0 END)"
      datasource: dwm_application
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_application
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, region, score_bin, income_level, age_bin, apply_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "2.0"
    business_rules:
      - "strategy_decision IS NULL 表示走默认决策（未走策略路径）"
      - "Phase 4f：从 sql_template C 路径升级为 ratio A 路径"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py::test_strategy_hit_rate_a_path_uses_dwm_application -v
```

期望：PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/strategy_hit_rate.py xs_abi/data/metrics/__init__.py \
        semantic/models/credit_application.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): strategy_hit_rate 升 A 路径 (dwm_application)"
```

---

# M4 — 13 个新 metric

## Task 17: disbursement_customer_count + first_disbursement_customer_count

**Files:**
- Create: `xs_abi/data/metrics/disbursement_customer_count.py`
- Create: `xs_abi/data/metrics/first_disbursement_customer_count.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_disbursement_customer_count(db):
    intent = ParsedIntent(metrics=["disbursement_customer_count"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["disbursement_customer_count"](intent)
    assert "COUNT(DISTINCT cust_id)" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_first_disbursement_customer_count_filters_first_loan(db):
    intent = ParsedIntent(metrics=["first_disbursement_customer_count"], dimensions=["channel"], filters={})
    sql = COMPOSERS["first_disbursement_customer_count"](intent)
    assert "is_first_loan" in sql
    assert "dwm_disbursement" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    # 首次客户数 ≤ 总放款客户数
    sql_total = COMPOSERS["disbursement_customer_count"](
        ParsedIntent(metrics=["disbursement_customer_count"], dimensions=["channel"], filters={})
    )
    total_rows = {r[0]: r[1] for r in con.execute(sql_total).fetchall()}
    first_rows = {r[0]: r[1] for r in rows}
    for ch, n in first_rows.items():
        assert n <= total_rows[ch]
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k disbursement_customer_count -v
```

期望：`KeyError`。

- [ ] **Step 3: 写两个 composer + 注册 + yml**

新建 `xs_abi/data/metrics/disbursement_customer_count.py`：

```python
"""放款客户数（去重）：COUNT(DISTINCT cust_id) FROM dwm_disbursement."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="disbursement_customer_count",
    table="dwm_disbursement",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/first_disbursement_customer_count.py`：

```python
"""首次放款客户数：COUNT(DISTINCT cust_id) WHERE is_first_loan=TRUE."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="first_disbursement_customer_count",
    table="dwm_disbursement",
    agg_expr="COUNT(DISTINCT cust_id)",
    default_where=("is_first_loan = TRUE",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`，加 imports + COMPOSERS 条目：

```python
from xs_abi.data.metrics.disbursement_customer_count import compose as _disbursement_customer_count
from xs_abi.data.metrics.first_disbursement_customer_count import compose as _first_disbursement_customer_count
```

```python
    "disbursement_customer_count": _disbursement_customer_count,
    "first_disbursement_customer_count": _first_disbursement_customer_count,
```

修改 `semantic/models/asset_quality.yml`，在 `avg_loan_amount` 后追加：

```yaml
  - name: disbursement_customer_count
    label: "放款客户数"
    description: "当期放款的去重客户数"
    synonyms: [放款人数, 放款客户, 放款用户数]
    type: simple
    sql: "COUNT(DISTINCT cust_id)"
    datasource: dwm_disbursement
    format: number
    precision: 0
    default_filters: []
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, disbursement_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: first_disbursement_customer_count
    label: "首次放款客户数"
    description: "当期首次获得放款的客户数（is_first_loan）"
    synonyms: [新放款客户, 首贷客户, 首次放款用户, 首贷用户数]
    type: simple
    sql: "COUNT(DISTINCT cust_id)"
    datasource: dwm_disbursement
    format: number
    precision: 0
    default_filters:
      - "is_first_loan = TRUE"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k disbursement_customer_count -v
```

期望：2 PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/disbursement_customer_count.py \
        xs_abi/data/metrics/first_disbursement_customer_count.py \
        xs_abi/data/metrics/__init__.py semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): +disbursement_customer_count + first_disbursement_customer_count"
```

---

## Task 18: fpd_d{1,7,30}_count（3 个 simple）

**Files:**
- Create: `xs_abi/data/metrics/fpd_d1_count.py`
- Create: `xs_abi/data/metrics/fpd_d7_count.py`
- Create: `xs_abi/data/metrics/fpd_d30_count.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
@pytest.mark.parametrize("metric,col", [
    ("fpd_d1_count", "first_fpd1_date"),
    ("fpd_d7_count", "first_fpd7_date"),
    ("fpd_d30_count", "first_fpd30_date"),
])
def test_fpd_count_metrics(db, metric, col):
    intent = ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={})
    sql = COMPOSERS[metric](intent)
    assert col in sql
    assert "dwm_fpd" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_fpd_count_subset_relationship_via_composers(db):
    """各产品 D30+ 笔数 ≤ D7+ 笔数 ≤ D1+ 笔数."""
    con = duckdb.connect(str(db), read_only=True)
    counts = {}
    for metric in ("fpd_d1_count", "fpd_d7_count", "fpd_d30_count"):
        sql = COMPOSERS[metric](ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={}))
        rows = con.execute(sql).fetchall()
        counts[metric] = {r[0]: r[1] for r in rows}
    for product in counts["fpd_d1_count"]:
        n1 = counts["fpd_d1_count"].get(product, 0)
        n7 = counts["fpd_d7_count"].get(product, 0)
        n30 = counts["fpd_d30_count"].get(product, 0)
        assert n30 <= n7 <= n1, f"{product} D30+={n30} D7+={n7} D1+={n1}"
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k fpd_d -v
```

期望：`KeyError`。

- [ ] **Step 3: 写 3 个 composer + 注册 + yml**

新建 `xs_abi/data/metrics/fpd_d1_count.py`：

```python
"""D1+ 首逾笔数：COUNT(*) FROM dwm_fpd WHERE first_fpd1_date IS NOT NULL."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d1_count",
    table="dwm_fpd",
    agg_expr="COUNT(*)",
    default_where=("first_fpd1_date IS NOT NULL",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/fpd_d7_count.py`（与上面相同，只改 name + default_where 用 `first_fpd7_date`）：

```python
"""D7+ 首逾笔数：COUNT(*) FROM dwm_fpd WHERE first_fpd7_date IS NOT NULL."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d7_count",
    table="dwm_fpd",
    agg_expr="COUNT(*)",
    default_where=("first_fpd7_date IS NOT NULL",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/fpd_d30_count.py`（同上，`first_fpd30_date`）：

```python
"""D30+ 首逾笔数：COUNT(*) FROM dwm_fpd WHERE first_fpd30_date IS NOT NULL."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d30_count",
    table="dwm_fpd",
    agg_expr="COUNT(*)",
    default_where=("first_fpd30_date IS NOT NULL",),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`，import + COMPOSERS：

```python
from xs_abi.data.metrics.fpd_d1_count import compose as _fpd_d1_count
from xs_abi.data.metrics.fpd_d7_count import compose as _fpd_d7_count
from xs_abi.data.metrics.fpd_d30_count import compose as _fpd_d30_count
```

```python
    "fpd_d1_count": _fpd_d1_count,
    "fpd_d7_count": _fpd_d7_count,
    "fpd_d30_count": _fpd_d30_count,
```

修改 `semantic/models/asset_quality.yml`，加 3 段（在 first_disbursement_customer_count 后）：

```yaml
  - name: fpd_d1_count
    label: "D1+ 首逾笔数"
    description: "首次出现 overdue_days >= 1 的笔数（per loan 唯一）"
    synonyms: [D1首逾笔数, D1首逾, 一日首逾笔数]
    type: simple
    sql: "COUNT(*)"
    datasource: dwm_fpd
    format: number
    precision: 0
    default_filters:
      - "first_fpd1_date IS NOT NULL"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: fpd_d7_count
    label: "D7+ 首逾笔数"
    description: "首次出现 overdue_days >= 7 的笔数（per loan 唯一）"
    synonyms: [D7首逾笔数, 七日首逾]
    type: simple
    sql: "COUNT(*)"
    datasource: dwm_fpd
    format: number
    precision: 0
    default_filters:
      - "first_fpd7_date IS NOT NULL"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: fpd_d30_count
    label: "D30+ 首逾笔数"
    description: "首次出现 overdue_days >= 30 的笔数（per loan 唯一）"
    synonyms: [D30首逾笔数, 30日首逾, M1首逾]
    type: simple
    sql: "COUNT(*)"
    datasource: dwm_fpd
    format: number
    precision: 0
    default_filters:
      - "first_fpd30_date IS NOT NULL"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k fpd_d -v
```

期望：4 PASS（3 参数化 + 1 子集关系）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/fpd_d1_count.py xs_abi/data/metrics/fpd_d7_count.py \
        xs_abi/data/metrics/fpd_d30_count.py xs_abi/data/metrics/__init__.py \
        semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): +fpd_d{1,7,30}_count (D1/D7/D30 首逾笔数)"
```

---

## Task 19: fpd_d{1,7,30}_rate（3 个 ratio）

**Files:**
- Create: `xs_abi/data/metrics/fpd_d1_rate.py`
- Create: `xs_abi/data/metrics/fpd_d7_rate.py`
- Create: `xs_abi/data/metrics/fpd_d30_rate.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
@pytest.mark.parametrize("metric,col", [
    ("fpd_d1_rate", "first_fpd1_date"),
    ("fpd_d7_rate", "first_fpd7_date"),
    ("fpd_d30_rate", "first_fpd30_date"),
])
def test_fpd_rate_metrics_within_zero_one(db, metric, col):
    intent = ParsedIntent(metrics=[metric], dimensions=["product_type"], filters={})
    sql = COMPOSERS[metric](intent)
    assert col in sql
    assert "dwm_fpd" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1, f"{metric} rate={r[-1]}"
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k fpd_d1_rate -v
```

期望：`KeyError`。

- [ ] **Step 3: 写 3 个 ratio composer + 注册 + yml**

新建 `xs_abi/data/metrics/fpd_d1_rate.py`：

```python
"""D1+ 首逾率：first_fpd1_date 非空笔数 / 总笔数."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d1_rate",
    table="dwm_fpd",
    agg_expr=(
        "SUM(CASE WHEN first_fpd1_date IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/fpd_d7_rate.py`（同上，把 1 改 7）：

```python
"""D7+ 首逾率."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d7_rate",
    table="dwm_fpd",
    agg_expr=(
        "SUM(CASE WHEN first_fpd7_date IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/fpd_d30_rate.py`（把 1 改 30）：

```python
"""D30+ 首逾率."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="fpd_d30_rate",
    table="dwm_fpd",
    agg_expr=(
        "SUM(CASE WHEN first_fpd30_date IS NOT NULL THEN 1 ELSE 0 END) * 1.0"
        " / NULLIF(COUNT(*), 0)"
    ),
    default_where=(),
    time_col="disbursement_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`：

```python
from xs_abi.data.metrics.fpd_d1_rate import compose as _fpd_d1_rate
from xs_abi.data.metrics.fpd_d7_rate import compose as _fpd_d7_rate
from xs_abi.data.metrics.fpd_d30_rate import compose as _fpd_d30_rate
```

```python
    "fpd_d1_rate": _fpd_d1_rate,
    "fpd_d7_rate": _fpd_d7_rate,
    "fpd_d30_rate": _fpd_d30_rate,
```

修改 `semantic/models/asset_quality.yml`，加 3 段（在 fpd_d30_count 后）：

```yaml
  - name: fpd_d1_rate
    label: "D1+ 首逾率"
    description: "首次 overdue_days >= 1 的占比"
    synonyms: [D1首逾率, 首日逾期率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN first_fpd1_date IS NOT NULL THEN 1 ELSE 0 END)"
      datasource: dwm_fpd
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_fpd
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: fpd_d7_rate
    label: "D7+ 首逾率"
    description: "首次 overdue_days >= 7 的占比"
    synonyms: [D7首逾率, 七日首逾率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN first_fpd7_date IS NOT NULL THEN 1 ELSE 0 END)"
      datasource: dwm_fpd
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_fpd
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: fpd_d30_rate
    label: "D30+ 首逾率"
    description: "首次 overdue_days >= 30 的占比（M1 首逾率）"
    synonyms: [D30首逾率, M1首逾率, 30日首逾率]
    type: ratio
    numerator:
      sql: "SUM(CASE WHEN first_fpd30_date IS NOT NULL THEN 1 ELSE 0 END)"
      datasource: dwm_fpd
    denominator:
      sql: "COUNT(*)"
      datasource: dwm_fpd
    format: percent
    precision: 4
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, credit_score_bin, disbursement_month]
    valid_grains: [month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k fpd_d -v
```

期望：7 PASS（3 count + 3 rate + 1 子集）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/fpd_d1_rate.py xs_abi/data/metrics/fpd_d7_rate.py \
        xs_abi/data/metrics/fpd_d30_rate.py xs_abi/data/metrics/__init__.py \
        semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): +fpd_d{1,7,30}_rate (D1/D7/D30 首逾率)"
```

---

## Task 20: current_overdue_count + overdue_balance

**Files:**
- Create: `xs_abi/data/metrics/current_overdue_count.py`
- Create: `xs_abi/data/metrics/overdue_balance.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_current_overdue_count_supports_stage(db):
    intent = ParsedIntent(metrics=["current_overdue_count"], dimensions=["overdue_stage_basic"], filters={})
    sql = COMPOSERS["current_overdue_count"](intent)
    assert "dwm_current_overdue" in sql
    assert "is_currently_overdue" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    stages = {r[0] for r in rows}
    assert stages <= {"M1", "M2", "M3", "M3+"}  # M0 被 is_currently_overdue 过滤
    con.close()


def test_overdue_balance(db):
    intent = ParsedIntent(metrics=["overdue_balance"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["overdue_balance"](intent)
    assert "SUM(overdue_balance)" in sql
    assert "dwm_current_overdue" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    for r in rows:
        if r[-1] is not None:
            assert float(r[-1]) >= 0
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "current_overdue_count or overdue_balance" -v
```

期望：`KeyError`。

- [ ] **Step 3: 写 2 个 composer + 注册 + yml**

新建 `xs_abi/data/metrics/current_overdue_count.py`：

```python
"""在逾笔数：COUNT(*) FROM dwm_current_overdue WHERE is_currently_overdue."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="current_overdue_count",
    table="dwm_current_overdue",
    agg_expr="COUNT(*)",
    default_where=("is_currently_overdue = TRUE",),
    time_col="snapshot_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin",
                       "overdue_stage_basic", "overdue_stage_fine"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender",
                      "overdue_stage_basic", "overdue_stage_fine"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/overdue_balance.py`：

```python
"""在逾余额：SUM(overdue_balance) WHERE is_currently_overdue."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="overdue_balance",
    table="dwm_current_overdue",
    agg_expr="SUM(overdue_balance)",
    default_where=("is_currently_overdue = TRUE",),
    time_col="snapshot_date",
    valid_filter_keys=("product_type", "channel", "region", "income_level", "age_bin",
                       "overdue_stage_basic", "overdue_stage_fine"),
    valid_dimensions=("product_type", "channel", "region", "income_level", "age_bin", "gender",
                      "overdue_stage_basic", "overdue_stage_fine"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`：

```python
from xs_abi.data.metrics.current_overdue_count import compose as _current_overdue_count
from xs_abi.data.metrics.overdue_balance import compose as _overdue_balance
```

```python
    "current_overdue_count": _current_overdue_count,
    "overdue_balance": _overdue_balance,
```

修改 `semantic/models/asset_quality.yml`，加 2 段（在 fpd_d30_rate 后）：

```yaml
  - name: current_overdue_count
    label: "在逾笔数"
    description: "当前在逾笔数（snapshot 当日 overdue_days > 0）"
    synonyms: [在逾笔数, 当前逾期笔数, 逾期笔数]
    type: simple
    sql: "COUNT(*)"
    datasource: dwm_current_overdue
    format: number
    precision: 0
    default_filters:
      - "is_currently_overdue = TRUE"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, overdue_stage_basic, overdue_stage_fine]
    valid_grains: [day, month]
    default_grain: day
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: overdue_balance
    label: "在逾余额"
    description: "当前在逾贷款的本金余额合计"
    synonyms: [在逾余额, 逾期余额, 逾期本金]
    type: simple
    sql: "SUM(overdue_balance)"
    datasource: dwm_current_overdue
    format: currency
    precision: 2
    default_filters:
      - "is_currently_overdue = TRUE"
    valid_dimensions: [product_type, channel, region, income_level, age_bin, gender, overdue_stage_basic, overdue_stage_fine]
    valid_grains: [day, month]
    default_grain: day
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "current_overdue_count or overdue_balance" -v
```

期望：2 PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/current_overdue_count.py \
        xs_abi/data/metrics/overdue_balance.py \
        xs_abi/data/metrics/__init__.py semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): +current_overdue_count + overdue_balance (含 5/7 段 stage)"
```

---

## Task 21: credit_grant_amount + credit_grant_count + credit_utilization

**Files:**
- Create: `xs_abi/data/metrics/credit_grant_amount.py`
- Create: `xs_abi/data/metrics/credit_grant_count.py`
- Create: `xs_abi/data/metrics/credit_utilization.py`
- Modify: `xs_abi/data/metrics/__init__.py`
- Modify: `semantic/models/asset_quality.yml`

- [ ] **Step 1: 写失败测试**

加到 `tests/data/metrics/test_phase4f_metrics.py`：

```python
def test_credit_grant_amount(db):
    intent = ParsedIntent(metrics=["credit_grant_amount"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_grant_amount"](intent)
    assert "SUM(credit_limit)" in sql
    assert "dwm_credit_line" in sql
    assert "ACTIVE" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    for r in rows:
        assert float(r[-1]) > 0
    con.close()


def test_credit_grant_count(db):
    intent = ParsedIntent(metrics=["credit_grant_count"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_grant_count"](intent)
    assert "COUNT(*)" in sql
    assert "dwm_credit_line" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    assert len(rows) >= 2
    con.close()


def test_credit_utilization_within_zero_one(db):
    intent = ParsedIntent(metrics=["credit_utilization"], dimensions=["product_type"], filters={})
    sql = COMPOSERS["credit_utilization"](intent)
    assert "SUM(used_amount)" in sql
    assert "SUM(credit_limit)" in sql
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute(sql).fetchall()
    for r in rows:
        if r[-1] is not None:
            assert 0 <= float(r[-1]) <= 1
    con.close()
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "credit_grant or credit_utilization" -v
```

期望：`KeyError`。

- [ ] **Step 3: 写 3 个 composer + 注册 + yml**

新建 `xs_abi/data/metrics/credit_grant_amount.py`：

```python
"""授信总额：SUM(credit_limit) FROM dwm_credit_line WHERE status='ACTIVE'."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="credit_grant_amount",
    table="dwm_credit_line",
    agg_expr="SUM(credit_limit)",
    default_where=("status = 'ACTIVE'",),
    time_col="grant_date",
    valid_filter_keys=("product_type", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/credit_grant_count.py`：

```python
"""授信笔数：COUNT(*) FROM dwm_credit_line WHERE status='ACTIVE'."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="credit_grant_count",
    table="dwm_credit_line",
    agg_expr="COUNT(*)",
    default_where=("status = 'ACTIVE'",),
    time_col="grant_date",
    valid_filter_keys=("product_type", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

新建 `xs_abi/data/metrics/credit_utilization.py`：

```python
"""授信使用率：SUM(used_amount) / SUM(credit_limit)."""
from __future__ import annotations

from xs_abi.agents.state import ParsedIntent
from xs_abi.data.metrics._builder import MetricSpec, build_sql
from xs_abi.data.metrics._values import LOAN_FILTER_VALUES

_SPEC = MetricSpec(
    name="credit_utilization",
    table="dwm_credit_line",
    agg_expr=(
        "SUM(used_amount) * 1.0"
        " / NULLIF(SUM(credit_limit), 0)"
    ),
    default_where=("status = 'ACTIVE'",),
    time_col="grant_date",
    valid_filter_keys=("product_type", "region", "income_level", "age_bin", "credit_score_bin"),
    valid_dimensions=("product_type", "region", "income_level", "age_bin", "gender", "credit_score_bin"),
    valid_filter_values=LOAN_FILTER_VALUES,
)


def compose(intent: ParsedIntent) -> str:
    return build_sql(_SPEC, intent)
```

修改 `xs_abi/data/metrics/__init__.py`：

```python
from xs_abi.data.metrics.credit_grant_amount import compose as _credit_grant_amount
from xs_abi.data.metrics.credit_grant_count import compose as _credit_grant_count
from xs_abi.data.metrics.credit_utilization import compose as _credit_utilization
```

```python
    "credit_grant_amount": _credit_grant_amount,
    "credit_grant_count": _credit_grant_count,
    "credit_utilization": _credit_utilization,
```

修改 `semantic/models/asset_quality.yml`，加 3 段（在 overdue_balance 后）：

```yaml
  - name: credit_grant_amount
    label: "授信总额"
    description: "ACTIVE 状态授信额度合计"
    synonyms: [授信额度, 授信总额, 总授信, 信用额度]
    type: simple
    sql: "SUM(credit_limit)"
    datasource: dwm_credit_line
    format: currency
    precision: 2
    default_filters:
      - "status = 'ACTIVE'"
    valid_dimensions: [product_type, region, income_level, age_bin, gender, credit_score_bin, grant_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: credit_grant_count
    label: "授信笔数"
    description: "ACTIVE 状态授信记录数"
    synonyms: [授信笔数, 授信户数]
    type: simple
    sql: "COUNT(*)"
    datasource: dwm_credit_line
    format: number
    precision: 0
    default_filters:
      - "status = 'ACTIVE'"
    valid_dimensions: [product_type, region, income_level, age_bin, gender, credit_score_bin, grant_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"

  - name: credit_utilization
    label: "授信使用率"
    description: "已使用额度 / 总授信额度（ACTIVE）"
    synonyms: [额度使用率, 授信使用率, 信用利用率, utilization]
    type: ratio
    numerator:
      sql: "SUM(used_amount)"
      datasource: dwm_credit_line
    denominator:
      sql: "SUM(credit_limit)"
      datasource: dwm_credit_line
    format: percent
    precision: 4
    default_filters:
      - "status = 'ACTIVE'"
    valid_dimensions: [product_type, region, income_level, age_bin, gender, credit_score_bin, grant_month]
    valid_grains: [day, month, quarter]
    default_grain: month
    owner: risk_modeling@bank.com
    certified: true
    version: "1.0"
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/data/metrics/test_phase4f_metrics.py -k "credit_grant or credit_utilization" -v
```

期望：3 PASS。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/data/metrics/credit_grant_amount.py \
        xs_abi/data/metrics/credit_grant_count.py \
        xs_abi/data/metrics/credit_utilization.py \
        xs_abi/data/metrics/__init__.py semantic/models/asset_quality.yml \
        tests/data/metrics/test_phase4f_metrics.py
git commit -m "feat(phase4f): +credit_grant_amount/count/utilization (授信表 metric 套)"
```

---

# M5 — Lint 三规则 + planner 识别

## Task 22: Lint 规则 A — dwm datasource 必须登记

**Files:**
- Modify: `xs_abi/cli/commands/semantic_lint.py`
- Create: `tests/test_semantic_lint_dwm.py`

- [ ] **Step 1: 探索现有 lint 入口**

```bash
grep -n "def \|class " /Volumes/Macmini_exp/XS_ABI/xs_abi/cli/commands/semantic_lint.py | head -20
```

记录主入口函数名（典型为 `cmd_lint(args)` 或 `lint(args)`），下面假定是 `lint`。

- [ ] **Step 2: 写失败测试**

新建 `tests/test_semantic_lint_dwm.py`：

```python
"""Phase 4f dwm lint 三规则单测."""
from pathlib import Path

import pytest

from xs_abi.cli.commands.semantic_lint import (
    check_dwm_datasource_registered,
    check_view_file_exists,
    check_dwm_field_consistency,
)
from xs_abi.data.views import load_registry
from xs_abi.semantic.loader import load_domain


REGISTRY = load_registry(Path("semantic/views/_registry.yml"))


@pytest.fixture
def asset_domain():
    return load_domain(Path("semantic/models/asset_quality.yml"))


def test_check_dwm_datasource_registered_passes_for_valid(asset_domain):
    errors = list(check_dwm_datasource_registered(asset_domain, REGISTRY))
    assert errors == [], f"非空错误: {errors}"


def test_check_dwm_datasource_registered_catches_unknown(asset_domain):
    """伪造一个 metric 用未登记的 dwm_xxx datasource → 应报错."""
    class FakeMetric:
        name = "fake"
        datasource = "dwm_nonexistent"
        numerator = None
        type = "simple"
    asset_domain.metrics.append(FakeMetric())
    errors = list(check_dwm_datasource_registered(asset_domain, REGISTRY))
    assert any("dwm_nonexistent" in e for e in errors)
```

- [ ] **Step 3: 跑测看失败**

```bash
pytest tests/test_semantic_lint_dwm.py::test_check_dwm_datasource_registered_passes_for_valid -v
```

期望：`ImportError: cannot import name 'check_dwm_datasource_registered'`。

- [ ] **Step 4: 加 lint 函数**

修改 `xs_abi/cli/commands/semantic_lint.py`，文件顶部加：

```python
from xs_abi.data.views import ViewMeta


def check_dwm_datasource_registered(domain, registry):
    """规则 A：metric.datasource 若以 dwm_ 开头，必须在 _registry.yml 登记."""
    registered = {v.name for v in registry}
    for m in domain.metrics:
        ds_list = []
        if getattr(m, "datasource", None):
            ds_list.append(m.datasource)
        if getattr(m, "numerator", None) and getattr(m.numerator, "datasource", None):
            ds_list.append(m.numerator.datasource)
        if getattr(m, "denominator", None) and getattr(m.denominator, "datasource", None):
            ds_list.append(m.denominator.datasource)
        for ds in ds_list:
            if ds and ds.startswith("dwm_") and ds not in registered:
                yield (
                    f"metric {m.name}: datasource {ds!r} "
                    f"未在 semantic/views/_registry.yml 登记"
                )
```

- [ ] **Step 5: 跑测看通过**

```bash
pytest tests/test_semantic_lint_dwm.py -k check_dwm_datasource_registered -v
```

期望：2 PASS。

- [ ] **Step 6: Commit**

```bash
git add xs_abi/cli/commands/semantic_lint.py tests/test_semantic_lint_dwm.py
git commit -m "feat(phase4f): lint 规则 A — dwm datasource 必须登记"
```

---

## Task 23: Lint 规则 B + C — 字段一致性 + 文件存在

**Files:**
- Modify: `xs_abi/cli/commands/semantic_lint.py`
- Modify: `tests/test_semantic_lint_dwm.py`

- [ ] **Step 1: 写失败测试**

加到 `tests/test_semantic_lint_dwm.py`：

```python
def test_check_view_file_exists_passes(asset_domain):
    errors = list(check_view_file_exists(REGISTRY, Path("semantic/views")))
    assert errors == [], f"非空错误: {errors}"


def test_check_view_file_exists_catches_missing(tmp_path):
    fake = ViewMeta_t = type("VM", (), {"name": "dwm_fake", "source": "dwm_fake.sql"})
    errors = list(check_view_file_exists([fake], tmp_path))
    assert any("dwm_fake.sql" in e for e in errors)


def test_check_dwm_field_consistency_passes(asset_domain):
    errors = list(check_dwm_field_consistency(asset_domain, REGISTRY))
    # 允许通过（YAML 的 metric.sql 用到的列必须在 registry fields 里）
    assert errors == [], f"非空错误: {errors}"
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/test_semantic_lint_dwm.py -k "view_file_exists or field_consistency" -v
```

期望：`ImportError`。

- [ ] **Step 3: 加 2 个 lint 函数**

修改 `xs_abi/cli/commands/semantic_lint.py` 末尾加：

```python
import sqlglot
from sqlglot import exp


def check_view_file_exists(registry, views_dir: Path):
    """规则 C：_registry.yml 中每个 view 的 source .sql 文件必须存在."""
    for v in registry:
        if not (views_dir / v.source).exists():
            yield f"view {v.name}: 文件 {v.source} 不存在"


def _extract_columns_from_sql(sql_expr: str) -> set[str]:
    """从 metric SQL 片段（如 'SUM(credit_limit)' 或 'AVG(disbursement_amount)'）提取列名."""
    if not sql_expr:
        return set()
    try:
        # 包成完整 SELECT 才能 parse
        parsed = sqlglot.parse_one(f"SELECT {sql_expr} AS _x FROM _t", dialect="duckdb")
    except Exception:
        return set()
    return {c.name for c in parsed.find_all(exp.Column) if c.name}


def check_dwm_field_consistency(domain, registry):
    """规则 B：metric.sql 引用的列必须在 _registry.yml 的 fields 里."""
    by_name = {v.name: v for v in registry}
    for m in domain.metrics:
        ds = getattr(m, "datasource", None)
        sql_exprs = [getattr(m, "sql", None)]
        if getattr(m, "numerator", None):
            sql_exprs.append(getattr(m.numerator, "sql", None))
            ds = ds or getattr(m.numerator, "datasource", None)
        if getattr(m, "denominator", None):
            sql_exprs.append(getattr(m.denominator, "sql", None))
        if not ds or not ds.startswith("dwm_") or ds not in by_name:
            continue
        registered_cols = {f.name for f in by_name[ds].fields}
        for expr in sql_exprs:
            if not expr:
                continue
            cols = _extract_columns_from_sql(expr)
            unknown = cols - registered_cols
            if unknown:
                yield (
                    f"metric {m.name}: 引用 {ds} 未登记字段 {sorted(unknown)}"
                )
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/test_semantic_lint_dwm.py -v
```

期望：5 PASS（前 task 2 + 这 task 3）。

- [ ] **Step 5: 串入主 lint 命令**

在 `xs_abi/cli/commands/semantic_lint.py` 主 `lint(args)` 函数（按 Step 1 探索到的真实名）的报错收集段加上对 dwm 的调用。具体改法：

```python
# 假设主入口里有：
errors = []
for domain in domains:
    errors.extend(_run_existing_checks(domain))
# 末尾加：
from pathlib import Path
from xs_abi.data.views import load_registry
registry = load_registry(Path("semantic/views/_registry.yml"))
for domain in domains:
    errors.extend(check_dwm_datasource_registered(domain, registry))
    errors.extend(check_dwm_field_consistency(domain, registry))
errors.extend(check_view_file_exists(registry, Path("semantic/views")))
```

如果文件结构不同，找到 errors 收集点照样追加。

- [ ] **Step 6: 跑 CLI lint 验证**

```bash
xs_abi semantic lint 2>&1 | tail -10
```

期望：`6 域 32 metric, 0 error` 或类似（具体行数视主入口实现而定）。

- [ ] **Step 7: Commit**

```bash
git add xs_abi/cli/commands/semantic_lint.py tests/test_semantic_lint_dwm.py
git commit -m "feat(phase4f): lint 规则 B/C — 字段一致性 + 文件存在"
```

---

## Task 24: planner.j2 加新 metric 识别

**Files:**
- Modify: `xs_abi/agents/prompts/planner.j2`

- [ ] **Step 1: 写失败 NL2SQL golden 测试**

新建 `tests/golden/cases/phase4f.yml`：

```yaml
# Phase 4f NL2SQL golden cases
- query: 看一下放款情况
  expected_metrics: [new_loan_amount, disbursement_customer_count, avg_loan_amount]
  expected_path: A

- query: 各产品 D7 首逾率
  expected_metrics: [fpd_d7_rate]
  expected_dimensions: [product_type]
  expected_path: A

- query: 各产品 D30 首逾率
  expected_metrics: [fpd_d30_rate]
  expected_dimensions: [product_type]
  expected_path: A

- query: 各渠道 D1 首逾笔数
  expected_metrics: [fpd_d1_count]
  expected_dimensions: [channel]
  expected_path: A

- query: 在逾分布按 stage
  expected_metrics: [current_overdue_count]
  expected_dimensions: [overdue_stage_basic]
  expected_path: A

- query: 在逾余额按 7 段细分
  expected_metrics: [overdue_balance]
  expected_dimensions: [overdue_stage_fine]
  expected_path: A

- query: 消费贷客户授信使用率
  expected_metrics: [credit_utilization]
  expected_filters: { product_type: CL }
  expected_path: A

- query: 各产品授信总额
  expected_metrics: [credit_grant_amount]
  expected_dimensions: [product_type]
  expected_path: A

- query: 首逾情况
  expected_metrics: [fpd_d1_rate, fpd_d7_rate, fpd_d30_rate]
  expected_path: A

- query: 授信概览
  expected_metrics: [credit_grant_amount, credit_grant_count, credit_utilization]
  expected_path: A

- query: 各渠道放款客户数
  expected_metrics: [disbursement_customer_count]
  expected_dimensions: [channel]
  expected_path: A

- query: 首贷客户数按月
  expected_metrics: [first_disbursement_customer_count]
  expected_path: A
```

加到 `tests/test_golden_planner.py`（如已存在）或新建 `tests/test_phase4f_planner_golden.py`：

```python
"""Phase 4f planner golden case：跑离线 mock LLM 验证 metric 识别正确."""
from pathlib import Path
import yaml
import pytest

from xs_abi.agents.planner import plan
from xs_abi.llm.mock import MockLLM
from xs_abi.semantic.loader import load_all_domains


CASES = yaml.safe_load(Path("tests/golden/cases/phase4f.yml").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["query"][:30])
def test_phase4f_planner_routes_to_expected_metrics(case):
    domains = load_all_domains(Path("semantic/models"))
    intent = plan(case["query"], domains, MockLLM())
    expected_metrics = set(case["expected_metrics"])
    actual_metrics = set(intent.metrics or [])
    assert expected_metrics <= actual_metrics, (
        f"query={case['query']!r}\n"
        f"expected ⊆ actual: {expected_metrics} ⊆ {actual_metrics}"
    )
```

注：MockLLM 走规则匹配；planner.j2 的语义提示是给真 LLM 看的，但 MockLLM 通常会按关键词匹配 — 实际跑测时若不命中可改 `xs_abi.llm.mock` 增加 mapping，或退化为只校验 planner 在确定性词上能 hit。

- [ ] **Step 2: 跑测看部分失败**

```bash
pytest tests/test_phase4f_planner_golden.py -v 2>&1 | tail -30
```

期望：多个 case fail（planner 不识别新 metric 名）。

- [ ] **Step 3: 改 planner.j2 加示例**

在 `xs_abi/agents/prompts/planner.j2` 现有 metric 示例段后追加 Phase 4f 示例（保持现有规则风格）：

```jinja
## Phase 4f 新增 metric 识别示例

# 放款情况 / 放款概览 / 放款问题 → metric_group disbursement_overview
"放款情况" → metrics=[new_loan_amount, disbursement_customer_count, avg_loan_amount]
"放款概览" → metrics=[new_loan_amount, disbursement_customer_count, avg_loan_amount]

# 首逾相关
"首逾情况" → metrics=[fpd_d1_rate, fpd_d7_rate, fpd_d30_rate]
"首逾率" / "D1 首逾率" / "D1+ 首逾率" / "首日首逾率" → metrics=[fpd_d1_rate]
"D7 首逾率" / "D7+ 首逾率" / "七日首逾率" → metrics=[fpd_d7_rate]
"D30 首逾率" / "D30+ 首逾率" / "30日首逾率" / "M1 首逾率" → metrics=[fpd_d30_rate]
"D1 首逾笔数" → metrics=[fpd_d1_count]
"D7 首逾笔数" → metrics=[fpd_d7_count]
"D30 首逾笔数" → metrics=[fpd_d30_count]

# 在逾相关
"在逾分布" / "在逾分布按 stage" → metrics=[current_overdue_count], dimensions=[overdue_stage_basic]
"在逾余额按 7 段细分" / "在逾余额 fine stage" → metrics=[overdue_balance], dimensions=[overdue_stage_fine]
"在逾笔数" / "当前逾期笔数" → metrics=[current_overdue_count]
"在逾余额" / "逾期余额" → metrics=[overdue_balance]

# 授信相关
"授信概览" / "授信情况" → metrics=[credit_grant_amount, credit_grant_count, credit_utilization]
"授信总额" / "授信额度" → metrics=[credit_grant_amount]
"授信笔数" / "授信户数" → metrics=[credit_grant_count]
"授信使用率" / "额度使用率" / "信用利用率" → metrics=[credit_utilization]

# 客户/人数维度（区分申请客户 / 放款客户）
"放款客户数" / "放款人数" → metrics=[disbursement_customer_count]
"首贷客户数" / "首次放款客户数" / "新放款客户数" → metrics=[first_disbursement_customer_count]
"消费贷客户" → product_type=CL（filter）
```

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/test_phase4f_planner_golden.py -v 2>&1 | tail -20
```

期望：12 case 全 PASS。如有个别 fail，按报错调整 planner.j2 mapping（或在 mock LLM 加关键词）。

- [ ] **Step 5: Commit**

```bash
git add xs_abi/agents/prompts/planner.j2 tests/golden/cases/phase4f.yml \
        tests/test_phase4f_planner_golden.py
git commit -m "feat(phase4f): planner.j2 加 13 个新 metric + 3 个 metric_group 识别"
```

---

# M6 — metric_groups + verify + UAT + docs

## Task 25: metric_groups 增量

**Files:**
- Modify: `semantic/models/asset_quality.yml`
- Modify: `semantic/models/credit_application.yml`

- [ ] **Step 1: 写失败测试**

新建 `tests/test_metric_groups_phase4f.py`：

```python
"""Phase 4f metric_groups 验证：3 个新 group 必须存在."""
from pathlib import Path
from xs_abi.semantic.loader import load_domain


def test_asset_quality_has_phase4f_groups():
    d = load_domain(Path("semantic/models/asset_quality.yml"))
    groups = d.metric_groups or {}
    assert "fpd_overview" in groups
    assert set(groups["fpd_overview"]) == {"fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"}
    assert "credit_overview" in groups
    assert set(groups["credit_overview"]) == {
        "credit_grant_amount", "credit_grant_count", "credit_utilization"
    }
    assert "disbursement_overview" in groups
    assert set(groups["disbursement_overview"]) == {
        "new_loan_amount", "disbursement_customer_count", "avg_loan_amount"
    }
```

- [ ] **Step 2: 跑测看失败**

```bash
pytest tests/test_metric_groups_phase4f.py -v
```

期望：`KeyError: 'fpd_overview'`。

- [ ] **Step 3: 加 metric_groups**

修改 `semantic/models/asset_quality.yml`，找到现有 `metric_groups:` 段（或文件末尾追加）：

```yaml
metric_groups:
  # Phase 4e 已有的省略
  fpd_overview:
    - fpd_d1_rate
    - fpd_d7_rate
    - fpd_d30_rate
  credit_overview:
    - credit_grant_amount
    - credit_grant_count
    - credit_utilization
  disbursement_overview:
    - new_loan_amount
    - disbursement_customer_count
    - avg_loan_amount
```

注意：若 `metric_groups:` 段已有 Phase 4e 内容，把上述 3 个 group 追加到现有 dict（不要替换）。

- [ ] **Step 4: 跑测看通过**

```bash
pytest tests/test_metric_groups_phase4f.py -v
xs_abi semantic lint 2>&1 | tail -3
```

期望：1 PASS；lint OK。

- [ ] **Step 5: Commit**

```bash
git add semantic/models/asset_quality.yml tests/test_metric_groups_phase4f.py
git commit -m "feat(phase4f): metric_groups 增量 fpd/credit/disbursement_overview"
```

---

## Task 26: verify_all_metrics 增量

**Files:**
- Modify: `xs_abi/data/manifest.py`
- Modify: `tests/golden/verify_all_metrics.py`（如有专用清单文件）

- [ ] **Step 1: 探索 verify 入口**

```bash
grep -n "manifest\|expected_value" /Volumes/Macmini_exp/XS_ABI/tests/golden/verify_all_metrics.py | head -10
```

确认 verify 的 metric 清单存放方式（一般是 manifest.py 生成 YAML 入 manifest.yml；verify.py 读 manifest 比对）。

- [ ] **Step 2: 加 manifest 条目**

修改 `xs_abi/data/manifest.py`，在 `con.close()` 之前加段（每个新 metric 至少 1 个切片）：

```python
    # === Phase 4f: dwm 宽表新 metric ===
    # disbursement_customer_count（总数 + 各 product_type）
    for filters in [{}, {"product_type": "CL"}, {"product_type": "AUTO"}]:
        try:
            sql = METRIC_SQL["disbursement_customer_count"](filters)
            val = con.execute(sql).fetchone()[0] or 0
        except Exception:
            continue
        known_values.append({
            "metric": "disbursement_customer_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # fpd_d{1,7,30}_rate（各 1 个切片）
    for vmetric in ("fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate"):
        for filters in [{}, {"product_type": "CL"}]:
            try:
                sql = METRIC_SQL[vmetric](filters)
                val = con.execute(sql).fetchone()[0] or 0.0
            except Exception:
                continue
            known_values.append({
                "metric": vmetric,
                "filters": filters,
                "expected_value": round(float(val), 4),
                "tolerance": 0.01,
            })

    # current_overdue_count（总数 + M1/M2/M3 三段）
    for filters in [{}, {"overdue_stage_basic": "M1"}, {"overdue_stage_basic": "M3"}]:
        try:
            sql = METRIC_SQL["current_overdue_count"](filters)
            val = con.execute(sql).fetchone()[0] or 0
        except Exception:
            continue
        known_values.append({
            "metric": "current_overdue_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # overdue_balance（总数）
    try:
        sql = METRIC_SQL["overdue_balance"]({})
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "overdue_balance",
            "filters": {},
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })
    except Exception:
        pass

    # credit_grant_amount + credit_utilization（总数 + 各 product_type）
    for vmetric in ("credit_grant_amount", "credit_utilization"):
        for filters in [{}, {"product_type": "CC"}, {"product_type": "CL"}, {"product_type": "AUTO"}]:
            try:
                sql = METRIC_SQL[vmetric](filters)
                val = con.execute(sql).fetchone()[0] or 0.0
            except Exception:
                continue
            tolerance = 0.01 if vmetric == "credit_utilization" else 100.0
            precision = 4 if vmetric == "credit_utilization" else 2
            known_values.append({
                "metric": vmetric,
                "filters": filters,
                "expected_value": round(float(val), precision),
                "tolerance": tolerance,
            })

    # avg_loan_amount + first_disbursement_customer_count（4 月）
    for month in ("2025-07", "2025-10", "2026-01", "2026-03"):
        for vmetric in ("avg_loan_amount", "first_disbursement_customer_count"):
            try:
                sql = METRIC_SQL[vmetric]({"month": month})
                val = con.execute(sql).fetchone()[0] or 0.0
            except Exception:
                continue
            tolerance = 100.0 if vmetric == "avg_loan_amount" else 1.0
            known_values.append({
                "metric": vmetric,
                "filters": {"month": month},
                "expected_value": round(float(val), 2),
                "tolerance": tolerance,
            })
```

如果 `METRIC_SQL` 不含新 metric，先确认 metric_sql.py 是否同步加入（可能 metric_sql 是另一个动态 dispatch；按现有 `METRIC_SQL` 注册模式补全）。

- [ ] **Step 3: 重生成 manifest + 跑 verify**

```bash
xs_abi data manifest --output semantic/manifest.yml
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
```

期望：verify entries 49 → 73+；全部 OK。

- [ ] **Step 4: Commit**

```bash
git add xs_abi/data/manifest.py semantic/manifest.yml
git commit -m "test(phase4f): manifest +24 entries (Phase 4f 13 新 metric)"
```

---

## Task 27: README + 顶部进度 4f ✓

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 看现有进度行**

```bash
grep -n "Phase 4\|4d ✓\|4e ✓" /Volumes/Macmini_exp/XS_ABI/README.md | head -5
```

记录现有进度行（典型为 markdown 表头或 emoji 列表）。

- [ ] **Step 2: 改 README**

修改 `README.md` 顶部进度段，把 Phase 4f 标记为 ✓（参照 4d/4e 的写法）：

```markdown
- Phase 4d ✓ Vintage 矩阵
- Phase 4e ✓ Demo 打磨
- Phase 4f ✓ 语义底表库 (dwm wide tables, 6 view + 13 新 metric)
```

并在某处（变更说明段）追加 Phase 4f 概要：

```markdown
**Phase 4f — 语义底表库**：引入 6 张 dwm 宽表（DuckDB View），把 5 个 metric 迁移到宽表 + 升 1 个 A 路径 + 新增 13 个 metric（首逾 D1/7/30 各 2 + 放款人数 2 + 在逾 2 + 授信 3）。语义层从 6 域 19 metric 扩到 6 域 32 metric；A 路径覆盖率从 ~50% → ~95%；lint 增 3 条 dwm 规则；UI 端 KPI bundle 自动命中 fpd/credit/disbursement 三个 metric_group。
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs(phase4f): README 顶部进度 4f ✓ + 概要"
```

---

## Task 28: UAT 端到端验证

**Files:**
- 无新增（手动验证 + 报告）

- [ ] **Step 1: 跑全测**

```bash
pytest tests/ -q 2>&1 | tail -5
python tests/golden/verify_all_metrics.py 2>&1 | tail -3
xs_abi semantic lint 2>&1 | tail -3
```

期望：
- pytest ~380 PASS
- verify ~73/73 OK
- lint 6 域 32 metric, 0 error

- [ ] **Step 2: 启动 demo + 端到端 6 个 query**

```bash
xs_abi demo &
sleep 3
```

打开浏览器 `http://localhost:8080`，依次问：

1. `各产品 D7 首逾率` → 应出 bar，3 个 product_type
2. `首逾情况` → 应出 KPI bundle，3 个 fpd_rate
3. `授信概览` → 应出 KPI bundle，3 个 credit metric
4. `在逾分布按 stage` → 应出 bar，4-5 段 stage
5. `各渠道放款客户数` → 应出 bar，多渠道
6. `消费贷客户授信使用率` → 应出 KPI

每条都应走 A 路径（result 顶部应见"✓ 命中治理指标"绿色徽标）。

- [ ] **Step 3: 截屏 + Commit UAT 报告**

如有 docs 习惯，新建 `docs/uat/2026-05-02-phase4f-uat.md` 简记 6 条 query 的结果（pass/fail）：

```markdown
# Phase 4f UAT — 2026-05-02

| # | Query | A 路径 | 图表 | 备注 |
|---|---|---|---|---|
| 1 | 各产品 D7 首逾率 | ✓ | bar | 3 product |
| 2 | 首逾情况 | ✓ | KPI bundle | 3 fpd_rate |
| 3 | 授信概览 | ✓ | KPI bundle | 3 credit metric |
| 4 | 在逾分布按 stage | ✓ | bar | 4 段 |
| 5 | 各渠道放款客户数 | ✓ | bar | 3 渠道 |
| 6 | 消费贷客户授信使用率 | ✓ | KPI | 单值 |

结论：全部 6 条 A 路径，0 fallback C。
```

```bash
git add docs/uat/2026-05-02-phase4f-uat.md  # 如生成
git commit -m "docs(phase4f): UAT 端到端验证 6 条 query 全 A 路径"
```

或不写 UAT 文档直接报告完工。

---

## 测试统计

预期最终矩阵：
- pytest: 366 → ~390 PASS（+24 来自 phase4f_metrics + views + consistency + lint）
- verify_all_metrics: 49/49 → 73/73 OK
- semantic lint: 6 域 19 metric → 6 域 32 metric, 0 error

## 关键风险点（执行时注意）

1. **dwm_disbursement 行数 == dws DISTINCT loan_id** — 若用 `WHERE stat_date=disbursement_date` 但快照漏了某些 loan_id（理论上不该），test_dwm_consistency 会捕获。
2. **strategy_decision 字段** — `dwd_strategy_decision.decision` vs spec 中 `strategy_decision`：dwm_application.sql 用 `ANY_VALUE(decision) AS strategy_decision` 桥接。verify 时确认 strategy_hit_rate 的 numerator 命中数 > 0。
3. **avg_loan_amount + first_disbursement_customer_count 是新 metric** — verify 的 manifest 条目首次写入会以当前值锁定，后续若改造数 seed 需重生成 manifest。
4. **首逾子集关系不严格** — 如果造数极端情况（cohort 太小），`D30+=0=D7+=0=D1+` 都成立，子集断言不会失败但意义有限。可接受。
5. **ANY_VALUE 在 strategy 多记录时取任意一条** — 若同一 apply_id 有多条 strategy 决策，只取一条；与原 dwd 表逐条统计的 strategy_hit_rate 可能略有出入。spec 中接受这个简化。

---

## Self-Review

**1. Spec coverage：**

| Spec 段 | Plan 覆盖 |
|---|---|
| §1 Background | n/a (motivation) |
| §2 Architecture / DuckDB View | Task 5-12 |
| §3.1 dwd_credit_grant DDL | Task 1 |
| §3.2 generators/credit_grant.py | Task 3 |
| §3.3 6 dwm view | Task 6-11 |
| §3.4 _registry.yml | Task 5（骨架）/ 6-11（增量） |
| §4.1 5 metric 迁移 | Task 13-15 |
| §4.2 strategy_hit_rate 升 A | Task 16 |
| §4.3 13 新 metric | Task 17（2）/ 18（3）/ 19（3）/ 20（2）/ 21（3）= 13 ✓ |
| §4.4 metric_groups | Task 25 |
| §5.1 lint 三规则 | Task 22-23 |
| §5.2 测试矩阵 | Task 1-26（散布全程）|
| §5.3 Acceptance | Task 28 UAT |
| §6 M1-M6 | Task 1-28 (M1=1-4 / M2=5-12 / M3=13-16 / M4=17-21 / M5=22-24 / M6=25-28) |

**2. Placeholder scan：** 无 TBD/TODO；每个 Step 的 code/SQL 都是完整可执行版本（除 Task 23 lint 入口需按现有结构串入 — 已在 Step 5 给具体改法骨架）。

**3. Type consistency：**
- MetricSpec 全程用一致字段名（name / table / agg_expr / default_where / time_col / valid_filter_keys / valid_dimensions / valid_filter_values）。
- ViewMeta dataclass 在 Task 5 定义，Task 6-12 一致使用。
- view 列名（disbursement_amount / strategy_decision / overdue_stage_basic 等）在 spec、view SQL、metric composer、yml、planner.j2、test 全程一致。
- registry yml 字段名（name/source/base_tables/fields）与 ViewMeta 字段一致。

**4. 已知降级：**
- Task 23 lint 入口串入需按现有 `semantic_lint.py` 主函数结构调整（写测时已挂上骨架，实际执行人按现有 errors 收集模式追加即可）。
- Task 24 planner.j2 通过 MockLLM 测试 — 若 mock 是字面量匹配模式，需确认新关键词在 mock dispatch 表（典型 `xs_abi/llm/mock.py`）；执行人可视情况补 mock 关键词或将测试改为对 prompt template 的 grep。

---

## 推荐执行节奏

按 spec §6 的 M1-M6 顺序，单 worker 5.5 工作日；M3 / M4 互不依赖可并行（M2 完成后同时启动），合并 ~4 工作日。

每个 Task 完成后立即 commit；Task 12（M2 收口）和 Task 21（M4 收口）作为重大 checkpoint 跑全测 + verify。
