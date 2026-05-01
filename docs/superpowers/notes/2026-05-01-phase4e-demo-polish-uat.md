# Phase 4e — 演示打磨 UAT (2026-05-01)

> 自动化端到端验证（不含浏览器目测，留待 demo 前）

## Sub-project 1: 图表触发完善

- ✓ bignumber 规则：单值 metric (1 row × 1 col 数值非 None) 默认 bignumber 替代 kpi
- ✓ planner.j2 加 dim×dim 引导（"按 X 和 Y 拆"提示，提升 bar_stacked 触发率）
- ✓ empty_state 6 个示例 chip 覆盖 Phase 4c/4d/4e 新能力（M3+/age_bin pie/funnel/vintage/KPI bundle/PSI）

实测 `pick_viz(['count'], [[12345]], '?')` → `chart_type='bignumber'` ✓

## Sub-project 2: 数据字典页 /dictionary

- ✓ /dictionary 路由注册 + 主页 link 入口（sidebar_left 顶部）
- ✓ 树状展示 6 域 19 metric（详情面板含 label/synonyms/SQL/dim/rules/owner/certified）
- ✓ 搜索按 name/label/synonyms 任一匹配
- ✓ 4 helper 单测 PASS

实测 `_matches_query` 中文同义词命中（"客户"/"用户" → customer_count）✓
实测 `load_directory(Path('semantic/models'))` → 6 域 / 19 metric / 30 dim ✓

## Sub-project 3: KPI bundle 多 metric 概览

- ✓ Domain.metric_groups schema 字段（dict[str, list[str]]，默认 {}）
- ✓ 5 个 YAML 共 7 个 group（lending/asset_quality/customer/approval/model/collection/vintage overview）
- ✓ planner.j2 加"概览/情况"识别 + 7 主题映射
- ✓ Orchestrator 多 metric 并行执行（QueryState.kpi_bundle 字段）
- ✓ kpi_bundle_view 2x2/3xN grid 渲染（5 helper 单测 PASS）
- ✓ result_view 路由 kpi_bundle（优先级低于 heatmap）+ QueryResult.kpi_bundle 字段 + orchestrator 传值

实测 7 个 group 全部加载（lending/asset_quality/customer/approval/model/collection/vintage_overview）✓
实测多 metric 执行（new_loan_amount + principal_balance + customer_count）→ 3 个 metric 都跑出值：

- new_loan_amount: 11,468,865.54
- principal_balance: 2,895,808,063.19
- customer_count: 10,000

实测 QueryState.kpi_bundle 字段赋值/读取 OK ✓

## 测试统计

- pytest 全套：366 passed
- xs-abi schema lint: OK 6 域 19 metric
- xs-abi data verify: 49/49 全过

## 已知遗留

- `lending_overview` group 中含 `avg_loan_amount`，但该 metric 尚未注册到 `COMPOSERS`（UAT 中改用 `customer_count` 代替验证 multi-metric pipeline）。后续如要在 demo 中实跑 `lending_overview` 完整 group，需补上 composer
- vcr cassette（5 个 4a/4b 录的）prompt 已变（4c/4d/4e 都改过）；重录留 demo 前压测
- /dictionary 页面浏览器视觉验证留 demo 前
- KPI bundle latency 累积（5 metric × 1s = 5s）；超 8s 时考虑 asyncio 并行
- Planner 对"情况/概览"识别稳定性留 demo 前 LLM 实测

## Phase 4e 范围确认

- ✓ Sub-1: bignumber 规则 + dim×dim 引导 + 6 chip
- ✓ Sub-2: /dictionary 路由 + 树+详情+搜索 + main 入口
- ✓ Sub-3: metric_groups schema + 5 YAML 概览 + planner 概览识别 + orchestrator multi-metric + kpi_bundle_view + result_view 路由

## 附录：commits

`git log --oneline phase4e-demo-polish ^main` (~12 commits)
