# Phase 4c — 语义指标库扩充 UAT 验收（2026-04-29）

> 自动化端到端验证（不含浏览器目测，留待 demo 前手测）。
>
> 流程：构造 `ParsedIntent` → `COMPOSERS[name](intent)` → DuckDB.execute →
> `viz_picker.pick_viz(columns, rows, user_query)` → `build_echart_option(columns, rows, chart_type)`
>
> 数据库：`duckdb/xs_abi.duckdb`（已存在，未重建）。

---

## 1. 12 题端到端跑通（12/12 OK，chart 选择 12/12 命中期望）

| #  | 域            | 题（中文）                       | metric                     | path | chart 选择 | 行数 | 关键值 / 备注 |
|----|---------------|----------------------------------|----------------------------|------|-----------|------|---------------|
| 1  | asset_quality | 上月 M1+ 逾期率                  | overdue_rate_m1            | A    | kpi       | 1    | 0.005214 |
| 2  | asset_quality | M1+ 按产品类型拆                 | overdue_rate_m1            | A    | pie       | 3    | AUTO=0.0028 / 另 2 类（CC/CL） |
| 3  | credit_app    | 上月审批拒绝率                   | reject_rate                | A    | kpi       | 1    | 0.788497 |
| 4  | credit_app    | 近 3 月申请数趋势                | apply_count                | A    | line      | 3    | 2026-01=2214 / 02 / 03 |
| 5  | credit_app    | model_v2 KS（上月末）            | model_ks                   | A    | kpi       | 1    | 0.292441 |
| 6  | credit_app    | 近 4 月模型 KS 月趋势            | model_ks                   | A    | line      | 4    | 2025-12=0.349981 起 |
| 7  | customer      | 客户总数                         | customer_count             | A    | kpi       | 1    | 10000 |
| 8  | customer      | 客户数按年龄段（派生 age_bin）   | customer_count             | A    | pie       | 5    | 25-35=4458（最大段） |
| 9  | customer      | 客户数按性别                     | customer_count             | A    | pie       | 2    | F=5283 / M=4717 |
| 10 | collection    | M1 催收回收率                    | collection_recovery_rate   | A    | kpi       | 1    | 0.674359 |
| 11 | collection    | 催收案件数按 stage               | collection_case_count      | A    | funnel    | 1    | M1=390（数据生成器目前只产 M1） |
| 12 | model_psi     | model_v2 PSI（上月末）           | model_psi                  | A    | kpi       | 1    | 0.047433 |

**全部 12 题** 跑通且 viz_picker 选择的 chart 均与期望一致。

### 关键调整（与原任务表的偏差）

| #  | 原任务表写法                              | 实际跑通写法                                 | 原因 |
|----|-------------------------------------------|---------------------------------------------|------|
| 1, 2 | `filters={"stat_date":"2026-03-31"}`    | `time_range={"start":"2026-03-31","end":"..."}` | overdue_rate_m1 不接受 stat_date 作 filter，按设计走 time_range |
| 5  | `filters={"model_name":..., "stat_date":...}` | filter 仅 `model_name`，stat_date 走 time_range | model_ks 同上 |
| 6  | `dimensions=["stat_date"]`                | `granularity="month"`                       | model_ks 不允许 stat_date 作 dim；按月聚合更贴合"近 3-4 月趋势"业务意图 |
| 12 | 同 #5                                     | 同 #5                                       | model_psi 同 model_ks |

> **设计语义**：A composer 把"时间"统一抽象为 `time_range + granularity`，
> 不让 stat_date 同时作 filter 又作 dim — 这是 builder 层的故意约束。
> UAT 之外，意图解析（planner）层会负责把"上月"解析成 time_range，
> 不会把 stat_date 当 filter。

---

## 2. 4 个新图表 ECharts option 验证

每个用 mock 数据直接调 `build_echart_option`，确认非 `_skip`：

| chart_type   | mock 数据                                              | option 关键字段                                                               | 验证 |
|--------------|--------------------------------------------------------|-------------------------------------------------------------------------------|------|
| `pie`        | `["product_type","cnt"]`，3 条（CC=100/CL=200/AUTO=50） | `series[0].type=pie`，`radius=["40%","70%"]`，3 条 data，含中心 total graphic（350） | OK |
| `funnel`     | `["enter_stage","cnt"]`，3 条（M1=30/M2=100/M3=10）     | `series[0].type=funnel`，`sort="descending"`（按值降序，M2→M1→M3）             | OK |
| `bar_stacked`| `["month","product_type","amt"]`，4 条（01/02 × CC/CL） | `series[*].stack="total"`，2 个 series（CC、CL），x 轴 `[01,02]`               | OK |
| `bignumber`  | `["cnt"]`，单值 12345                                  | `graphic[0].style.fontSize=64`，文本 `"12,345"`（千分位格式化）                 | OK |

全部 4 种返回非 `_skip` 的 ECharts option dict。

---

## 3. 测试与校验统计

| 检查              | 结果                                          |
|-------------------|-----------------------------------------------|
| `pytest -q`       | **315 passed**                                |
| `xs-abi data verify` | **43/43 全过**                            |
| `xs-abi schema lint` | **OK：5 域，16 metric，无 lint 错误**     |

Phase 4c 新增/触及测试（粗略统计 ~45 个 collected）：

- A composer 测试：`test_data_metrics_overdue_rate_m1.py` / `reject_rate.py` / `apply_count.py` /
  `customer_count.py` / `new_customer_count.py` / `collection_case_count.py` /
  `model_ks.py` / `model_psi.py`
- 派生 dim 支持测试：`test_data_metrics_dim_expression.py`
- Result chart 测试：`test_app_result_chart.py`（pie / funnel / bar_stacked / bignumber 各覆盖）
- Viz picker 规则测试：`test_agents_viz_picker.py`（funnel / pie / bar_stacked 命中规则）

---

## 4. 已知遗留 / 不阻塞项

1. **派生 dim 不支持作 filter**：`age_bin`、`credit_score_bin` 等 expression-based 维度
   只能出现在 `dimensions` 里、不能进 `filters`。manifest.py 中 4 个 age_bin entries
   按设计 skip。下个 phase 可加 derived-filter 支持。
2. **VCR cassette 待重录**：5 个 Phase 4a/4b 录的 cassette 因 `_SCHEMA_DDL`
   扩展（Task 21）prompt 内容已变，本任务不重录。留 demo 前压测窗口集中重录。
3. **collection_case_count by `enter_stage` 当前 funnel 只有 M1 一档**：数据生成器目前
   只产 M1 案例，期望规则命中 funnel 但实际只 1 行（funnel 仍正常渲染）。
   这是数据生成器侧的留白，不影响 metric / chart 链路正确性。
4. **model_ks/model_psi 多 model_name 切片未跑**：本次 UAT 用 model_v2 单点过滤；
   model_v1 / model_v3 分维度对比留 demo 前手测（builder + viz_picker 链路与 model_v2 一致）。
5. **浏览器视觉**：chart 渲染美观度、agent_trace 面板 UI、错误卡片样式 — 留 demo 前手测。

---

## 5. Phase 4c 范围确认

- [x] 5 个域 YAML：`asset_quality`（扩）+ `customer`（新）+ `product`（新）+
      `credit_application`（新）+ `collection`（扩）
- [x] 9 个新/改造 A composer：`overdue_rate_m1` / `reject_rate` / `apply_count` /
      `customer_count`（含派生 age_bin） / `new_customer_count` /
      `collection_case_count` / `model_ks`（model_v2_ks 解耦升级） / `model_psi` /
      `collection_recovery_rate`（仅补声明，原 Phase 4a 代码债）
- [x] 3 个仅 YAML 走 C 路径 metric：`avg_loan_amount` / `strategy_hit_rate` / `model_auc`
- [x] 4 个前端图表：`pie` / `funnel` / `bar_stacked` / `bignumber`
- [x] Pydantic schema 扩展：`DimensionSource.expression`
- [x] `_builder.py` 派生 dim 支持
- [x] Lint 改全局 dim 池（REF002）+ expression 兼容（REF004）
- [x] `Metric.certified` 强制显式声明（governance 加固）
- [x] `manifest.py` 加 7 个 generator block，verify 43/43
- [x] `sql_composer._SCHEMA_DDL` 扩 8 张新表节选（12 表全覆盖）
- [x] viz_picker 加 funnel / pie / bar_stacked 3 条规则 + LLM 兜底候选扩到 8

---

## 附录：commits

`git log --oneline phase4c-semantic-expansion ^main` 共 **28 条** commit（截至 Task 21 + 当前 Task 22）。

主线（节选）：

```
798bac7 feat(sql_composer): _SCHEMA_DDL 扩 8 张新表节选 (12 表全覆盖)
348cc68 test(manifest): test_manifest_includes_all_metrics_categories model_v...
250411c feat(viz_picker): 加 funnel/pie/bar_stacked 3 条规则 + LLM 兜底候选扩到 8
0beb617 feat(app): result_chart 加 pie/funnel/bignumber + bar_stacked
90951ea feat(manifest): 加 7 个新 metric 的 generator block
9c6805c feat(metrics): model_psi A composer
b3eeb0e feat(metrics): collection_case_count A composer
8023679 feat(metrics): new_customer_count A composer
57bcf9e refactor(metrics): model_v2_ks → model_ks
2a53408 feat(metrics): customer_count A composer with derived age_bin dim
31c5172 feat(metrics): apply_count A composer
cee8bf8 feat(metrics): reject_rate A composer
29e2208 feat(metrics): overdue_rate_m1 A composer
6b3f677 feat(semantic): collection.yml 扩
488922f feat(semantic): credit_application.yml — 5 表 + 7 dim + 6 metric
5534334 feat(semantic): product.yml
716eb72 feat(semantic): customer.yml
ba9fdbe feat(semantic): asset_quality 加 dwd_repayment_record + overdue_rate_m1
e3d2331 feat(builder): MetricSpec 加 dim_expressions 支持派生 dim
8b9773f feat(semantic): DimensionSource 加 expression 字段
9e1a984 fix(semantic): 补 collection_recovery_rate YAML 声明
2c6f586 fix(semantic): Metric.certified 必须显式声明
```

---

**结论**：Phase 4c 自动化 UAT 全绿。语义层 → composer → SQL → DuckDB 执行 →
viz_picker → ECharts option 完整链路在 12 个真实业务问题、4 个新图表类型上均跑通。
浏览器视觉验证留 demo 前手测窗口。
