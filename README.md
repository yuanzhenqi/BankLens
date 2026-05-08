# XS_ABI 银行消金智能问数系统

> **当前进度（2026-05-05）：** Phase 4n 完成（Demo Polish v4 + Agent 体验重构）
>
> Phase 1-4c ✓（语义层 / 前端 / LLM / Validator / 语义库扩充）
> Phase 4d ✓ Vintage 矩阵
> Phase 4e ✓ 演示打磨
> Phase 4f ✓ 语义底表库（6 dwm wide tables + 13 新 metric）
> Phase 4g ✓ 决策域全链路（9 表 + 11 metric + 多模型支持）
> Phase 4h ✓ UI 重排 + 二次筛选 + 收藏（3 件演示型）
> Phase 4i ✓ Multi-month 时间序列默认（同义词→canonical 修复 + planner multi-turn）
> Phase 4j ✓ Demo bug 修 — 多 metric KPI bundle / vintage 跳转 / feed 流多卡
> Phase 4k ✓ KPI 主显+副显 / Y 轴格式化 / 数据标签 toggle / 指标名汉化
> Phase 4l ✓ Sidebar A 路径报表 + dictionary 数据预览 + dwm 字段汉化
> Phase 4m ✓ /settings 配置中心（LLM/显示/feed/收藏 + 测试连接 + 持久化）
> **Phase 4n ✓ Demo polish v4 + agent 重构（chart formatter / dim normalizer / sidebar 合并 / q-table 切换 / agent pipeline 视图 / top sticky search bar）**
> Phase 4o ⏳ Benchmark 30 题 + Golden SQL 库

## Phase 4n 概要 — Demo Polish v4 + Agent 体验重构

### Bug 修复（4 件）
1. **图表 Y 轴显示字面 JS 代码** — NiceGUI 约定 `:` 前缀必须在 key 而不是 value 上（`:formatter`），axis 用 `(value)` / label 用 `(params)` 分别构造
2. **多 metric 不支持按年龄段拆分** — `dimension_normalizer.py` 把 `age_group → age_bin` 等同义词归一化到 canonical（硬编码 alias + semantic synonyms 反查）
3. **左 sidebar 逾期率/首逾率太散** — 自动按命名规则归组：`fpd_d{n}_rate` → 首逾率 [D1+] [D7+] [D30+] chip 单行展示
4. **数据 tab 完全空白** — 根因是 NiceGUI 3.11 升级到 AG-Grid v34，row 在 flex 父容器里不渲染。换成 Quasar `ui.table`（NiceGUI 内置），服务端格式化（`v→¥123.45M / 78.45% / 1,234`），前端 0 JS callback

### Agent 体验重构（用通俗话说）

**之前的问题** — Agent 流程对用户像黑盒：
- 提问后只看到"正在生成..."转圈，不知道做到哪了
- 失败时只写"查询失败 / Validator 拒绝"，不知道哪一步坏了
- 历史对话卡片显示成"历史 #1 / #2"，分不清当时问了什么
- 输入框在左下角小 240px 框里，**新对话不醒目**

**现在的样子** — Agent 6 步可视化 + 对话框前置：

| 状态 | 用户看到 |
|---|---|
| **Loading** | 中区显示『正在分析「在贷余额」』+ 6 步 pipeline，icon 实时变化（✓ 解析意图 245ms / ⟳ 生成 SQL 进行中 / ⏳ 执行查询）|
| **完成** | 右栏 trace 同款 6 步 pipeline，每步 ✓ + 耗时一览，跟 loading 用同一套视觉 |
| **失败** | 失败卡里画整条 pipeline，**✗ 高亮在出错那一步**，点开看具体 error detail |
| **历史卡** | 第一张卡显示原话「在贷余额」，第二张「再看下首逾率」，回看一目了然 |
| **新对话** | 主区顶部 **sticky 大输入框**，永远在视线内，回车 / 点"提问"提交 |

**核心价值**：从"调试日志"变成"AI 思考过程的可视化"，业务领导也看得懂；三个状态（loading / 完成 / 失败）用同一套视觉，不用学两遍。

### 实现要点
- 新增 `agent_pipeline.py` — 6 步 fixed pipeline 渲染共享组件，loading_view / sidebar_right / failure_card 三处复用
- `QueryResult.query` 字段保留原话 — feed 历史卡显示原文
- `top_search_bar.py` — 主区顶部 sticky 大输入框替代左下角小框
- `result_table` 完全切到 Quasar q-table — 服务端格式化，避开 AG-Grid v34 兼容陷阱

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
xs-abi schema lint        # 语义层 lint：43 metric 校验通过
xs-abi data build         # 造数：~1.5s 生成 12MB DuckDB
xs-abi data manifest      # 生成 ground truth manifest（80 个标准答案）
xs-abi data verify        # 回归验证：✓ 全部通过 80/80
xs-abi web --port 8080    # 启动 NiceGUI demo
```

### 运行测试

```bash
pytest                    # 全套 601 mock 测试，秒级
pytest --cov=xs_abi       # 带覆盖率
pytest -m llm_real        # vcr cassette 重放（无网络）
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

造数脚本注入了 4 个可在 SQL 里复现的业务故事；Phase 4c 之后这些故事都能直接用语义指标问出来，不用再手写 SQL：

| 故事 | 实现 | 在数据里怎么看（Phase 4c 后） |
|---|---|---|
| **Vintage 违约率爬坡** | `default_hazard(mob)` = `peak × (1 - exp(-mob/6))` × score × product × channel | 问 "近 12 月 M3+ 趋势" → metric `overdue_rate_m3` granularity=month；或按 MOB 分群仍可走 SQL 探索 |
| **PSI 漂移** | 2025-09 起新渠道导致 age 均值下降 1.6 岁 | 问 "model_v2 PSI 趋势" → metric `model_psi` filter `model_name=model_v2` dim=stat_date |
| **模型衰减** | model_v2 KS 从 2026-01 起 90 天内 0.38 → 0.28 线性衰减 | 问 "model_v2 KS 衰减" → metric `model_ks` dim=stat_date filter `model_name=model_v2` |
| **催收 stage 漏斗** | M1 催回 70%，M2 45%，M3 18% | 问 "催收案件按 stage" → metric `collection_case_count` dim=enter_stage（前端 funnel 图） |

## 业务表清单（12 张）

Phase 4c 起 12 张表全部进语义层（datasource 注册 + 至少 1 个 metric / dimension 引用）：

| 域 | 表 | 行数 | 语义层 |
|---|---|---|---|
| 客户 | dim_customer | 10,000 | ✓ Phase 4c |
| 客户 | dim_customer_tag | 30,000 | ✓ Phase 4c |
| 产品 | dim_product | 3 | ✓ Phase 4c |
| 申请 | dwd_loan_apply | 50,000 | ✓ Phase 1 / 4c |
| 贷款 | dws_loan_daily_snapshot | ~117,000 | ✓ Phase 1 |
| 贷款 | dwd_repayment_record | ~98,000 | ✓ Phase 4c |
| 模型 | dwd_model_score | 50,000 | ✓ Phase 4c |
| 模型 | dwd_strategy_decision | 50,000 | ✓ Phase 1 / 4c |
| 模型 | dwd_feature_value | 150,000 | ✓ Phase 4c |
| 催收 | dwd_collection_case | ~400 | ✓ Phase 4c |
| 催收 | dwd_collection_action | ~1,500 | ✓ Phase 4c |
| 监控 | dws_model_monitor_daily | 1,322 | ✓ Phase 1 / 4c |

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

## Phase 2 前端 (PoC)

启动 NiceGUI 前端：

```bash
xs-abi web                    # 默认 127.0.0.1:8080
xs-abi web --host 0.0.0.0     # 局域网内可访问
xs-abi web --port 8888        # 改端口
```

打开 http://127.0.0.1:8080 看到三栏 BI 风格界面。

### 支持的查询模式（Phase 2 mock）

| 关键词 | 路径 | 图表 |
|---|---|---|
| `M3+` / `消费贷 ... 趋势` | A 路径（治理）| 折线图 |
| `在贷` / `余额` | A 路径（治理）| KPI |
| `通过率` / `审批` | A 路径（治理）| KPI |
| 其他 | C 路径（未治理）| 表格 |

### Phase 2 功能范围

- ✓ 三栏布局：指标树 / 主区 / Agent 轨迹
- ✓ 初始空态 + 推荐 chip
- ✓ A 路径成功结果（数据表 + 图表 + SQL）
- ✓ AG-Grid 数据表 + ECharts 图表 + SQL 高亮
- ✓ 7 步 Agent 折叠时间线
- ✓ E2E 测试（NiceGUI User harness）
- ✗ Clarifier 反问（Phase 3）
- ✗ 失败状态 / 重试可视化（Phase 3）
- ✗ Agent 步骤展开详情（Phase 3）
- ✗ 反馈闭环 / 历史持久化（Phase 5）
- ✗ 真实 LangGraph 编排（Phase 3，目前是 mock）

### 架构层

```
xs_abi/app/
├── main.py              # NiceGUI 入口 + ui.page("/")
├── api.py               # mock query runner（pattern → metric_sql → trace）
├── state.py             # AppState 反应式状态
├── theme.py             # 调色板 + 字体 + 密度
└── components/
    ├── empty_state.py   # 初始空态
    ├── result_table.py  # AG-Grid 包装
    ├── result_chart.py  # ECharts + Viz Picker 规则
    ├── result_sql.py    # SQL 高亮 + 路径徽标
    ├── agent_step.py    # 单 agent 步骤卡
    ├── sidebar_left.py  # 指标树 + 历史 + 输入
    ├── sidebar_right.py # Agent 轨迹时间线
    └── result_view.py   # 主区 Tab 容器
```

## Phase 3 — 真 LLM + LangGraph

### 配置 LLM 与 Embedding

复制 `.env.example` 为 `.env`，填入 OpenAI 兼容协议的 API（DeepSeek / Kimi / OpenAI / Qwen / 内部网关皆可）：

```bash
cp .env.example .env
# 编辑 .env：
#   LLM_BASE_URL=https://api.deepseek.com/v1
#   LLM_API_KEY=sk-xxx
#   LLM_MODEL=deepseek-chat
```

### bge-m3 离线模型（首次启动 ~1.3GB 下载）

Embedding 模型默认 `BAAI/bge-m3`（中文 SOTA），首次启动 sentence-transformers 自动从 HuggingFace 下载到 `~/.cache/huggingface/`。

如内网无法访问 HuggingFace：

```bash
# 在有网机器上预下载
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"
# 把 ~/.cache/huggingface/hub/models--BAAI--bge-m3/ 拷到目标机
```

### 启动

```bash
xs-abi data build    # 生成 mock DuckDB（约 30s）
xs-abi web --port 8080
```

打开 `http://localhost:8080`，输入"今年三月份消费贷的不良率"试一下。前 1 次 query 会等 ~5s（bge-m3 加载到内存），之后 P50 ≤ 5s。

### 测试模式

| 命令 | 用途 |
|---|---|
| `pytest` | 默认全 mock，秒级跑全套 |
| `pytest -m slow` | 真 bge-m3 加载（首次 1.3GB 下载） |
| `pytest -m llm_real` | vcr cassette 重放（需要 `tests/cassettes/`） |
| `VCR_RECORD_MODE=all pytest -m llm_real` | 用真 LLM API 重新录 cassette（要花钱） |

### Phase 3 已实现 / 未实现

✅ Phase 3 范围（"B 标准版"）：
- Planner / Entity Linker / SQL Composer (A 模板/C LLM) / Viz Picker — 4 个真 LLM agent
- LangGraph 状态机 + `astream_events` 流式
- ChromaDB 向量库 + bge-m3 embedding
- A 路径走 YAML 模板（无 LLM，100% 准确）；C 路径 LLM 自由生成

⏳ 留 Phase 4：
- Validator（sqlglot AST + EXPLAIN 4 层校验）/ Refiner（3 轮 retry）/ Critic
- Clarifier 反问 / Value Linker 独立 agent
- Golden SQL 库分层检索 / Benchmark 30 题评测集

详见 [`docs/superpowers/specs/2026-04-25-xs-abi-phase3-llm-design.md`](docs/superpowers/specs/2026-04-25-xs-abi-phase3-llm-design.md)。

## Phase 4a — A 路径扩展（GROUP BY + 时间序列 + 二维交叉）

把 Phase 3 的 SQL Composer A 路径从单一 scalar 升级到支持：

- 单维趋势（按 month / quarter）
- 单维分类拆分（product_type / channel / region）
- 二维交叉（month × dim → multi-line；dim × dim → stacked bar）

不支持的组合自动降级 C 路径（前端"未治理"徽标提示）。

每个 metric 一个 `xs_abi/data/metrics/<name>.py` 模块（~10 LOC）+ 共享 `_build_sql` helper。`xs_abi/data/metric_sql.py` 改成 compat shim，manifest/verify 接口零改动（单一 SOT）。

详见 [`docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-26-phase4a-a-path-extension.md)。

## Phase 4b — C 路径 Validator + Refiner + 前端错误 UX

把 LLM 自由生成的 C 路径 SQL 加沙箱校验闸门：

- **Validator**（仅 C 路径）—— 5 项 sqlglot AST 校验 + DuckDB EXPLAIN dry-run + auto-LIMIT 10000
- **Refiner** —— Validator 失败后单轮 LLM 重写，把错误反馈给 LLM；再失败 → 终止报错
- **前端 error UX** —— `AppState.error_message` + `failure_card` 组件，主区显示故障原因 + 故障 agent 名（替代 Phase 3 之前的静默空态）

A 路径（治理指标）信任 per-metric composer，**不过 Validator**（零延迟）。

详见 [`docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md)。

## Phase 4c — 语义指标库扩充

把现有 12 张表的能力对齐到语义层，新增 12 个 metric（9 进 A 路径 composer + 3 仅 YAML 走 C 路径），4 个新前端图表（pie / funnel / bar_stacked / bignumber）。

- **5 个 YAML 域文件**：asset_quality（扩）+ customer / product / credit_application / collection（新）
- **18 个 metric**（原 6 + 新 12）：
  - 12 个 A 路径 composer：overdue_rate_m3 / overdue_rate_m1 / new_loan_amount / principal_balance / approval_rate / reject_rate / apply_count / customer_count / new_customer_count + collection_case_count + model_ks + model_psi
  - 3 个仅 YAML（C 路径）：avg_loan_amount / strategy_hit_rate / model_auc
- **15+ 个新 dimensions**：含 2 个**派生维度**（age_bin / term_bin）—— 通过 YAML `expression` 字段 + `MetricSpec.dim_expressions` 实现 SQL `CASE WHEN` 转换
- **4 个新前端图表**：pie / funnel / bar_stacked / bignumber + viz_picker 4 条新规则
- **1 个 breaking change**：`model_v2_ks` → `model_ks`（model_name 解耦为 dim），临时双名兼容
- **manifest 总条目**：20 → 43 条 entries（含 7 个新 metric ground truth）
- **48 个测试 PASS**（含 9 套 composer 单测 + 派生 dim + 4 图表 + viz_picker 规则 + manifest verify）

详见 [`docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`](docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md) 与 [UAT 验收](docs/superpowers/notes/2026-04-29-phase4c-semantic-expansion-uat.md)。

## Phase 4d — Vintage 矩阵分析

银行风控看家招牌指标：把贷款按放款月份（cohort）分组，跟踪逾期率随 MOB 累积变化，形成上三角形态的矩阵。

- **3 个新 metric**（A 路径，cumulative ever delinquent 语义）：
  - `vintage_d1plus_rate` — ≥1 dpd
  - `vintage_d7plus_rate` — ≥7 dpd
  - `vintage_d30plus_rate` — ≥30 dpd（业内"M1 vintage"标杆）
- **新图表类型 `heatmap`**：cohort × MOB → 颜色梯度（白→黄→红）
- **客群拆**：4 个维度（channel / product_type / income_level / credit_score_bin），通过 dim_customer JOIN
- **前端切片器 UI**：默认单 segment + Small multiples toggle 并排显示多客群 + heatmap/table 视图 toggle
- **左侧放款金额参考列**：每个 cohort 对齐显示放款体量（识别 cohort 大小避免被噪音 cohort 误导）
- **业务不变量** D1+ ≥ D7+ ≥ D30+：实数据 253/253 cells 通过；早期 MOB 92/111 cells 显著分层（最大 gap 1.72pp）
- **Cumulative ever delinquent SQL**：window function `MAX OVER (PARTITION BY loan_id ORDER BY mob ROWS UNBOUNDED PRECEDING)`，DuckDB 原生支持
- **造数 dpd 中间态**：hazard 命中时 dpd 在 [1,30] 均匀采样，让 D1+/D7+/D30+ 真分层

业务价值：
- 同 cohort 不同 MOB → 看 cohort 的逾期累积速度
- 不同 cohort 同 MOB → 看客群质量漂移
- 不同客群（segmented vintage）→ 看高/低收入、产品类型、渠道之间的 vintage 形态差异
- 多阈值（D1+/D7+/D30+）→ 看早期/中期/严重逾期的占比拆分

详见 [`docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`](docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md) 与 [实施计划](docs/superpowers/plans/2026-04-30-phase4d-vintage.md) 与 [UAT](docs/superpowers/notes/2026-05-01-phase4d-vintage-uat.md)。

## Phase 4e — 演示打磨

3 个并行 sub-project 优化 demo 体验：

### Sub-project 1: 图表触发完善
- **bignumber 默认规则**：单值 metric (1 row × 1 数值列) 默认走 bignumber 替代 kpi（视觉更冲击）
- **bar_stacked 引导**：planner.j2 加 dim×dim 拆分提示（"按 X 和 Y 拆"），提升二维堆叠图触发率
- **空态示例 chip**：主页加 6 个一键查询示例（覆盖 Phase 4c/4d/4e 新能力）

### Sub-project 2: 数据字典页
- **`/dictionary` 独立路由**：树状展示 6 域 19 metric / 30+ dim
- **详情面板**：label / 同义词 / SQL（ratio 分子分母 / cohort sql_template）/ valid_dimensions / business_rules / owner / certified
- **搜索**：按 metric 名/label/同义词任一匹配
- **主页 link 入口**：sidebar_left 顶部"📚 数据字典"

### Sub-project 3: KPI bundle 多 metric 概览
- **Domain.metric_groups schema**：YAML 声明主题分组（如 `lending_overview: [new_loan_amount, principal_balance, avg_loan_amount]`）
- **5 域 7 个 group**：lending_overview / asset_quality_overview / customer_overview / approval_overview / model_overview / collection_overview / vintage_overview
- **Planner 概览识别**：用户问"放款情况 / 客户概览 / 模型情况" 等主题级问句 → LLM 自动展开为多 metric
- **Orchestrator 并行执行**：循环调多 metric composer，bundle list 输出（QueryState.kpi_bundle）
- **前端 KPI grid**：2x2 / 3xN 自适应网格，每 metric 一张 KPI 卡（result_view 检测 kpi_bundle 自动路由，优先级低于 heatmap）

业务价值：
- demo 现场用户问"放款情况" → 同时看到金额、在贷余额、户均，无需追问
- 字典页让客户/投资方一眼看到系统覆盖能力
- bignumber 让单值 KPI 演示视觉冲击更大

详见 [`docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md`](docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md) 与 [实施计划](docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md) 与 [UAT](docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md)。

## 设计与实施文档

- 设计稿：[`docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md`](docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md) — 完整 12 节系统架构（4 层架构 / 9 Agent + Orchestrator / 语义层 / 准确度工程 / 造数 / 沙箱 / 6 周里程碑 / 风险 / 决策摘要）
- Phase 1 实施计划：[`docs/superpowers/plans/2026-04-23-phase1-foundation-data.md`](docs/superpowers/plans/2026-04-23-phase1-foundation-data.md) — 18 任务的 TDD 步骤
- Phase 2 实施计划：[`docs/superpowers/plans/2026-04-25-phase2-frontend.md`](docs/superpowers/plans/2026-04-25-phase2-frontend.md)
- Phase 3 实施计划：[`docs/superpowers/plans/2026-04-25-phase3-llm-langgraph.md`](docs/superpowers/plans/2026-04-25-phase3-llm-langgraph.md)
- Phase 3 UAT 记录：[`docs/superpowers/notes/2026-04-25-phase3-uat.md`](docs/superpowers/notes/2026-04-25-phase3-uat.md)
- Phase 4a 设计稿：[`docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4a-a-path-extension-design.md)
- Phase 4a 实施计划：[`docs/superpowers/plans/2026-04-26-phase4a-a-path-extension.md`](docs/superpowers/plans/2026-04-26-phase4a-a-path-extension.md)
- Phase 4b 设计稿：[`docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md`](docs/superpowers/specs/2026-04-26-xs-abi-phase4b-validator-refiner-design.md)
- Phase 4b 实施计划：[`docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md`](docs/superpowers/plans/2026-04-26-phase4b-validator-refiner.md)
- Phase 4c 设计稿：[`docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`](docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md)
- Phase 4c 实施计划：[`docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md`](docs/superpowers/plans/2026-04-28-phase4c-semantic-expansion.md)
- Phase 4c UAT 记录：[`docs/superpowers/notes/2026-04-29-phase4c-semantic-expansion-uat.md`](docs/superpowers/notes/2026-04-29-phase4c-semantic-expansion-uat.md)
- Phase 4d 设计稿：[`docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md`](docs/superpowers/specs/2026-04-30-xs-abi-phase4d-vintage-design.md)
- Phase 4d 实施计划：[`docs/superpowers/plans/2026-04-30-phase4d-vintage.md`](docs/superpowers/plans/2026-04-30-phase4d-vintage.md)
- Phase 4d UAT 记录：[`docs/superpowers/notes/2026-05-01-phase4d-vintage-uat.md`](docs/superpowers/notes/2026-05-01-phase4d-vintage-uat.md)
- Phase 4e 设计稿：[`docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md`](docs/superpowers/specs/2026-05-01-xs-abi-phase4e-demo-polish-design.md)
- Phase 4e 实施计划：[`docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md`](docs/superpowers/plans/2026-05-01-phase4e-demo-polish.md)
- Phase 4e UAT 记录：[`docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md`](docs/superpowers/notes/2026-05-01-phase4e-demo-polish-uat.md)
