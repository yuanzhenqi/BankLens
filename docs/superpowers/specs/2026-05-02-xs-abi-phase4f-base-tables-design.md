# Phase 4f Design — 语义底表库（dwm wide tables）

**Date**: 2026-05-02
**Status**: Draft
**Owner**: yzq
**Branch**: `phase4f-base-tables`
**Estimate**: 5.5 工作日

---

## 1. Background & Motivation

### 1.1 现状问题

Phase 4a-4e 完成后，A 路径 composer 直接打到 dws/dwd 原始表（`dws_loan_daily_snapshot` / `dwd_loan_application` / 等），常见问题：

1. **维度受限** — `dws_loan_daily_snapshot` 没有 `product_type` / `channel` / `region` 列，A composer 在维度组合超出 `valid_dimensions` 时抛 `UnsupportedDimensions`，被迫走 C 路径。Phase 4e 已加 A→C 自动 fallback，但 C 路径准确率低于 A，且 C 是 LLM 调用 → 慢。
2. **重复 JOIN** — 每个 metric 自己 JOIN customer/product，重复定义、易漂移（一个 metric 写错 JOIN 后续没人发现）。
3. **业务表缺失** — 没有"授信表"/"首逾表"/"在逾表"的物化结构，常见业务问题（"额度使用率"/"D7 首逾率"/"在逾分布"）只能临时拼 SQL，治理外。

### 1.2 目标

引入 **dwm 宽表层**（DuckDB View 形式），把 6 个核心业务实体物化成"自带维度的宽表"：

- `dwm_disbursement` — 放款宽表（10K 行）
- `dwm_application` — 申请宽表（50K 行）
- `dwm_repayment` — 还款宽表（98K 行）
- `dwm_fpd` — 首逾宽表（per loan，~10K 行，含 D1/D7/D30 三阈值）
- `dwm_current_overdue` — 在逾宽表（per loan，~10K 行，含 5/7 段 stage）
- `dwm_credit_line` — 授信宽表（~15K 行，新增 `dwd_credit_grant` 原表）

收益：
- A 路径覆盖率 ~50% → ~95%。具体：
  - `各产品 D7 首逾率` → 命中新 `fpd_d7_rate`（A）
  - `授信使用率` → 命中新 `credit_utilization`（A）
  - `各渠道放款金额` → `new_loan_amount` 迁移到 `dwm_disbursement` 后 `channel` 维度可用（A，原本 fallback C）
- metric SQL 简化（不再 JOIN，直接 `FROM dwm_xxx`）
- 业务语义清晰（"放款宽表/首逾宽表"对业务方直白可懂）

---

## 2. Architecture

### 2.1 选型

| 候选 | 选定 | 理由 |
|---|---|---|
| 物化表（CTAS） | ✗ | seed 阶段 IO 重，且 dwm 行数与原表强一致，物化无收益 |
| **DuckDB View** | ✓ | 零存储成本，CREATE OR REPLACE 幂等；DuckDB View 在查询时自动 inline，性能等同物化 |
| dbt 工程化 | ✗ | 引入新依赖；项目规模不需要 |

### 2.2 文件组织

```
semantic/views/
├── _registry.yml                # view 元数据索引（用于 lint）
├── dwm_disbursement.sql         # 放款宽表
├── dwm_application.sql          # 申请宽表
├── dwm_repayment.sql            # 还款宽表
├── dwm_fpd.sql                  # 首逾宽表
├── dwm_current_overdue.sql      # 在逾宽表
└── dwm_credit_line.sql          # 授信宽表
```

```
xs_abi/data/
├── views.py                     # view loader（读 .sql + CREATE OR REPLACE VIEW）
├── generators/credit_grant.py   # 授信原表造数器（新增）
├── schema.py                    # +dwd_credit_grant 表
└── build.py                     # 末尾追加 generate_credit_grant + create_dwm_views
```

### 2.3 加载顺序

```
seed → schema.create_tables → generate_customers/products/loans/applications/...
     → generate_credit_grant       # 新增
     → create_dwm_views (按 _registry.yml 顺序，dwm_repayment 嵌套依赖 dwm_disbursement)
```

---

## 3. Data Layer

### 3.1 新增原表 `dwd_credit_grant`

```sql
CREATE TABLE dwd_credit_grant (
    grant_id      VARCHAR PRIMARY KEY,
    cust_id       VARCHAR NOT NULL,
    product_type  VARCHAR NOT NULL,   -- CC / CL / AUTO
    credit_limit  DECIMAL(18,2) NOT NULL,
    used_amount   DECIMAL(18,2) DEFAULT 0,
    grant_date    DATE NOT NULL,
    expire_date   DATE,
    status        VARCHAR NOT NULL    -- ACTIVE / EXPIRED / FROZEN
);
```

### 3.2 造数器 `xs_abi/data/generators/credit_grant.py`

关键逻辑（约 80 LOC）：

```python
def generate_credit_grant(con, cfg, customers, loans):
    """每个 (cust_id, product_type) 组合按概率生成一条 credit_grant 记录。

    used_amount 派生自 loans 表 NORMAL/OVERDUE 状态笔的 principal_balance 之和。
    """
    grant_probs = cfg.grant_probabilities  # CC: 0.7, CL: 0.5, AUTO: 0.3
    score_mult = cfg.score_multiplier      # 信用分越高 limit 越高 (1.6 → 0.6)
    status_dist = cfg.status_distribution  # ACTIVE 0.95 / EXPIRED 0.04 / FROZEN 0.01

    used_idx = (
        loans[loans["loan_status"].isin(["NORMAL", "OVERDUE"])]
        .groupby(["cust_id", "product_type"])["principal_balance"]
        .sum().to_dict()
    )

    rows = []
    rng = np.random.default_rng(cfg.random_seed)
    for cust in customers.itertuples():
        for product in ("CC", "CL", "AUTO"):
            if rng.random() > grant_probs[product]:
                continue
            base = cfg.base_limits[cust.income_level][product]
            mult = score_mult[cust.credit_score_bin]
            credit_limit = base * mult
            used = used_idx.get((cust.cust_id, product), 0)
            status = rng.choice(["ACTIVE", "EXPIRED", "FROZEN"], p=[0.95, 0.04, 0.01])
            rows.append({
                "grant_id": f"GRT_{cust.cust_id}_{product}",
                "cust_id": cust.cust_id,
                "product_type": product,
                "credit_limit": credit_limit,
                "used_amount": used,
                "grant_date": cust.first_loan_date or cfg.epoch_date,
                "expire_date": cust.first_loan_date + timedelta(days=730),
                "status": status,
            })
    df = pd.DataFrame(rows)
    con.register("credit_grant_temp", df)
    con.execute("INSERT INTO dwd_credit_grant SELECT * FROM credit_grant_temp")
```

**预期行数**：~10K 客户 × 平均 1.5 产品 ≈ **15K 行**。

### 3.3 6 张 dwm view 字段表

#### `dwm_disbursement`（19 cols, ~10K 行）

```
loan_id, cust_id, disbursement_date, disbursement_amount, disbursement_month, disbursement_quarter,
loan_status, term_months, interest_rate,
product_type, product_name,                        -- from dim_product
channel, age_bin, gender, region, income_level, credit_score_bin,  -- from dim_customer
is_first_loan                                      -- 派生：window first_value(loan_id) by cust_id
```

来源：`dws_loan_daily_snapshot WHERE stat_date=disbursement_date` + `dim_customer` + `dim_product`

#### `dwm_application`（21 cols, 50K 行）

```
apply_id, cust_id, apply_date, apply_month, apply_amount, apply_status,
strategy_decision, latest_score, score_bin,        -- from latest dws_strategy_decision
product_type, channel,                             -- from application
age_bin, gender, region, income_level, credit_score_bin,
purpose, employment_status,                        -- from dim_customer
is_first_apply                                     -- 派生
```

#### `dwm_repayment`（17 cols, 98K 行）

```
repay_id, loan_id, cust_id, repay_date, repay_amount, repay_month,
disbursement_date, disbursement_amount,            -- from dwm_disbursement (nested)
days_since_disbursement, mob,
product_type, channel, age_bin, gender, region, income_level
```

注：嵌套引用 `dwm_disbursement`（DuckDB view 链允许）。

#### `dwm_fpd`（21 cols, ~10K 行）— per loan，3 阈值

```
loan_id, cust_id, disbursement_date, disbursement_month,
first_fpd1_date, first_fpd7_date, first_fpd30_date,
mob_at_fpd1, mob_at_fpd7, mob_at_fpd30,
product_type, channel, age_bin, gender, region, income_level, credit_score_bin
```

核心 SQL：

```sql
WITH fpd_dates AS (
    SELECT
        loan_id,
        cust_id,
        ANY_VALUE(disbursement_date) AS disbursement_date,
        MIN(CASE WHEN overdue_days >= 1  THEN stat_date END) AS first_fpd1_date,
        MIN(CASE WHEN overdue_days >= 7  THEN stat_date END) AS first_fpd7_date,
        MIN(CASE WHEN overdue_days >= 30 THEN stat_date END) AS first_fpd30_date
    FROM dws_loan_daily_snapshot
    GROUP BY loan_id, cust_id
)
SELECT
    f.loan_id,
    f.cust_id,
    f.disbursement_date,
    strftime(f.disbursement_date, '%Y-%m')              AS disbursement_month,
    f.first_fpd1_date, f.first_fpd7_date, f.first_fpd30_date,
    date_diff('month', f.disbursement_date, f.first_fpd1_date)  AS mob_at_fpd1,
    date_diff('month', f.disbursement_date, f.first_fpd7_date)  AS mob_at_fpd7,
    date_diff('month', f.disbursement_date, f.first_fpd30_date) AS mob_at_fpd30,
    p.product_type, l.channel,
    c.age_bin, c.gender, c.region, c.income_level, c.credit_score_bin
FROM fpd_dates f
JOIN dwd_loan      l USING (loan_id)
JOIN dim_customer  c USING (cust_id)
JOIN dim_product   p USING (product_type)
```

#### `dwm_current_overdue`（15 cols, ~10K 行）— 双 stage

```
loan_id, cust_id, snapshot_date,
is_currently_overdue, overdue_days, overdue_balance, principal_balance,
overdue_stage_basic,    -- M0 / M1 / M2 / M3 / M3+
overdue_stage_fine,     -- M0 / M1 / M2 / M3 / M4 / M5 / M6+
product_type, channel, age_bin, gender, region, income_level
```

stage 派生（CASE WHEN）：

```sql
CASE
  WHEN overdue_days = 0       THEN 'M0'
  WHEN overdue_days <= 30     THEN 'M1'
  WHEN overdue_days <= 60     THEN 'M2'
  WHEN overdue_days <= 90     THEN 'M3'
  ELSE 'M3+'
END AS overdue_stage_basic,

CASE
  WHEN overdue_days = 0       THEN 'M0'
  WHEN overdue_days <= 30     THEN 'M1'
  WHEN overdue_days <= 60     THEN 'M2'
  WHEN overdue_days <= 90     THEN 'M3'
  WHEN overdue_days <= 120    THEN 'M4'
  WHEN overdue_days <= 150    THEN 'M5'
  ELSE 'M6+'
END AS overdue_stage_fine
```

UI 切换 5/7 段：planner 识别"5 段/7 段/细分"映射到对应 dimension。

#### `dwm_credit_line`（17 cols, ~15K 行）

```
grant_id, cust_id, product_type, credit_limit, used_amount, available_amount,
utilization_rate,         -- 派生 used / limit
grant_date, expire_date, status, grant_month,
age_bin, gender, region, income_level, credit_score_bin, employment_status
```

### 3.4 `_registry.yml`（lint 索引）

```yaml
- name: dwm_disbursement
  source: dwm_disbursement.sql
  base_tables: [dws_loan_daily_snapshot, dim_customer, dim_product]
  fields:
    - {name: loan_id, type: string}
    - {name: cust_id, type: string}
    - {name: disbursement_amount, type: decimal}
    - {name: disbursement_date, type: date}
    - {name: disbursement_month, type: string}
    - {name: product_type, type: string}
    - {name: channel, type: string}
    - {name: region, type: string}
    - {name: age_bin, type: string}
    - {name: gender, type: string}
    - {name: income_level, type: string}
    - {name: credit_score_bin, type: string}
    - {name: is_first_loan, type: boolean}
    # ... 共 19 字段
- name: dwm_application
  ...
- name: dwm_repayment
  base_tables: [dwd_loan_repayment, dwm_disbursement, dim_customer]
  ...
- name: dwm_fpd
  ...
- name: dwm_current_overdue
  ...
- name: dwm_credit_line
  base_tables: [dwd_credit_grant, dim_customer]
  ...
```

---

## 4. Metric Layer

### 4.1 迁移类（5 个 simple A）— 改 datasource

| metric | 旧 datasource | 新 datasource | 关键变化 |
|---|---|---|---|
| `new_loan_amount` | `dws_loan_daily_snapshot` | `dwm_disbursement` | 去掉 `WHERE stat_date=disbursement_date`，直接 SUM |
| `avg_loan_amount` | 同上 | `dwm_disbursement` | AVG(disbursement_amount) |
| `apply_count` | `dwd_loan_application` | `dwm_application` | COUNT(DISTINCT apply_id) |
| `approval_rate` | `dwd_loan_application` | `dwm_application` | ratio APPROVE/total |
| `reject_rate` | `dwd_loan_application` | `dwm_application` | ratio REJECT/total |

**收益**：之前 A composer 不支持 product_type/channel 维度（不在 dws schema），现在宽表自带 14 个维度列 → 用户问"消费贷客户画像"不再 fallback C。

### 4.2 升 A 类（1 个）

#### `strategy_hit_rate`（C → A）

旧：sql_template C 路径（拼策略 ID 占位）
新：
- type: `ratio`
- numerator: `SUM(CASE WHEN strategy_decision='APPROVE' THEN 1 ELSE 0 END) FROM dwm_application`
- denominator: `COUNT(*) FROM dwm_application WHERE strategy_decision IS NOT NULL`
- valid_dimensions: `[product_type, channel, region, score_bin, apply_month]`

### 4.3 新增类（13 个）

#### A. 放款人数维度（dwm_disbursement）

**`disbursement_customer_count`** — 放款客户数（去重）
- type: simple, sql: `COUNT(DISTINCT cust_id) FROM dwm_disbursement {where}`
- valid_dimensions: 全 14 个

**`first_disbursement_customer_count`** — 首次放款客户数
- type: simple, sql: `COUNT(DISTINCT cust_id) FROM dwm_disbursement WHERE is_first_loan = TRUE {where}`

#### B. 首逾相关（dwm_fpd）— 三阈值

**`fpd_d1_count` / `fpd_d7_count` / `fpd_d30_count`** — 首逾笔数
- sql: `COUNT(*) FROM dwm_fpd WHERE first_fpd{N}_date IS NOT NULL {where}`

**`fpd_d1_rate` / `fpd_d7_rate` / `fpd_d30_rate`** — 首逾率（ratio）
- numerator: `SUM(CASE WHEN first_fpd{N}_date IS NOT NULL THEN 1 ELSE 0 END)`
- denominator: `COUNT(*)` from `dwm_fpd`
- valid_dimensions: `[product_type, channel, region, age_bin, income_level, credit_score_bin, disbursement_month]`

→ B 类共 **6 个 metric**

#### C. 在逾相关（dwm_current_overdue）

**`current_overdue_count`** — 在逾笔数
- sql: `COUNT(*) FROM dwm_current_overdue WHERE is_currently_overdue = TRUE {where}`
- valid_dimensions 含 `overdue_stage_basic` / `overdue_stage_fine`

**`overdue_balance`** — 在逾余额
- sql: `SUM(overdue_balance) FROM dwm_current_overdue WHERE is_currently_overdue = TRUE {where}`

#### D. 授信相关（dwm_credit_line）

**`credit_grant_amount`** — 授信总额
- sql: `SUM(credit_limit) FROM dwm_credit_line WHERE status='ACTIVE' {where}`

**`credit_grant_count`** — 授信笔数
- sql: `COUNT(*) FROM dwm_credit_line WHERE status='ACTIVE' {where}`

**`credit_utilization`** — 额度使用率（ratio）
- numerator: `SUM(used_amount) FROM dwm_credit_line WHERE status='ACTIVE'`
- denominator: `SUM(credit_limit) FROM dwm_credit_line WHERE status='ACTIVE'`

### 4.4 metric_groups 增量

```yaml
metric_groups:
  fpd_overview: [fpd_d1_rate, fpd_d7_rate, fpd_d30_rate]
  credit_overview: [credit_grant_amount, credit_grant_count, credit_utilization]
  disbursement_overview: [new_loan_amount, disbursement_customer_count, avg_loan_amount]
```

→ 用户问"首逾情况/授信情况/放款情况"自动命中 KPI bundle。

### 4.5 总账

| 类型 | 数量 |
|---|---|
| 迁移（datasource 改宽表） | 5 |
| 升 A | 1 |
| 新增 | 13（放款 2 + 首逾 6 + 在逾 2 + 授信 3） |
| **合计** | **19 个 metric 受影响** |

semantic 总规模：6 域 19 metric → 6 域 32 metric。

---

## 5. Lint & Test Strategy

### 5.1 Lint 三规则

#### 规则 A — 宽表 datasource 必须在 `_registry.yml` 登记
```python
def check_dwm_datasource_registered(domain, registry):
    for m in domain.metrics:
        ds = m.datasource or (m.numerator and m.numerator.datasource)
        if ds and ds.startswith("dwm_") and ds not in registry:
            yield f"metric {m.name}: datasource {ds} 未在 _registry.yml 登记"
```

#### 规则 B — 宽表字段引用一致性
用 sqlglot 解析 metric.sql 提取列名，对比 `_registry.yml` fields。

```python
def check_dwm_field_consistency(domain, registry):
    for m in domain.metrics:
        ds = m.datasource or ...
        if not ds.startswith("dwm_"): continue
        cols_in_sql = extract_columns(m.sql, sqlglot)
        cols_in_registry = {f.name for f in registry[ds].fields}
        unknown = cols_in_sql - cols_in_registry
        if unknown:
            yield f"metric {m.name}: 引用未登记字段 {unknown}"
```

#### 规则 C — view 文件必须存在
```python
def check_view_file_exists(registry, views_dir):
    for v in registry:
        if not (views_dir / v.source).exists():
            yield f"view {v.name}: 文件 {v.source} 不存在"
```

### 5.2 Test 矩阵

| 层 | 文件 | 内容 |
|---|---|---|
| View 创建 | `tests/data/test_views.py` | 6 张 view 在干净 db 上 CREATE 成功，行数非零 |
| View 字段断言 | `tests/data/test_views_schema.py` | 每张 view 字段集合 ⊇ 关键字段集 |
| Consistency | `tests/data/test_dwm_consistency.py` | dwm 行数 == 原表 DISTINCT id 数；D30+ ≤ D7+ ≤ D1+ |
| Metric A composer | `tests/data/metrics/test_*.py` | 12 个新 metric 各 1 条单测 |
| Metric verify 集成 | `tests/golden/verify_all_metrics.py` | 49 → 73（+24 = 12 metric × 平均 2 维度） |
| NL2SQL Golden | `tests/golden/cases/phase4f.yml` | 12 条 NL2SQL case + 3 条 metric_group case |

### 5.3 Acceptance

- `pytest -q`: 366 → ~380 PASS
- `python tests/golden/verify_all_metrics.py`: 49/49 → 73/73 PASS
- `xs_abi semantic lint`: 6 域 31 metric, 0 error
- 用户问"消费贷客户画像 / 各产品 D7 首逾率 / 在逾分布按 stage / 授信使用率" → 全部走 A 路径

---

## 6. Task Breakdown (M1-M6)

| M | 内容 | 工时 | 关键改动 |
|---|---|---|---|
| **M1** | 造数 + dwd_credit_grant | 0.5d | schema.py +表；config.py +CreditGrantConfig；generators/credit_grant.py 新建；build.py 接入；seed.yml +block |
| **M2** | 6 view 落地 + lint 集成 | 1.0d | semantic/views/*.sql ×6；_registry.yml；data/views.py loader；test_views.py + test_views_schema.py + test_dwm_consistency.py |
| **M3** | 5 metric 迁移 + strategy_hit_rate 升 A | 1.0d | data/metrics/*.py 改 datasource；asset_quality.yml + credit_application.yml；strategy_hit_rate 重写 |
| **M4** | 13 新 metric | 2.0d | data/metrics/ +13 文件；asset_quality.yml +13 metric；manifest.py +13；planner.j2 加识别 |
| **M5** | Lint 三规则 + UI 切换提示 | 0.5d | semantic_lint.py +3 规则；planner.j2 加首逾/在逾/授信 mapping |
| **M6** | metric_groups + UAT + docs | 0.5d | asset_quality.yml +3 group；phase4f.yml golden +3；README 进度条 4f ✓ |
| **合计** | | **5.5d** | |

### 依赖关系

- M1 → M2（view 依赖 dwd_credit_grant 表）
- M2 → M3, M2 → M4（metric 依赖 view 存在）
- M3, M4 互不依赖，可并行
- M3+M4 → M5（lint 规则需 metric 已落 yml）
- M5 → M6（UAT 需 lint 通过）

并行执行时 M3+M4 合计 ~2 天，全程合 5.5 天。

---

## 7. Out of Scope

- **dbt 工程化** — 项目规模不需要，DuckDB View 足够。
- **物化为表** — 性能与 view 持平，IO 翻倍，无收益。
- **dwm_strategy_decision** — Phase 4f 暂不做，下个 phase 视需求加。
- **dwm 历史快照** — 单笔授信/首逾不存历史，本期只取最新状态。

---

## 8. Open Questions（无）

所有设计决策已在 brainstorm 阶段确认。

---

## 9. References

- 上一期 spec: `2026-05-01-xs-abi-phase4e-demo-polish-design.md`
- A 路径 composer 模式: `2026-04-26-xs-abi-phase4a-a-path-extension-design.md`
- semantic schema: `xs_abi/semantic/models.py`
- 现有 metric composer: `xs_abi/data/metrics/_builder.py`
