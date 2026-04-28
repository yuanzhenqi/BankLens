# Phase 4c — 语义指标库扩充设计

**日期**：2026-04-28
**作者**：Claude（与用户协作 brainstorm）
**关联文档**：
- 母 spec：`docs/superpowers/specs/2026-04-22-xs-abi-nl2sql-design.md`
- 推后的原 4c：`docs/superpowers/notes/2026-04-27-phase4e-deferred-decisions.md`（前称 4c，重命名为 4e）
- 上一阶段 UAT：`docs/superpowers/notes/2026-04-25-phase3-uat.md`

## 0. 背景与目标

### 0.1 决策背景

2026-04-26 Phase 4b 完成（C 路径 Validator + Refiner + 前端 error UX）后，下一步原计划是 Phase 4c（Benchmark 30 题 + Golden SQL 库）。2026-04-27 brainstorm 阶段重新评估：

- Benchmark 30 题是"准确率工程内务"，用户/客户在 demo 现场看不到它的存在
- 当前数据库 12 张表 / 4 个业务故事中，**仅 2 张表 + 4 个 metric 进了语义层**（详见 0.3）
- 语义层覆盖度 ≈ 17%；扩充语义库直接提升 demo 表现，是 user-visible 价值

**结论**：
- 原 Phase 4c (Benchmark + Golden SQL) 推后 → 改名 Phase 4e，待 demo 前 1-2 天集中做准确率压测
- 新 Phase 4c = 语义指标库扩充（本文档）

### 0.2 核心目标

**在不改 schema、不重新造数的前提下，把现有数据库的能力对齐到语义层**，使 demo 现场用户能问的问题大幅扩展。

不是"讲故事"驱动（不是为 demo 凑亮点 metric），是"对齐"驱动（数据里有什么能查的就让用户能查）。

### 0.3 现状盘点

| 项 | 现状 | 缺口 |
|---|---|---|
| YAML 域文件 | 1 个 (asset_quality) | 缺 4 个域：customer / product / credit_application / collection |
| 表进语义层 | 2/12 (dws_loan_daily_snapshot + dwd_loan_apply) | 10 张表未声明 |
| metric 在 YAML | 4 个 | 6 个 composer 在代码中（含 model_v2_ks / collection_recovery_rate 这 2 个**没在 YAML 里声明 = 代码债**）|
| dimension | 5 个 (product_type/channel/region/stat_date/apply_date) | 至少缺 15 个（age_bin/gender/income_level/credit_score_bin/tag_group/product_category/term_bin/model_name/score_bin/strategy_name/decision/feature_name/enter_stage/exit_reason/action_type）|
| join | 1 个 (loan↔apply via cust_id 的 many_to_many)| 缺 7-8 个（loan↔customer/loan↔product/loan↔repayment/customer↔tag/apply↔score/apply↔decision/case↔action/case↔loan）|
| 4 个业务故事 metric 露出 | 1/4（仅 vintage 通过 overdue_rate_m3 部分露出）| PSI 漂移 / 模型衰减 / 催收漏斗 3 个故事数据已造但无 metric 可查 |

### 0.4 验收门槛

- 12 张表全部进入语义层（datasources 完整声明）
- 12 个新 metric：9 走 A 路径（其中 7 个全新 composer + 1 个改造 model_ks + 1 个不动 collection_recovery_rate 仅补 YAML），3 个仅 YAML 声明走 C 路径
- 4 个新前端图表（pie / funnel / bar_stacked / bignumber）
- `xs-abi data verify` 48/48 全过（现有 20 + 新增 28）
- `pytest -v` ≥ 290 全绿
- 浏览器手测 12 题（每域 2 题）、4 个图表各 1 例成功

## 1. 范围与不在范围内的工作

### 1.1 在范围内（Phase 4c "中等对齐"）

- L1 datasources：5 个 YAML 文件覆盖全 12 表
- L2 joins：补 7-8 个 join，删 1 个无用的 `loan_to_apply`（cust_id many_to_many）
- L3 dimensions：新增 ~15 个（含 2 个**派生维度** age_bin / term_bin）
- L4 metrics：新增 12 个（9 进 A composer，3 仅 YAML 走 C 路径）
- L5 A composer：7 个全新 + 1 个改造（model_v2_ks → model_ks）+ 1 个不动（collection_recovery_rate 仅补 YAML 声明）= 9 个 A 路径 composer
- L6 业务规则 + 同义词 + 歧义标：每个新 metric 至少 1 条 rule + 4-5 个同义词
- 前端：3 个新图表类型 + 1 个 bar 形态扩展 + viz_picker 4 条新规则
- manifest 同步：28 条新 entries（含改造 model_ks 的 model_v2 旧 2 条改名 + model_v1/v3 新 2 条；其余 metric 全新 entry 26 条；总数 20 → 48）

### 1.2 明确不在范围内

- ❌ 加表 / 改 schema / 重新造数（严守"现有数据库内"硬底线）
- ❌ Critic agent / Clarifier agent（各有专门 phase）
- ❌ Benchmark 30 题 / Golden SQL 库（已推 4e）
- ❌ 同/环比对比期 SQL 双跑（bignumber 选项 B；本期采纳选项 A 退化为大字 KPI）
- ❌ gauge / heatmap / scatter 三种图表
- ❌ `contact_success_rate` metric（最初候选 13 个砍 1 个到 12）
- ❌ 25+ metric 的"全面对齐 C 阶段"（推到下阶段或 demo 后）
- ❌ 模型监控独立成域（合在 credit_application.yml 内）

## 2. 架构总览

### 2.1 文件 + 模块布局

```
semantic/
├── models/
│   ├── asset_quality.yml         # 【扩】+ dwd_repayment_record + overdue_rate_m1 + avg_loan_amount
│   ├── credit_application.yml    # 【新】审批 + 风控合一域（数据交叠：apply→score→decision→feature→monitor）
│   │                              # metrics: reject_rate, apply_count, strategy_hit_rate, model_ks, model_psi, model_auc
│   ├── customer.yml              # 【新】客户 + 客户标签
│   │                              # metrics: customer_count, new_customer_count
│   ├── product.yml               # 【新】产品（无 metric，仅 datasource + 维度）
│   └── collection.yml            # 【新】催收 case + action
│                                  # metrics: collection_recovery_rate (补 YAML 声明), collection_case_count
└── config/seed.yml                # 不动

xs_abi/data/
├── metrics/                       # 【扩】per-metric composer 模块
│   ├── _builder.py                # 【扩】支持 expression 派生 dim
│   ├── _values.py                 # 不动
│   ├── overdue_rate_m3.py         # 不动
│   ├── new_loan_amount.py         # 不动
│   ├── principal_balance.py       # 不动
│   ├── approval_rate.py           # 不动
│   ├── model_v2_ks.py             # 【删】被 model_ks.py 取代
│   ├── collection_recovery_rate.py # 不动（仅补 YAML 声明）
│   # 8 个新 + 1 个改造：
│   ├── overdue_rate_m1.py
│   ├── reject_rate.py
│   ├── apply_count.py
│   ├── customer_count.py
│   ├── new_customer_count.py
│   ├── collection_case_count.py
│   ├── model_ks.py                # 【新】通用化原 model_v2_ks
│   ├── model_psi.py
│   └── __init__.py                # 注册 COMPOSERS dict（含 model_v2_ks → model_ks 临时双名）
└── ground_truth/
    └── manifest.yml               # 【扩】20 → 48 条 entries（净增 28）

xs_abi/semantic/
└── models.py                      # 【扩】Dimension 加 expression: str | None 字段

xs_abi/app/components/
└── result_chart.py                # 【扩】+ pie/funnel/bignumber + bar stack mode

xs_abi/agents/
├── viz_picker.py                  # 【扩】+ 4 条新规则
├── prompts/viz_picker.j2          # 【扩】候选枚举从 4 → 8
└── sql_composer.py                # 【扩】_SCHEMA_DDL 加新 10 张表节选
```

### 2.2 关键架构决定

1. **审批 + 风控合一个 YAML（`credit_application.yml`）**：4 张表（apply/score/decision/feature）+ monitor 都是同一笔申请的不同观测层（join key 都是 apply_id 或同一笔申请的下游），分文件反而割裂语义。模型监控不单独成域，合并避免文件过细。

2. **派生维度（age_bin / term_bin）走 YAML expression 字段而非物化列**：
   - `Dimension.expression: str | None = None` 是对 schema 的小扩展（向后兼容，无 expression 时照旧）
   - `_builder.py::build_sql` 检测 expression 时优先用 expression 替代字段名
   - 替代方案 B（造数加列）违反"不重新造数"硬底线；替代方案 C（composer 内特殊处理）破坏单一 SOT

3. **`model_v2_ks` → `model_ks` 改造采用临时双名兼容**：
   - 一个版本周期内 `__init__.py` 同时保留 `"model_v2_ks": _model_ks` 别名
   - 跑一次完整 verify + cassette 重录通过后，下版删除别名
   - 避免老 cassette / 老 YAML 引用一次性挂掉

4. **3 个仅 YAML 声明的 C 路径 metric**（avg_loan_amount / strategy_hit_rate / model_auc）：
   - YAML 写 `certified: false`（沿用现有字段语义；不新加 `compose_path` 字段最小化 schema 改动）
   - `COMPOSERS` 不注册 → `compose_a()` 抛 `KeyError` → orchestrator 现有降级逻辑接管 → C 路径 LLM 看到 YAML 上下文自由生成 SQL

5. **删一个无用 join**：现有 `loan_to_apply`（cust_id many_to_many）会笛卡尔积爆炸且当前没 metric 用到；删除前确认现有 4 个 metric 没依赖。

## 3. 5 个 YAML 文件的 schema 骨架

### 3.1 datasources 分布

| YAML 文件 | 含表 |
|---|---|
| `asset_quality.yml`（扩）| dws_loan_daily_snapshot, dwd_loan_apply, **+ dwd_repayment_record** |
| `customer.yml` | dim_customer, dim_customer_tag |
| `product.yml` | dim_product |
| `credit_application.yml` | dwd_loan_apply（**与 asset_quality 共享**，description 注明）, dwd_model_score, dwd_strategy_decision, dwd_feature_value, dws_model_monitor_daily |
| `collection.yml` | dwd_collection_case, dwd_collection_action |

字段声明遵循现有 `asset_quality.yml` 风格（每字段 `name/type/description`）；高基数字段（city/province/feature_name/strategy_name/rule_hit）`type: categorical` 但 `values: []`，让 LLM 用模糊匹配处理。

### 3.2 dimensions（15 个新）

**asset_quality.yml（扩）**：
| 名 | source | type | values |
|---|---|---|---|
| `loan_status` | dws_loan_daily_snapshot.loan_status | categorical | NORMAL/OVERDUE/CHARGED_OFF/CLOSED |
| `repayment_type` | dwd_repayment_record.repayment_type | categorical | normal / early / partial / overdue（造数侧实际枚举确认）|

**customer.yml**：
| 名 | source | type | values |
|---|---|---|---|
| `age_bin` | dim_customer.age（**派生**, expression）| categorical | <25 / 25-35 / 35-45 / 45-55 / 55+ |
| `gender` | dim_customer.gender | categorical | M / F / OTHER |
| `province` | dim_customer.province | categorical | values: []（高基数）|
| `city` | dim_customer.city | categorical | values: []（高基数）|
| `income_level` | dim_customer.income_level | categorical | low / mid / high |
| `credit_score_bin` | dim_customer.credit_score_bin | categorical | 1/2/3/4/5 |
| `tag_group` | dim_customer_tag.tag_group | categorical | 造数侧实际枚举 |

**product.yml**：
| 名 | source | type | values |
|---|---|---|---|
| `product_category` | dim_product.product_category | categorical | 造数侧实际 |
| `term_bin` | dim_product.term_months（**派生**, expression）| categorical | 短期(<12) / 中期(12-36) / 长期(>36) |

**credit_application.yml**：
| 名 | source | type | values |
|---|---|---|---|
| `model_name` | dws_model_monitor_daily.model_name | categorical | model_v1 / model_v2 / model_v3 |
| `score_bin` | dwd_model_score.score_bin | categorical | 1-5 |
| `strategy_name` | dwd_strategy_decision.strategy_name | categorical | values: [] |
| `decision` | dwd_strategy_decision.decision | categorical | APPROVE / REJECT / MANUAL_REVIEW |
| `feature_name` | dwd_feature_value.feature_name | categorical | values: [] |

**collection.yml**：
| 名 | source | type | values |
|---|---|---|---|
| `enter_stage` | dwd_collection_case.enter_stage | categorical | M1 / M2 / M3 / M3+ |
| `exit_reason` | dwd_collection_case.exit_reason | categorical | recovered / written_off / escalated / pending |
| `action_type` | dwd_collection_action.action_type | categorical | call / sms / letter / visit |

**派生维度示例**（age_bin 在 customer.yml）：
```yaml
- name: age_bin
  label: 年龄段
  synonyms: [年龄段, 年龄分布, 年龄分组]
  source:
    datasource: dim_customer
    expression: |
      CASE WHEN age < 25 THEN '<25'
           WHEN age < 35 THEN '25-35'
           WHEN age < 45 THEN '35-45'
           WHEN age < 55 THEN '45-55'
           ELSE '55+' END
  type: categorical
  values:
    - { value: '<25', label: 25岁以下 }
    - { value: '25-35', label: '25-35岁' }
    - { value: '35-45', label: '35-45岁' }
    - { value: '45-55', label: '45-55岁' }
    - { value: '55+', label: 55岁以上 }
```

`xs_abi/semantic/models.py::Dimension.source` 当前是 `{datasource, field}`，扩为允许 `{datasource, field?, expression?}`（field 与 expression 二选一）。

### 3.3 joins（7 个新 + 1 个删）

```yaml
joins:
  # asset_quality 域内
  - name: loan_to_repayment
    from: { datasource: dws_loan_daily_snapshot, field: loan_id }
    to:   { datasource: dwd_repayment_record, field: loan_id }
    type: one_to_many

  # asset_quality ↔ customer
  - name: loan_to_customer
    from: { datasource: dws_loan_daily_snapshot, field: cust_id }
    to:   { datasource: dim_customer, field: cust_id }
    type: many_to_one

  # asset_quality ↔ product
  - name: loan_to_product
    from: { datasource: dws_loan_daily_snapshot, field: product_type }
    to:   { datasource: dim_product, field: product_type }
    type: many_to_one

  # customer ↔ tag
  - name: customer_to_tag
    from: { datasource: dim_customer, field: cust_id }
    to:   { datasource: dim_customer_tag, field: cust_id }
    type: one_to_many

  # credit_application 域内
  - name: apply_to_score
    from: { datasource: dwd_loan_apply, field: apply_id }
    to:   { datasource: dwd_model_score, field: apply_id }
    type: one_to_many

  - name: apply_to_decision
    from: { datasource: dwd_loan_apply, field: apply_id }
    to:   { datasource: dwd_strategy_decision, field: apply_id }
    type: one_to_one

  # collection
  - name: case_to_action
    from: { datasource: dwd_collection_case, field: case_id }
    to:   { datasource: dwd_collection_action, field: case_id }
    type: one_to_many

  - name: case_to_loan
    from: { datasource: dwd_collection_case, field: loan_id }
    to:   { datasource: dws_loan_daily_snapshot, field: loan_id }
    type: many_to_one
```

**删**：现有 `loan_to_apply`（cust_id many_to_many） — 笛卡尔积爆炸风险且无 metric 依赖；删前 `grep -r "loan_to_apply"` 确认。

### 3.4 顶层 business_rules（每 YAML 至少 2-3 条）

**asset_quality.yml**（扩）：
- `rule_repayment_period` — "每笔贷款的还款流水按 period_no 排序代表期次"

**customer.yml**：
- `rule_active_customer` — "活跃客户 = 当期内有放款或还款记录的 cust_id（PoC 不实现 active_customer_count，但保留定义供 C 路径 LLM 参考）"
- `rule_age_bin_definition` — "年龄段口径：<25 / 25-35 / 35-45 / 45-55 / 55+ 共 5 段"
- `rule_register_window` — "新客获取统计以 register_date 落在统计期内为准"

**product.yml**：
- `rule_product_category_mapping` — "CC→信用卡类 / CL→消费金融类 / AUTO→抵押类（PoC 简化）"

**credit_application.yml**：
- `rule_score_latest` — "一笔申请有多个模型评分时，按 model_name 分别取最新 score_date"
- `rule_decision_final` — "decision 字段是最终结论；rule_hit IS NULL 表示走默认决策"
- `rule_psi_threshold` — "PSI <0.1 稳定 / 0.1-0.25 警戒 / >0.25 漂移；KS <0.2 弱 / 0.2-0.3 中 / >0.3 强"

**collection.yml**：
- `rule_recovery_definition` — "exit_reason='recovered' 视为完全催回（PoC 简化为 0/1，无 partial）"
- `rule_stage_transition` — "M1→M2→M3→M3+ 单向流转；exit_reason='escalated' 表示升级到下一 stage"

### 3.5 全局歧义说明

每个 YAML 顶层 `business_rules` 段写明（业务侧术语在跨 metric 时的统一口径，避免 LLM 在 C 路径误用）：
- "不良率" — 零售=M3+，对公=M6+；本 PoC 默认 M3+
- "客户" — 默认 cust_id 唯一计数（dim_customer），非"持有 X 产品的客户"
- "渠道" — apply 和 loan 同义，按业务全周期一致
- "审批" — apply_status='APPROVED' 算通过；'PENDING' 在所有率指标中不计入分母

## 4. 12 个 metric 详细定义

### 4.1 asset_quality.yml（扩 +2: overdue_rate_m1 + avg_loan_amount）

**⭐ overdue_rate_m1**（A 路径）
- type: ratio
- numerator: `SUM(CASE WHEN overdue_days >= 30 THEN principal_balance ELSE 0 END)`
- denominator: `SUM(principal_balance)`
- table: `dws_loan_daily_snapshot`
- default_filters: `loan_status IN ('NORMAL', 'OVERDUE')`
- valid_dimensions: product_type, channel, region, stat_date, loan_status
- synonyms: M1逾期率, M1+逾期率, 30+逾期率, 30天以上逾期率
- ambiguity_flags: "早期逾期率" → 可能 M1 也可能 FPD30（澄清）
- business_rules: "分母剔除已核销（CHARGED_OFF）"

**`avg_loan_amount`**（C 路径，仅 YAML，certified: false）
- type: simple
- sql: `AVG(loan_amount)`
- table: `dws_loan_daily_snapshot`
- default_filters: `stat_date = disbursement_date`
- valid_dimensions: product_type, channel, region, stat_date
- synonyms: 户均放款, 平均放款, 平均借款, 户均贷款金额
- business_rules: "户均金额波动大，业务上常用中位数辅助；本 metric 仅返回均值"

### 4.2 credit_application.yml（新 6: reject_rate / apply_count / strategy_hit_rate / model_ks / model_psi / model_auc）

**⭐ reject_rate**（A 路径）
- type: ratio
- numerator: `SUM(CASE WHEN apply_status='REJECTED' THEN 1 ELSE 0 END)`
- denominator: `SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END)`
- table: `dwd_loan_apply`
- valid_dimensions: product_type, channel, apply_date
- synonyms: 拒绝率, 审批拒绝率, 不通过率, 拒批率
- business_rules: "分母排除 PENDING（与 approval_rate 同口径）；reject_rate + approval_rate ≠ 1（PENDING 不计）"

**⭐ apply_count**（A 路径）
- type: simple
- sql: `COUNT(*)`
- table: `dwd_loan_apply`
- valid_dimensions: product_type, channel, apply_status, apply_date
- valid_grains: day, week, month, quarter, year
- synonyms: 申请笔数, 申请量, 进件量, 进件数
- business_rules: "包含 PENDING；如需排除用 dim+filter 主动指定"

**`strategy_hit_rate`**（C 路径）
- type: ratio
- numerator: `SUM(CASE WHEN rule_hit IS NOT NULL THEN 1 ELSE 0 END)`
- denominator: `COUNT(*)`
- table: `dwd_strategy_decision`
- valid_dimensions: strategy_name, decision, decision_date
- synonyms: 策略命中率, 规则命中率
- business_rules: "rule_hit IS NULL 表示走默认决策；通常按 strategy_name 拆分单独看"

**⭐ model_ks**（A 路径，**改造原 model_v2_ks**）
- type: simple
- sql: `AVG(ks)`（聚合时不报错的占位；通常单 model_name × stat_date 一条）
- table: `dws_model_monitor_daily`
- default_filters: 无（不再硬编 model_v2）
- valid_dimensions: model_name, stat_date
- valid_grains: day, week, month
- synonyms: KS, KS值, K-S统计量, 模型KS
- business_rules: "KS <0.2 弱 / 0.2-0.3 中 / >0.3 强；默认 model_name 不指定时返回全部模型 KS 时序"

**⭐ model_psi**（A 路径）
- type: simple
- sql: `AVG(psi)`
- table: `dws_model_monitor_daily`
- valid_dimensions: model_name, stat_date
- synonyms: PSI, 模型PSI, 漂移指标, 群体稳定性指标
- business_rules: "PSI <0.1 稳定 / 0.1-0.25 警戒 / >0.25 漂移"

**`model_auc`**（C 路径）
- type: simple
- sql: `AVG(auc)`
- table: `dws_model_monitor_daily`
- valid_dimensions: model_name, stat_date
- synonyms: AUC, AUC值, ROC AUC, 模型AUC
- business_rules: "AUC <0.7 弱 / 0.7-0.85 中 / >0.85 强"

### 4.3 customer.yml（新 2: customer_count / new_customer_count）

**⭐ customer_count**（A 路径）
- type: simple
- sql: `COUNT(DISTINCT cust_id)`
- table: `dim_customer`
- time_col: `register_date`
- valid_dimensions: age_bin, gender, province, city, income_level, credit_score_bin, register_date, tag_group
- synonyms: 客户数, 客户人数, 用户数, 客户规模
- ambiguity_flags: "活跃客户数" → 业内多种定义（澄清）
- business_rules: "默认按 register_date <= 统计日 计入存量；不剔除注销客户（造数无注销字段）"

**⭐ new_customer_count**（A 路径）
- type: simple
- sql: `COUNT(*)`
- table: `dim_customer`
- time_col: `register_date`
- valid_dimensions: age_bin, gender, province, city, income_level, register_date
- synonyms: 新客数, 新注册客户, 新增用户数, 拉新数
- business_rules: "以 register_date 落在统计期为准"

### 4.4 product.yml（**0 metric** — 仅 datasource + 维度）

`product.yml` 不贡献 metric（12 个新 metric 全部分布在另外 4 个域 YAML 里）。文件价值是声明 dim_product 表 + product_category / term_bin 维度 + `rule_product_category_mapping` 业务规则，让其他域的 metric 可以通过 `loan_to_product` join 拿到产品维度信息。

### 4.5 collection.yml（补 1 + 新 2: collection_recovery_rate 仅补 YAML / collection_case_count）

**⭐ collection_recovery_rate**（**A 路径，补 YAML 声明，composer 已存在不动**）
- type: ratio
- numerator: `SUM(CASE WHEN exit_reason='recovered' THEN 1 ELSE 0 END)`
- denominator: `COUNT(*)`
- table: `dwd_collection_case`
- time_col: `enter_date`
- valid_dimensions: enter_stage, product_type, enter_date
- synonyms: 催回率, 催收成功率, 回款率
- business_rules: "exit_reason='recovered' 视为完全催回（PoC 简化为 0/1）；exit_reason='escalated' 升级下一 stage 不计入催回"

**⭐ collection_case_count**（A 路径）
- type: simple
- sql: `COUNT(*)`
- table: `dwd_collection_case`
- time_col: `enter_date`
- valid_dimensions: enter_stage, product_type, enter_date
- synonyms: 催收数, 催收案件量, 入催数
- business_rules: "以 enter_date 落在统计期为准"

## 5. 工程层

### 5.1 9 个 A composer 清单

每个 < 30 LOC，复用现有 `_builder.py::build_sql`。

| # | composer 文件 | 复杂度 | 实现要点 |
|---|---|---|---|
| 1 | `overdue_rate_m1.py` | 低 | 复制 m3，`overdue_days >= 30` |
| 2 | `reject_rate.py` | 低 | 复制 approval_rate，case='REJECTED' |
| 3 | `apply_count.py` | 低 | `COUNT(*)`, table=dwd_loan_apply |
| 4 | `customer_count.py` | 中 | `COUNT(DISTINCT cust_id)`，需派生 dim age_bin 处理（依赖 `_builder.py` expression 扩展）|
| 5 | `new_customer_count.py` | 低 | `COUNT(*)`, time_col=register_date |
| 6 | `collection_case_count.py` | 低 | `COUNT(*)`, time_col=enter_date |
| 7 | `collection_recovery_rate.py` | — | **不动**（仅补 YAML）|
| 8 | `model_ks.py` | 高 | breaking change，详见 5.2 |
| 9 | `model_psi.py` | 低 | 复制 model_ks，agg=AVG(psi) |

### 5.2 `model_v2_ks` → `model_ks` breaking change

5 处改动 + 1 处兼容缓冲：

1. **新建** `xs_abi/data/metrics/model_ks.py`：`agg_expr=AVG(ks)`, `valid_dimensions=("model_name",)`, `valid_filter_keys=("model_name",)`，**无 default_model 注入**
2. **删** `xs_abi/data/metrics/model_v2_ks.py`
3. **改** `xs_abi/data/metrics/__init__.py`：
   ```python
   from xs_abi.data.metrics.model_ks import compose as _model_ks
   COMPOSERS = {
     ...
     "model_ks": _model_ks,
     "model_v2_ks": _model_ks,  # 临时双名兼容，下版删
   }
   ```
4. **改** `data/ground_truth/manifest.yml`：现有 2 条 `metric: model_v2_ks` 改 `metric: model_ks` + `filters` 加 `model_name: model_v2`
5. **改** `xs_abi/data/manifest.py::generate_manifest`：对应 metric 名改 + filters 注入
6. **重录** Phase 4a UAT cassette 中的 model_v2 KS 题（如有）

### 5.3 `_builder.py` 派生 dim expression 字段扩展

修改 `xs_abi/data/metrics/_builder.py::build_sql`：

```python
# 现有：
for dim in intent.dimensions:
    if dim not in spec.valid_dimensions:
        raise UnsupportedDimensions(...)
    selects.append(dim)
    group_cols.append(dim)

# 改为（伪代码）：
for dim in intent.dimensions:
    if dim not in spec.valid_dimensions:
        raise UnsupportedDimensions(...)
    expr = spec.dim_expressions.get(dim, dim)  # 派生 dim 用 expression，否则原字段名
    selects.append(f"{expr} AS {dim}")
    group_cols.append(dim)  # GROUP BY 用别名
```

`MetricSpec` 加可选字段：
```python
dim_expressions: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
```

`xs_abi/semantic/models.py::Dimension.source`：从 `{datasource, field}` 扩为允许 `{datasource, field?, expression?}`，二选一：
```python
class DimensionSource(BaseModel):
    datasource: str
    field: str | None = None
    expression: str | None = None

    @model_validator(mode='after')
    def check_field_or_expression(self):
        if not self.field and not self.expression:
            raise ValueError(...)
        return self
```

YAML loader（语义层）解析 dimension 时把 expression 提到 metric composer 用的 `MetricSpec.dim_expressions` 上 —— 实现细节延 plan 阶段细化。

### 5.4 manifest 同步（净新增 28 条）

| metric | 改造后该 metric 总 entry 数 | 净新增 | 切片 |
|---|---|---|---|
| `overdue_rate_m1` | 3 | +3 | 总体 + CL + AUTO |
| `reject_rate` | 4 | +4 | 4 个月 |
| `apply_count` | 4 | +4 | 4 个月 |
| `customer_count` | 5 | +5 | 总数 + 4 个 age_bin（验证派生 dim）|
| `new_customer_count` | 4 | +4 | 4 个月 |
| `collection_recovery_rate` | 3 | 0 | 现有 3 条不变 |
| `collection_case_count` | 3 | +3 | 3 个 stage |
| `model_ks` | 4 | +2 | model_v2 现有 2 条改名（不计新）+ model_v1 / model_v3 各 1 条新 |
| `model_psi` | 3 | +3 | 3 个 stat_date（覆盖造数 PSI 漂移区间）|
| **小计** | — | **+28** | |

**manifest 总数** 当前 20 → 改造后 48 条。`xs_abi/data/manifest.py::generate_manifest` 加 ~10 个新 generator block。

### 5.5 测试策略

- **per-composer 单测**：`tests/test_metric_<name>.py`，每 composer 4-5 case（默认 / 单维拆 / 时间区间 / 无效 dim 拒绝 UnsupportedDimensions）
- **集成 verify**：`tests/test_data_verify.py` 已有，跑 48/48 通过
- **造数回归**：`pytest -m slow tests/test_data_build.py` 不变
- **预计新增单测**：~40 case
- **vcr cassette 重录**：5 个现有 + 改造 model_ks 那一题
- **派生 dim 的 SQL 行为单测**：customer_count by age_bin 验证 GROUP BY CASE expression 在 DuckDB 工作正常

### 5.6 非 A 路径 metric 的处理

3 个 `certified: false` metric（avg_loan_amount / strategy_hit_rate / model_auc）：
- YAML 写 `certified: false`
- `COMPOSERS` 不注册
- `compose_a()` 抛 `KeyError` → orchestrator 现有降级 C 路径逻辑接管
- C 路径 LLM 看到 YAML schema + business_rules 上下文（`sql_composer.py::_SCHEMA_DDL` 扩展段会暴露相关表）

## 6. 前端图表扩展

### 6.1 result_chart.py 改造

7 种图表（4 → 7 + 1 个 bar 形态）：

```python
if   chart_type == "kpi":           return _kpi_option(...)
elif chart_type == "bignumber":     return _bignumber_option(...)        # 新
elif chart_type == "line":          return _line_option(...)
elif chart_type == "bar":           return _bar_option(..., stacked=False)
elif chart_type == "bar_stacked":   return _bar_option(..., stacked=True) # 新（bar mode）
elif chart_type == "pie":           return _pie_option(...)               # 新
elif chart_type == "funnel":        return _funnel_option(...)            # 新
elif chart_type == "table":         return _table_option(...)
```

**ECharts option 模板要点**（每种 ~30 LOC）：
- `bignumber`：大字号数字（默认 32px）+ 千分位/万/亿单位自动缩放；横向布局
- `pie`：环形图（不实心），中心总数；最大块在 12 点起始；图例右侧
- `funnel`：从大到小排序；显示流失率；颜色梯度
- `bar_stacked`：现有 `_bar_option` + `stack: 'total'`

### 6.2 viz_picker.py 4 条新规则

`xs_abi/agents/viz_picker.py::pick_viz` 在现有规则前插：

```python
def _rule_pie(columns, rows):
    """单维 + 1 数值 + 行数 ≤ 10 → pie"""
    if len(columns) == 2 and len(rows) <= 10:
        first_col_dim = columns[0]
        if first_col_dim in {"product_type", "channel", "region", "gender",
                              "income_level", "age_bin", "credit_score_bin",
                              "tag_group", "exit_reason"} and rows:
            return ("pie", _pie_option(columns, rows))

def _rule_funnel(columns, rows):
    """stage 类维度 + 单数值 → funnel"""
    if len(columns) == 2 and rows:
        if columns[0] in {"enter_stage", "decision", "apply_status", "exit_reason"}:
            return ("funnel", _funnel_option(columns, rows))

def _rule_bar_stacked(columns, rows):
    """二维拆分（dim×dim×value）→ bar_stacked"""
    if len(columns) == 3 and rows:
        return ("bar_stacked", _bar_option(columns, rows, stacked=True))

def _rule_bignumber(columns, rows):
    """单值 + 上一周期同切片提供 → bignumber（PoC 阶段保守 — 仅 LLM 兜底偶尔触发）"""
    if len(rows) == 1 and len(columns) >= 2 and "prev" in columns[-1]:
        return ("bignumber", _bignumber_option(columns, rows))
```

**LLM 兜底**：`viz_picker.j2` prompt 候选枚举从 4 → 8（kpi / bignumber / line / bar / bar_stacked / pie / funnel / table），每种加"何时选"说明。

### 6.3 bignumber 同/环比的 PoC 取舍（选项 A）

PoC 阶段不做对比期 SQL 双跑。`bignumber` 退化为大字号 KPI；不做真实同/环比。等 demo 后或 Phase 4f 再做对比期。

### 6.4 测试

- `tests/test_result_chart.py` 扩 4 个新图表的 option dict 关键字段断言
- `tests/test_viz_picker.py` 扩 4 条规则的命中测 + 不命中降级测
- 浏览器手测：每域 1-2 metric + 4 个图表各 1 例

## 7. 实施任务拆分

### 7.1 10 个 Milestone

| # | Milestone | 工时 | 依赖 |
|---|---|---|---|
| **M1a** | 补 `collection_recovery_rate` YAML 占位 | 0.5h | 无 |
| **M1b** | `_builder.py` + `semantic/models.py` 扩 expression 字段 | 0.5d | 无 |
| **M2** | 5 个 YAML 文件骨架（datasources + dimensions + joins + 顶层 rules） | 1.5d | M1b |
| **M3** | 12 个 metric 的 YAML 声明（含 9 A + 3 C） | 1d | M2 |
| **M4** | `model_v2_ks` → `model_ks` 改造（含 manifest 同步 + 临时双名 + cassette） | 1d | M3 |
| **M5** | 7 个全新 A composer + 单测（不含 model_ks 在 M4 处理；不含 collection_recovery_rate 已存在） | 2d | M3, M1b |
| **M6** | manifest.yml 新增 28 条 entries + verify 48/48 | 0.5d | M5 |
| **M7** | 前端 4 图表扩展 + viz_picker 规则 | 1d | 无（独立并行）|
| **M8** | `sql_composer.py::_SCHEMA_DDL` 扩 + cassette 重录 | 0.5d | M3 |
| **M9** | 端到端 UAT（每域 2 题 + 4 图表手测） | 1d | M4-M8 |
| **M10** | README + 顶部进度 + 提交 | 0.5d | M9 |

### 7.2 关键路径

```
M1a (30min)──┐
M1b (0.5d)──┴──> M2 (1.5d) ──> M3 (1d) ──┬──> M4 (1d) ──> M6 (0.5d) ──┐
                                          ├──> M5 (2d) ─────────────────┼──> M9 (1d) ──> M10 (0.5d)
                                          └──> M8 (0.5d) ───────────────┤
M7 (1d, 完全独立) ──────────────────────────────────────────────────────┘
```

关键路径：M1a + M1b → M2 → M3 → M5 → M9 → M10 = **6.5 工作日**；M5 与 M4/M6/M7/M8 并行；保守排 7 天含 buffer。

### 7.3 推荐排期

| 工作日 | 主线 | 副线 |
|---|---|---|
| **D1** | M1a 上午 + M1b 下午 | — |
| **D2** | M2 全天 | M7 启动 |
| **D3** | M2 完 + M3 启动 | M7 完 |
| **D4** | M3 完 + M5/M4/M8 启动 | — |
| **D5** | M5 主体 + M4 完 + M8 完 | — |
| **D6** | M5 完 + M6 全部 | — |
| **D7** | M9 + M10 | — |

### 7.4 风险点

| # | 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|---|
| 1 | `_builder.py` 加 expression 破坏现有 6 metric 测试 | 中 | M1b 阻塞 | 改完先跑 `pytest tests/test_metric_*.py` 全绿才往下 |
| 2 | C 路径 LLM prompt schema_ddl 扩 1.5x，token 超限 | 中 | M8 失败 | 保留按表节选 DDL；超 1500 tokens 时只暴露 LinkedMetric.target_table 周围 schema |
| 3 | 派生 dim age_bin GROUP BY CASE 在 DuckDB 优化器问题 | 低 | M5 customer_count 单测挂 | 实测验证；fallback 用 subquery 物化 |
| 4 | `model_v2_ks` 改造影响现有 Phase 4a UAT cassette | 中 | M4 cassette 失败 | 改造时同步重录 |
| 5 | manifest 28 条新 entries 计算结果偏离预期（造数 bug 暴露） | 中 | M6 阻塞 | 每条 entry 写完跑单题 verify，发现偏差回造数 rules 调，不强行容差兜 |
| 6 | 前端 funnel 图配置复杂 | 低 | M7 拖延 | echarts funnel 官方 type；预留 0.5d buffer |

### 7.5 验收清单

- [ ] `xs-abi schema lint` 5 个 YAML 全过
- [ ] `pytest -v` 全绿（现有 281 + 新增 ≥ 9 个测试 ≥ 290 通过）
- [ ] `pytest -m llm_real` 5 cassette 重放全绿（含 model_v2 KS 已重录）
- [ ] `xs-abi data verify` 48/48 全过
- [ ] 12 个 metric 浏览器各跑 1 题成功
- [ ] 4 个新图表（pie / funnel / bar_stacked / bignumber）各显示 1 例
- [ ] 顶部进度 quote 加 "Phase 4c ✓ 语义指标库扩充"
- [ ] README 业务表清单段标注 12 张表都进语义层

## 附录 A: Brainstorm 决策追溯

记录 brainstorm 阶段 4 个关键决策点及答案：

| Q | 问题 | 答案 |
|---|---|---|
| **Q1** | 战略层方向（A 讲故事 / B 数量铺开 / C 现有维度深化 / D 平衡）| **方向修正为"对齐"** —— 用户澄清不是单纯讲故事，是在现有数据库内最大化语义层覆盖 |
| **Q2** | 对齐深度档（A 极简 / B 中等 / C 全面）| **B 中等对齐 → C 留作后续增量** |
| **Q3** | 12 个 metric 名单 + 哪些进 A 路径 | **总数 12（砍 contact_success_rate）；A composer 9 个；model_v2_ks → model_ks breaking change 同意；前端为 COUNT 类 metric 补图表类型** |
| **Q4** | 前端图表加哪些 | **4 个：pie / funnel / bar_stacked / bignumber**（gauge / heatmap / scatter 不进 PoC）|

后续 6 段设计逐段确认，无 challenge 或修改请求。

## 附录 B: Phase 命名说明

2026-04-28 调整命名：

| 旧 | 新 | 说明 |
|---|---|---|
| Phase 4c (Benchmark + Golden SQL) | **Phase 4e**（推后）| 准确率工程内务，推到 demo 前压测窗口 |
| — | **Phase 4c (语义指标库扩充)**（本文档）| 承接 4b，demo 主线工作 |

路线图变更后：
- Phase 4a ✓ A 路径扩展
- Phase 4b ✓ Validator + Refiner + 错误 UX
- **Phase 4c ⏳ 语义指标库扩充**（本期）
- Phase 4d ⏳ Critic agent（PII 误匹配等）
- Phase 4e ⏳ Benchmark 30 题 + Golden SQL 库（推后）
