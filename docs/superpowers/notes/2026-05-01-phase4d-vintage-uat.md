# Phase 4d — Vintage UAT (2026-05-01)

> 自动化端到端验证（不含浏览器目测，留待 demo 前手测）

## 1. 5 题端到端跑通

每题：构造 ParsedIntent → COMPOSERS[name](intent) → DuckDB.execute → viz_picker.pick_viz → heatmap option（_heatmap_option 渲染指定 segment）。

| # | 题 | metric | dimensions | chart 选择 | 行数 | 关键值 |
|---|---|---|---|---|---|---|
| 1 | 消费贷的 vintage 表现（默认 D30+） | vintage_d30plus_rate | (无) | heatmap | 253 | segments=['all']，22 cohorts × 22 MOB（0..21），dpd_rate ∈ [0.0000, 0.0243] ⊂ [0,1] |
| 2 | vintage D30+ 按 income_level 拆 | vintage_d30plus_rate | [income_level] | heatmap | 759 | segments=['high','low','mid']（dim_customer JOIN 走通），dpd_rate ∈ [0.0000, 0.0390] |
| 3 | vintage D30+ 按 channel 拆 | vintage_d30plus_rate | [channel] | heatmap | 759 | segments=['app','branch','third_party']，dpd_rate ∈ [0.0000, 0.0571] |
| 4 | vintage D1+ 表现 | vintage_d1plus_rate | (无) | heatmap | 253 | segments=['all']，dpd_rate ∈ [0.0000, 0.0624]（明显高于 D30+ 0.0243） |
| 5 | vintage by age_bin（白名单外） | vintage_d30plus_rate | [age_bin] | UnsupportedDimensions | — | 抛 `vintage_d30plus_rate 不支持按 age_bin 拆分（valid_segment_dims=('channel', 'product_type', 'income_level', 'credit_score_bin')）` |

每题（除 Q5）均验证：
- pick_viz(columns, rows, "?", intent=intent) → chart_type='heatmap'
- _heatmap_option(...) → series[0].type='heatmap'
- xAxis MOB 升序 / yAxis cohort 倒序（最新月在顶）
- visualMap.inRange.color = ['#ffffff', '#fffacd', '#dc2626'] (白 → 浅黄 → 红)

Q5 在 composer 层即抛 UnsupportedDimensions（_vintage_builder._VALID_SEGMENT_DIMS 校验），orchestrator 上层会降到 C 路径或错误 UX。

## 2. 业务不变量（D1+ ≥ D7+ ≥ D30+）实跑验证

跑全 `dws_loan_daily_snapshot` × 3 vintage composer 拉 segment='all' 切片：

- **D1+ ≥ D7+ ≥ D30+ 在所有 (cohort × MOB × segment) cell 满足**：253/253 cells 通过，零违例
- **早期 MOB(1..6) 中 D1+ > D30+ 的 cell（gap > 0.1pp）**：92/111 cells（其余 19 cell 是 D1+/D30+ 同为 0 的早期未滚动 cell）
- **最大 D1+ - D30+ gap**：1.72pp（cohort=2024-07-01, MOB=6，D1+=2.37% / D7+=2.15% / D30+=0.65%）

Top 5 早期 gap：

| cohort | MOB | D1+ | D7+ | D30+ | gap (D1+ - D30+) |
|---|---|---|---|---|---|
| 2024-07-01 | 6 | 2.37% | 2.15% | 0.65% | +1.72pp |
| 2025-02-01 | 6 | 2.25% | 1.97% | 0.56% | +1.69pp |
| 2024-10-01 | 6 | 1.95% | 1.95% | 0.39% | +1.56pp |
| 2025-09-01 | 6 | 1.54% | 1.10% | 0.00% | +1.54pp |
| 2024-08-01 | 4 | 1.40% | 1.20% | 0.00% | +1.40pp |

→ Task 6 fix（seed.py 加日级 dpd 中间态）真分层有效，不再是 D1+/D7+/D30+ 三线重叠。

## 3. heatmap option 验证

vintage 6 列输出 → viz_picker `_rule_heatmap` 命中（intent.metrics 含 `vintage_*` 前缀 + columns ⊇ {cohort, mob, segment, dpd_rate, cohort_amount, cohort_count}）→ ECharts heatmap option：

- `series[0].type` = `'heatmap'`
- `series[0].data` 为 `[mob_idx, cohort_idx, dpd_rate]` 三元组
- `visualMap.inRange.color` = 白(`#ffffff`) → 浅黄(`#fffacd`) → 红(`#dc2626`)
- `visualMap.min/max` = 0 / 0.10（10% 上限，覆盖典型 vintage 分布）
- `xAxis.data` MOB 升序（0, 1, 2, ..., 21）
- `yAxis.data` cohort 倒序（最新月 2026-04-01 在顶 → 2024-07-01 在底）
- `series[0].label` 显示 cell 数值（formatter '{c}'）

## 4. 测试统计

- pytest 全套：**349 passed**
- xs-abi schema lint: **OK: 6 域，19 metric，无 lint 错误**
- xs-abi data verify: **✓ 全部通过: 49/49**

## 5. 已知遗留

- vintage_view 浏览器视觉验证留 demo 前手测（heatmap 渲染 / segment 切片器交互 / heatmap↔table toggle / small multiples 多客群拼接 / 放款金额参考列）
- vcr cassette（5 个）prompt 已变（_SCHEMA_DDL Phase 4c 扩 + planner.j2 Phase 4d 扩 vintage 关键词），重录留 demo 前压测窗口
- vintage by age_bin/region 等 segment 推 Phase 4f（_VALID_SEGMENT_DIMS 白名单扩展）
- multi-segment dim 同时拆（如 channel × income_level cross-vintage）推 Phase 4f（_vintage_builder 现仅支持单 segment dim）

## 6. Phase 4d 范围确认

- ✓ 3 vintage metric (D1+/D7+/D30+) + 共享 _vintage_builder.py
- ✓ 业务不变量 D1+ ≥ D7+ ≥ D30+ 实数据通过（253/253 cells）
- ✓ 造数加日级 dpd 中间态，vintage 3 阈值真分层（早期 MOB 92/111 cell 有 gap > 0.1pp）
- ✓ semantic/models/vintage.yml 域 + cohort/mob 派生 dim
- ✓ manifest 6 vintage entries + verify.py vintage_* 单 cell 分支
- ✓ heatmap chart 类型 + ECharts option（_heatmap_option in result_chart.py）
- ✓ viz_picker _rule_heatmap (intent 参数化 — vintage_* 前缀识别)
- ✓ vintage_view 前端组件（切片器 + heatmap/table toggle + small multiples + 放款金额参考列）
- ✓ result_view 路由 heatmap → vintage_view
- ✓ Planner prompt 加 vintage 关键词

## 附录：commits

`git log --oneline phase4d-vintage ^main` (15 commits)

```
c1deb55 feat(app, planner): result_view 路由 heatmap → vintage_view + planner.j2 加 vintage 关键词
5624aaf feat(app): vintage_view.py — 切片器 + heatmap/table toggle + small multiples + 放款金额参考列
b2aa3ee feat(viz_picker): 加 _rule_heatmap (vintage metric → heatmap) + pick_viz 加 intent 参数
f3af562 feat(app): result_chart 加 heatmap 类型 (vintage 矩阵渲染)
999659d feat(seed): 加日级 dpd 中间态（hazard 命中时 dpd 在 [1,30] 均匀采样）— 解决 vintage D1+/D7+/D30+ 不分层问题
c1fd4cf feat(manifest, verify): 加 vintage 6 entries + verify.py vintage_* 单 cell 分支
fdcaf16 feat(semantic): vintage.yml — 3 metric (D1+/D7+/D30+) + cohort/mob 派生 dim
e650c1e feat(metrics): vintage_d1plus_rate A composer (K=1) + D1+ ≥ D7+ ≥ D30+ 业务不变量
02a7de7 feat(metrics): vintage_d7plus_rate A composer (K=7) + D7+ ≥ D30+ 业务不变量
9a4d224 feat(metrics): vintage_d30plus_rate A composer (cumulative ever delinquent)
0bbf674 fix(vintage): cohort_loans 用 DISTINCT loan_id pattern (修 dpd_rate > 1 bug)
78af3ee fix(vintage): cohort_loans GROUP BY segment + 白名单全量校验（spec review fixes）
bdcaa62 feat(vintage): _vintage_builder.py + VintageSpec + build_vintage_sql 共享 builder + 5 单测
8e80905 docs(phase4d): 实施计划 — 12 task / ~75 step / 3-4 工作日 / 含 cumulative ever delinquent SQL pattern
956d8ee docs(phase4d): vintage 矩阵分析设计 spec — 3 metric (D1+/D7+/D30+) + heatmap UX
```
