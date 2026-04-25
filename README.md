# XS_ABI 银行消金智能问数系统

> Phase 1 已完成：语义层骨架（4 个 metric）+ DuckDB 造数（12 张表）+ Ground Truth Manifest + 验收脚本.
> 后续 Phase 2 将加入 LLM agent 编排、向量检索、NL2SQL pipeline、NiceGUI 前端.

## 快速开始

### 环境准备

需要 Python 3.11+，外部 macOS 卷上需要 `COPYFILE_DISABLE=1` 解决 AppleDouble 元数据问题（详见下方 macOS 注意事项）。

```bash
# 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 安装项目（外部卷需要 COPYFILE_DISABLE=1）
pip install -e ".[dev]"
```

### 端到端跑一遍

```bash
xs-abi schema lint        # 语义层 lint：4 metric 校验通过
xs-abi data build         # 造数：~1.5s 生成 12MB DuckDB
xs-abi data manifest      # 生成 ground truth manifest（20 个标准答案）
xs-abi data verify        # 回归验证：✓ 全部通过 20/20
```

### 运行测试

```bash
pytest                    # 全套 113 测试
pytest --cov=xs_abi       # 带覆盖率
```

## 项目结构

```
xs_abi/                       # 主包
├── cli.py                    # Typer CLI 入口（schema lint, data build/manifest/verify）
├── semantic/                 # 语义层
│   ├── models.py             # Pydantic 数据模型（Domain/Entity/Metric/Dimension/...）
│   ├── loader.py             # YAML 加载器
│   └── lint.py               # 4 种 lint 规则（同义词/datasource/dimension 引用）
└── data/                     # 数据层
    ├── schema.py             # DuckDB DDL（12 张表）
    ├── config.py             # SeedConfig Pydantic schema
    ├── build.py              # 8 步造数编排
    ├── manifest.py           # Ground truth manifest 生成器
    ├── verify.py             # 回归验证 runner
    ├── metric_sql.py         # 共享 SQL 模板（manifest + verify 共用）
    ├── rules/                # 业务规律模块
    │   ├── hazard.py         # vintage 违约 hazard 模型
    │   ├── drift.py          # PSI 漂移（age/income）
    │   ├── collection.py     # 催收 stage-specific 转移
    │   └── temporal.py       # 季节性（Q4/春节/周末）
    └── generators/           # 10 个数据生成器
        ├── customers.py
        ├── tags.py
        ├── products.py
        ├── applies.py
        ├── scores.py
        ├── decisions.py
        ├── features.py
        ├── loans.py          # 贷款生命周期 + 月快照
        ├── collections.py
        └── monitor.py        # 模型监控日报（KS 衰减）

semantic/                     # 业务层 YAML（git 跟踪，可手编辑）
├── models/asset_quality.yml  # 资产质量域：4 metric (M3+/放款/在贷/通过率)
└── config/seed.yml           # 造数参数（hazard 系数、PSI 漂移、CNY 日期等）

duckdb/xs_abi.duckdb          # build 产物（gitignored）
data/ground_truth/manifest.yml # manifest 产物（gitignored）
docs/superpowers/             # 设计稿与实施 plan
└── specs/2026-04-22-xs-abi-nl2sql-design.md
└── plans/2026-04-23-phase1-foundation-data.md
```

## 已实现的业务故事

造数脚本注入了 4 个可在 SQL 里复现的业务故事：

| 故事 | 实现 | 在数据里怎么看 |
|---|---|---|
| **Vintage 违约率爬坡** | `default_hazard(mob)` = `peak × (1 - exp(-mob/6))` × score × product × channel | `dws_loan_daily_snapshot` 按 disbursement_date 分群，看 M3+ 率随 MOB 变化 |
| **PSI 漂移** | 2025-09 起新渠道导致 age 均值下降 1.6 岁 | `dwd_feature_value` 按 apply_date 月度对比 age 分布 |
| **模型衰减** | model_v2 KS 从 2026-01 起 90 天内 0.38 → 0.28 线性衰减 | `dws_model_monitor_daily` model_v2 KS 时间序列 |
| **催收 stage 漏斗** | M1 催回 70%，M2 45%，M3 18% | `dwd_collection_case` 按 enter_stage 聚合 exit_reason |

## 业务表清单（12 张）

| 域 | 表 | 行数 |
|---|---|---|
| 客户 | dim_customer | 10,000 |
| 客户 | dim_customer_tag | 30,000 |
| 产品 | dim_product | 3 |
| 申请 | dwd_loan_apply | 50,000 |
| 贷款 | dws_loan_daily_snapshot | ~117,000 |
| 贷款 | dwd_repayment_record | ~98,000 |
| 模型 | dwd_model_score | 50,000 |
| 模型 | dwd_strategy_decision | 50,000 |
| 模型 | dwd_feature_value | 150,000 |
| 催收 | dwd_collection_case | ~400 |
| 催收 | dwd_collection_action | ~1,500 |
| 监控 | dws_model_monitor_daily | 1,322 |

## 直接用 SQL 探索数据

```python
import duckdb
con = duckdb.connect('duckdb/xs_abi.duckdb', read_only=True)

# M3+ 逾期率按产品维度（2026-03-31）
con.execute("""
    SELECT product_type,
           SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
           / NULLIF(SUM(principal_balance), 0) AS m3_rate
    FROM dws_loan_daily_snapshot
    WHERE stat_date = '2026-03-31'
      AND loan_status IN ('NORMAL', 'OVERDUE')
    GROUP BY 1
""").fetchdf()

# Vintage 曲线（按放款月分群的 M3+ 率随 MOB 变化）
con.execute("""
    SELECT
      strftime(disbursement_date, '%Y-%m') AS cohort,
      EXTRACT(YEAR FROM AGE(stat_date, disbursement_date)) * 12
        + EXTRACT(MONTH FROM AGE(stat_date, disbursement_date)) AS mob,
      AVG(CASE WHEN overdue_days >= 90 THEN 1.0 ELSE 0.0 END) AS m3_rate
    FROM dws_loan_daily_snapshot
    WHERE loan_status IN ('NORMAL', 'OVERDUE')
    GROUP BY 1, 2
    ORDER BY 1, 2
""").fetchdf()

# model_v2 KS 衰减时间序列
con.execute("""
    SELECT stat_date, ks
    FROM dws_model_monitor_daily
    WHERE model_name = 'model_v2'
    ORDER BY stat_date
""").fetchdf()
```

## 调整 demo 故事

所有"业务规律"参数都在 `semantic/config/seed.yml` 里，改完直接 `xs-abi data build` 重新生成：

```yaml
default_hazard:
  peak_level: 0.004              # ↑ 这个数字 ×2 → 整体违约率 ×2
  score_bin_multipliers: [...]
  product_multipliers: {...}
  channel_multipliers: {...}

psi_drift_events:
  - variable: age
    event_date: "2025-09-01"     # 漂移事件起点
    magnitude: 0.2

model_decay:
  - model: model_v2
    ks_start: 0.38               # 衰减前
    ks_end: 0.28                 # 衰减后
    duration_days: 90
```

## macOS 外部卷注意事项

如果项目在 `/Volumes/...` 等外置卷上（非 APFS native），pip install 可能因 AppleDouble 元数据失败：

```bash
# 安装时加 COPYFILE_DISABLE=1
COPYFILE_DISABLE=1 pip install -e ".[dev]"
```

`.gitignore` 已包含 `._*` 过滤；语义层 loader 也会主动跳过 `._*` 文件。

## 设计与实施文档

- 设计稿：[`docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md`](docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md) — 完整 12 节系统架构（4 层架构 / 9 Agent + Orchestrator / 语义层 / 准确度工程 / 造数 / 沙箱 / 6 周里程碑 / 风险 / 决策摘要）
- Phase 1 实施计划：[`docs/superpowers/plans/2026-04-23-phase1-foundation-data.md`](docs/superpowers/plans/2026-04-23-phase1-foundation-data.md) — 18 任务的 TDD 步骤
