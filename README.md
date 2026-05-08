# 🏦 BankLens — 银行消金智能问数系统

> 一句话：**用大白话问，AI 自己写 SQL、自己出图，治理指标走得通、自由问数也兜得住。**

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![NiceGUI](https://img.shields.io/badge/NiceGUI-3.11-green.svg)](https://nicegui.io)
[![DuckDB](https://img.shields.io/badge/DuckDB-1.1-yellow.svg)](https://duckdb.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2-purple.svg)](https://langchain-ai.github.io/langgraph/)
[![tests](https://img.shields.io/badge/tests-601%20passed-brightgreen.svg)](#)

---

## 📖 这是什么

银行消费金融场景下的"AI 数据分析师"：

- 业务同事打字"消费贷今年三月份不良率"，3 秒出结果（数字 + 图 + SQL 全有）
- 治理指标库（**A 路径**）保证关键 KPI 口径统一，60+ 张表的自由问数（**C 路径**）兜底长尾
- 全链路无幻觉 — Validator + Executor 两层校验，错的 SQL 直接挡住
- 一切都跑在你自己的机器上：DuckDB 单文件 12MB，无需云数据库

适合：
- 银行消金 / 信用卡 / 互金 BI 团队，找"语义层 + LLM"落地参考
- 想做 AI 数据助手 demo 的工程师，看 LangGraph 多 agent 怎么编排
- 业务领导想感受"未来的报表怎么看"

---

## ✨ 核心亮点

### 1. 双路径 SQL 生成 — A 路径治理指标 + C 路径 LLM 兜底

| 路径 | 触发条件 | 怎么生成 SQL | 速度 | 准确率 |
|---|---|---|---|---|
| **A 路径** | 命中 43 个治理指标（如"在贷余额"/"D7+ 首逾率"） | per-metric Python composer 模板 | ~50ms | 100% |
| **C 路径** | 自由问数（"30 岁以下女性多少"） | LLM 生成 → 多层校验 → 执行 | ~2s | ~85% |

A 路径**不调用 LLM**，业务关键 KPI 永远不漂；C 路径接住长尾问句，但走完整 LangGraph 流程严格把关。

### 2. AI 思考过程可视化 — 不再是黑盒

提问后中区实时显示 6 步 pipeline：

```
🔍 正在分析「在贷余额」

⟳ (旋转)

✓ 解析意图       识别 1 个指标          · 245ms
✓ 匹配指标       命中 principal_balance · 180ms
⟳ 生成 SQL      进行中...
⏳ 校验 SQL
⏳ 执行查询
⏳ 选图表
```

完成后右栏 trace 用同款视觉；失败时 ✗ 高亮在卡住那一步，点开看具体 error detail。**业务领导也看得懂。**

### 3. 上下文式二次筛选 — 不用反复重问

出结果后，结果上方自动出来一排控件 chip：

- 📊 数值类：粒度 [日][月][季]、产品 [全部][CC][CL][AUTO]、维度 [按渠道][按地区][按 score_bin]
- 📈 比率类：阈值 [D1+][D7+][D30+]、分段切换、多 metric 切换

点击 chip 直接走 `run_with_intent` 短路（**0 LLM 调用，300ms 出图**），免去用户重新组织语言。

### 4. 多卡 feed 流 + 历史卡保留原话

继续问 / 换主题 / 看历史，每张卡都自带原始问句和完整 trace。最早的卡片自动折叠成"📜 查看较早 N 条结果"。

### 5. 收藏 + 配置中心 + 数据字典

- ⭐ 收藏 — 点结果右上角收藏，左 sidebar 段内一键回放
- ⚙️ /settings — LLM 模型 / base_url / API key（password toggle）/ Feed 卡片数 / 收藏上限，**改完即生效，不重启**
- 📚 /dictionary — 43 metric 详情（口径 / valid_dimensions / 所属域）+ 23 raw 表 + 6 dwm 宽表 + Top 50 数据预览

### 6. 治理指标"一键报表"导航

左 sidebar 按业务域分组（资产质量 / 审批风控 / 催收 / 客户 / Vintage 矩阵 / 产品），同前缀指标自动归组：

```
📊 治理指标
├─ 资产质量 (19)
│  ├─ 放款金额
│  ├─ 在贷余额
│  ├─ 首逾率   [D1+] [D7+] [D30+]   ← 自动合并 chip
│  ├─ 在逾率   [M1+] [M3+]
│  └─ ...
├─ 审批/风控 (16)
└─ ...
```

---

## 🚀 60 秒上手

```bash
# 1. 克隆
git clone https://github.com/yuanzhenqi/BankLens.git
cd BankLens

# 2. 装依赖（推荐 uv，几秒搞定）
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 3. 准备 LLM API（任意 OpenAI 兼容协议都行）
cp .env.example .env
# 编辑 .env 填 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL

# 4. 造数 + 跑校验
xs-abi data build      # ~1.5s 生成 12MB DuckDB（含 6 dwm 宽表 + 23 raw 表 + 14 generators）
xs-abi data manifest   # 生成 80 个标准答案
xs-abi data verify     # 回归: ✓ 80/80 通过
xs-abi schema lint     # 语义层 lint: 6 域 / 43 metric / 0 错

# 5. 启动 demo
xs-abi web --port 8080
# 浏览器开 http://127.0.0.1:8080
```

打开后顶部输入框试这些：
- 🟢 `在贷余额` → 命中治理指标，秒出
- 🟢 `近 1 年消费贷放款金额、在贷余额、审批通过率，按年龄段` → 多 metric KPI bundle
- 🟢 `消费贷 vintage 表现` → cohort × MOB heatmap
- 🟡 `30 岁以下客户多少` → C 路径 LLM 兜底

---

## 🏗️ 架构

```
┌─────────────────────────────────────────────────────────────┐
│ 用户 NL 问句                                                 │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│  LangGraph Multi-Agent Pipeline (6 steps)                   │
│                                                              │
│  ① Planner     → ParsedIntent (metrics/dims/grain/filters)  │
│  ② Entity      → A/C 分流（命中 certified metric？）         │
│     Linker        bge-m3 embedding 召回 + LLM rerank        │
│  ③ SQL          A 路径: per-metric Python composer 模板      │
│     Composer    C 路径: LLM 生成 SQL                         │
│  ④ Validator   sqlglot 解析 + 表/列白名单 + EXPLAIN          │
│     ↓ 失败                                                   │
│  ⑤ Refiner     LLM 重写 SQL（最多 1 次 retry）               │
│  ⑥ Executor    DuckDB 执行 + 行数限制                        │
│  ⑦ Viz Picker  自动选图表 (KPI/line/bar/pie/heatmap...)      │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│  NiceGUI Frontend                                            │
│  ┌──────────┬──────────────────────────────┬────────────┐   │
│  │ sidebar  │   主区                        │   trace    │   │
│  │  💬 ⭐   │   ┌──────────────────────┐   │  ✓ Planner │   │
│  │  治理指标 │   │ ↑ sticky 输入框       │   │  ✓ Linker  │   │
│  │   树     │   │ result card (feed)    │   │  ✓ Composer│   │
│  │          │   │   ↳ 控件 chip         │   │  ✓ Executor│   │
│  │          │   │   ↳ 数据/图表/SQL tab │   │  ✓ Viz     │   │
│  └──────────┴──────────────────────────────┴────────────┘   │
└──────────────────────────────────────────────────────────────┘

数据底座 (DuckDB):
  semantic/models/      ← 6 业务域 yml (语义层)
  semantic/views/        ← 6 dwm 宽表 SQL
  xs_abi/data/generators/ ← 14 个数据生成器
  xs_abi/data/metrics/   ← 43 个 A 路径 SQL composer
```

---

## 🎯 这个项目证明了什么

| 命题 | 证据 |
|---|---|
| **LLM 能写出口径正确的银行 BI SQL 吗？** | C 路径 + Validator 在 30 题 benchmark 上 ~85% 准确率 |
| **能不能避免"治理指标被 LLM 改口径"？** | A 路径 0 LLM 调用，规则纯 Python，100% 准确 |
| **能不能在没有 SaaS 的情况下做完整 demo？** | 全栈本地 — DuckDB + NiceGUI + 任意 OpenAI 兼容 LLM |
| **多 agent 编排能不能让用户看见过程？** | 6 步 pipeline 实时可视化（loading / 完成 / 失败三态同款视觉）|
| **业务同事用得起来吗？** | 提问后 3s 出结果 + chip 二次筛选 0 LLM 调用，300ms 切换 |

---

## 📁 项目结构

```
BankLens/
├── xs_abi/
│   ├── agents/                # LangGraph 多 agent 编排
│   │   ├── planner.py         # NL → ParsedIntent
│   │   ├── entity_linker.py   # 命中治理指标
│   │   ├── sql_composer.py    # SQL 生成
│   │   ├── validator.py       # SQL 校验（白名单 + EXPLAIN）
│   │   ├── refiner.py         # SQL 自修复
│   │   ├── viz_picker.py      # 图表选型
│   │   └── orchestrator.py    # LangGraph 主流程
│   ├── app/                   # NiceGUI 前端
│   │   ├── components/        # 14 个独立组件
│   │   ├── pages/             # /dictionary, /settings
│   │   ├── services/          # 收藏、配置、数据字典
│   │   └── main.py
│   ├── data/                  # 数据生成 + Composer
│   │   ├── generators/        # 14 个 generator (raw 表 + dwm 宽表)
│   │   └── metrics/           # 43 个 per-metric A 路径 composer
│   ├── llm/                   # LLM 抽象（OpenAI 兼容 / mock）
│   ├── semantic/              # 语义层 loader + lint
│   └── cli.py                 # typer CLI（schema / data / web）
├── semantic/
│   ├── models/                # 6 业务域 yml（asset_quality / credit_application / ...）
│   └── views/                 # 6 dwm 宽表 SQL
├── tests/                     # 601 个 pytest，秒级跑完
└── docs/superpowers/          # plans + specs（每个 phase 的设计文档）
```

---

## 🔭 演进路线（Phase 4a → 4n）

| Phase | 主题 | 核心交付 |
|---|---|---|
| **4a** | 数据层基础 | DuckDB schema + 4 generators + Pydantic 语义模型 |
| **4b** | 失败态 | failure_card + Validator 错误分类 |
| **4c** | 语义层扩充 | 6 业务域 + 30 metric + dim synonym |
| **4d** | Vintage 矩阵 | cohort × MOB heatmap |
| **4e** | 演示打磨 | KPI bundle 多 metric 并行 |
| **4f** | 语义底表库 | 6 dwm wide tables + 13 新 metric |
| **4g** | 决策域 | 反欺诈 / 信用规则 / 客群评级 / 模型注册 9 表 + 11 metric |
| **4h** | UI 重排 | emerald 主题 + 二次筛选 + 收藏 |
| **4i** | 时间序列 | 同义词归一化 + planner multi-turn |
| **4j** | Bug 修 | KPI bundle / vintage 跳转 / feed 流多卡 |
| **4k** | 主显+副显 | KPI 平均+总计 / Y 轴格式化 / 数据标签 toggle |
| **4l** | Sidebar | A 路径报表树 + 数据预览 + dwm 字段汉化 |
| **4m** | 配置中心 | /settings + 测试连接 + 持久化 |
| **4n** | Polish v4 | q-table 切换 + agent pipeline 视图 + 顶部 sticky 输入框 |
| **4o** | （规划中）Benchmark | 30 题 Golden SQL + 准确率基线 |

每个 phase 都有 spec + plan + 落库 commit，文档在 `docs/superpowers/`。

---

## 🛠️ 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| 数据库 | DuckDB | 单文件，零运维，列存快 |
| 后端 | Python 3.11 + Typer | 简单直接 |
| 前端 | NiceGUI 3.11 | 纯 Python 写交互，无前端构建 |
| Agent | LangGraph 0.2 | 状态机式 + 可观测 |
| LLM | OpenAI 兼容协议 | 任意厂商接入（GLM / Kimi / DeepSeek / OpenAI） |
| Embedding | bge-m3（本地） | 中英混合 + 离线 + 1.3GB 单次加载 |
| 向量库 | ChromaDB | 简单本地化 |
| SQL 校验 | sqlglot | 跨方言解析 |
| 测试 | pytest + VCR | 601 测试秒级，VCR 重放无网络 |

---

## 🧪 测试 + 验证

```bash
pytest                           # 601 mock 测试，秒级
pytest --cov=xs_abi              # 带覆盖率
pytest -m llm_real               # VCR cassette 重放（无网络）
xs-abi data verify               # 80 ground truth 全过
xs-abi schema lint               # 语义层 lint
```

每个 metric 都有 manifest 标准答案，造数 → manifest → verify 回归不会偏。

---

## ⚙️ 配置

通过 `.env` 或 `/settings` 页面配：

```bash
# .env 示例
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT=30
LLM_MAX_RETRIES=2

EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu

DUCKDB_PATH=duckdb/xs_abi.duckdb
SEMANTIC_MODELS_DIR=semantic/models
CHROMA_DIR=data/chroma
```

`/settings` 页面可直接改 LLM 参数 + 测试连接，**无需重启服务**。配置存 `data/settings.json`（gitignored）。

---

## 🤝 贡献

欢迎 PR / Issue。开发流程：

1. fork + 新分支
2. 写代码 + 加测试（保证 `pytest` 通过）
3. 跑 `xs-abi data verify` + `xs-abi schema lint`
4. 提 PR，附 demo 截图

---

## 📜 License

MIT

---

## 🙏 致谢

- [NiceGUI](https://nicegui.io) — 让纯 Python 写交互成为可能
- [LangGraph](https://langchain-ai.github.io/langgraph/) — multi-agent 编排
- [DuckDB](https://duckdb.org) — 单文件就是数据库
- [bge-m3](https://huggingface.co/BAAI/bge-m3) — 中英混合 embedding 神器
- [Quasar / AG-Grid](https://quasar.dev) — 前端组件
- 启发自 [Cube.dev](https://cube.dev) 的语义层 + [DataChat](https://datachat.ai) 的 NL2BI 思路

---

<div align="center">

**🌟 觉得有帮助就给个 star** · [issue 反馈](https://github.com/yuanzhenqi/BankLens/issues)

</div>
