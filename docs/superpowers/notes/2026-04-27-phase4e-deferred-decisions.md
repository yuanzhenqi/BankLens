# Phase 4e 设计草稿（前称 Phase 4c — 已暂存，待 demo 前压测时回看）

**重命名说明（2026-04-28）**：原 Phase 4c (Benchmark + Golden SQL) 推后到 demo 前压测窗口；新 Phase 4c 由"语义库扩充"承接（见 `docs/superpowers/specs/2026-04-28-xs-abi-phase4c-semantic-expansion-design.md`）。本文件原 4c 决策完整保留，下一次重启此工作时按 4e 推进。

**暂存原因**：2026-04-27 决定先做语义指标库扩充（demo-visible 价值更高），4c 准确率压测推到 demo 前 1-2 天集中做。

## 已经定下来的关键决策（Q1-Q6）

| Q | 决策 |
|---|---|
| Q1 作用域 | Benchmark 30 题 + Golden SQL 库 一起做 |
| Q2 题目分布 | A:C = 24:6（A=6 metric × 4 形态；C=6 道行为题）|
| Q3 判对标准 | 语义层 + 执行层混合（A 复用 manifest，C 验沙箱+合理性）|
| Q4 运行入口 | CLI `xs-abi benchmark run [--live\|--replay]` + pytest cassette + CI 门控 |
| Q5 Golden SQL | PoC 标准版：50 条 / 9 字段 schema / L1+L2+L3 检索 / 复用 chromadb |
| Q6 报告 + 门控 | Markdown + JSON 双产物；绝对阈值（A 路径 ≥95%、总 ≥80%）；6 类错题归因 |

## 6 类错题归因（master spec § 6.5 + Phase 4b 实战补充）

`linker_unhit` / `linker_wrong` / `sql_syntax_error` / `validator_rejected` / `wrong_caliber` / `wrong_grain` / `c_path_other`（兜底）

## 设计骨架已敲定的细节

- 新顶级包：`xs_abi/benchmark/`（runner / judge / reporter / error_taxonomy）
- 新顶级包：`xs_abi/knowledge/`（golden_sql.py — YAML loader + L1-L3 检索 + chromadb 入库）
- 新 YAML 目录：`semantic/golden_sql/{asset_quality,operations,monitoring,customer}.yml`
- 新数据文件：`data/benchmark_questions.yml`（30 题）
- 新报告目录：`data/benchmark_reports/`（gitignored）
- cassette 命名：`tests/cassettes/benchmark/q_NNN.yaml`
- pytest marker：`benchmark`
- CLI 子命令：`xs-abi benchmark run/report/cassette/golden-sql {index,lint}`
- 接入点：`xs_abi/agents/sql_composer.py::compose_c` 删 `_FEW_SHOT` 改 `await retrieve(intent)`
- escape hatch：题集字段 `expected.system_known_issue: true` 不计入分母

## 任务拆分（10 个 milestone，~7 个工作日）

```
M1 题集骨架        0.5d
M2 judge+reporter  1.0d
M3 runner          1.0d
M4 CLI 子命令      0.5d
M5 写 50 条 GS     1.0d
M6 GS loader+检索  1.0d
M7 接 compose_c    0.5d
M8 录 cassette     0.5d
M9 pytest+CI       0.5d
M10 UAT+文档       0.5d
```

主线 M1-M4-M8-M9-M10；副线 M5-M6-M7 与主线并行。

## 不在 Phase 4c 范围

- Clarifier agent（无歧义题）
- Critic agent（Phase 4d 单独做）
- baseline 自动维护 / 相对 pp 门控（PoC 用绝对阈值）
- L4 BM25（不引 rank_bm25 dep）
- approved_by/version/expires_at（无运营闭环）
- Golden SQL 用户反馈闭环（Phase 5）

## 重启时怎么继续

1. 重读这个文档 + master spec § 6.1/6.2/6.3/6.5
2. 跳过 brainstorm 的 Q1-Q6（已答），直接进 writing-plans 写实施计划
3. 按 M1-M10 顺序执行
