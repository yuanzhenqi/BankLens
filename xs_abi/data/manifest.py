"""Ground Truth Manifest 生成器.

从 DuckDB 文件读出已知指标的实际值，输出为 YAML 文件作为 Task 17 verify 的标准答案.
manifest 中每条记录是 {metric, filters, expected_value, tolerance}.

设计原则：
- 每条记录的 metric 名应对应一个语义层指标或 well-known 业务指标.
- filters 是简单的 dict（stat_date / month / product_type / enter_stage 等），
  Task 17 会按 metric 名查表找到 SQL 模板，把 filters 代入.
- tolerance 视乎 metric 的尺度：率 0.001-0.005，金额 1.0，KS 0.02 等.

Phase 1 简化备注（见 Task 14 review）：
- escalated 案件的 recovered_amount=0 不参与 collection_recovery_rate 计算
- recovery 是全额或 0（无 partial settlement）
- FPD 指标暂未生成（hazard mob=0 = 0），manifest 不含
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, ConfigDict, Field

from xs_abi.data.metric_sql import METRIC_SQL


class ManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str
    filters: dict[str, str]
    expected_value: float
    tolerance: float = Field(gt=0)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data_version: str
    seed: int
    generated_at: str
    known_values: list[ManifestEntry]


def generate_manifest(db_path: Path, output_path: Path, seed: int) -> None:
    con = duckdb.connect(str(db_path), read_only=True)
    known_values: list[dict] = []

    # === M3+ 逾期率（3 个切片：总体 + CL + AUTO）===
    target_date = "2026-03-31"
    for filters in [
        {"stat_date": target_date},
        {"stat_date": target_date, "product_type": "CL"},
        {"stat_date": target_date, "product_type": "AUTO"},
    ]:
        sql = METRIC_SQL["overdue_rate_m3"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "overdue_rate_m3",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.003,
        })

    # === 新增放款金额（4 个月，确保 >= 20 总条目）===
    for month in ["2025-07", "2025-10", "2025-11", "2025-12"]:
        filters = {"month": month}
        sql = METRIC_SQL["new_loan_amount"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "new_loan_amount",
            "filters": filters,
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })

    # === 在贷余额（4 个月末）===
    for month_end in ["2025-09-30", "2025-12-31", "2026-01-31", "2026-03-31"]:
        filters = {"stat_date": month_end}
        sql = METRIC_SQL["principal_balance"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "principal_balance",
            "filters": filters,
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })

    # === 审批通过率（4 个月）===
    # 分母排除 PENDING，匹配 YAML business_rule "通过率统计排除 apply_status = 'PENDING' 的在途申请"
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        filters = {"month": month}
        sql = METRIC_SQL["approval_rate"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "approval_rate",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.005,
        })

    # === KS 衰减（model_v2 既有 2 个切片改名 + 加 model_v1/v3 各 1 个）===
    for d in ["2025-12-31", "2026-03-31"]:
        filters = {"stat_date": d, "model_name": "model_v2"}
        sql = METRIC_SQL["model_ks"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "model_ks",
            "filters": filters,
            "expected_value": round(float(val), 4),
            "tolerance": 0.02,
        })
    # model_v3 现在真实有数据（Phase 4g scores.py 多模型支持），必须有切片
    filters_v3 = {"stat_date": "2026-03-31", "model_name": "model_v3"}
    sql = METRIC_SQL["model_ks"](filters_v3)
    row = con.execute(sql).fetchone()
    val = row[0] if row and row[0] is not None else 0.0
    known_values.append({
        "metric": "model_ks",
        "filters": filters_v3,
        "expected_value": round(float(val), 4),
        "tolerance": 0.02,
    })
    # model_v1 稳定，继续 try/except（DEPRECATED 状态，monitor 仍有数据）
    for model in ["model_v1"]:
        filters = {"stat_date": "2026-03-31", "model_name": model}
        try:
            sql = METRIC_SQL["model_ks"](filters)
            row = con.execute(sql).fetchone()
            val = row[0] if row and row[0] is not None else None
        except Exception:
            val = None
        if val is None:
            continue
        known_values.append({
            "metric": "model_ks",
            "filters": filters,
            "expected_value": round(float(val), 4),
            "tolerance": 0.02,
        })

    # === 催收催回率（按 stage）===
    for stage in ["M1", "M2", "M3"]:
        filters = {"enter_stage": stage}
        sql = METRIC_SQL["collection_recovery_rate"](filters)
        row = con.execute(sql).fetchone()
        val = row[0] if row and row[0] is not None else 0.0
        known_values.append({
            "metric": "collection_recovery_rate",
            "filters": filters,
            "expected_value": round(float(val), 4),
            "tolerance": 0.05,  # 案件数量较少，方差大
        })

    # === overdue_rate_m1 (3 切片：总体 + CL + AUTO) ===
    target_date = "2026-03-31"
    for filters in [
        {"stat_date": target_date},
        {"stat_date": target_date, "product_type": "CL"},
        {"stat_date": target_date, "product_type": "AUTO"},
    ]:
        sql = METRIC_SQL["overdue_rate_m1"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "overdue_rate_m1",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.003,
        })

    # === reject_rate (4 个月) ===
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        filters = {"month": month}
        sql = METRIC_SQL["reject_rate"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "reject_rate",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.005,
        })

    # === apply_count (4 个月) ===
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        filters = {"month": month}
        sql = METRIC_SQL["apply_count"](filters)
        val = con.execute(sql).fetchone()[0] or 0
        known_values.append({
            "metric": "apply_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # === customer_count (总数 + 4 个 age_bin 切片) ===
    for filters in [
        {},
        {"age_bin": "<25"},
        {"age_bin": "25-35"},
        {"age_bin": "35-45"},
        {"age_bin": "45-55"},
    ]:
        try:
            sql = METRIC_SQL["customer_count"](filters)
            val = con.execute(sql).fetchone()[0] or 0
        except Exception:
            # age_bin 是派生 dim，不是 filter key —— 当前 shim 不支持，跳过
            continue
        known_values.append({
            "metric": "customer_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # === new_customer_count (4 个月) ===
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        filters = {"month": month}
        sql = METRIC_SQL["new_customer_count"](filters)
        val = con.execute(sql).fetchone()[0] or 0
        known_values.append({
            "metric": "new_customer_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # === collection_case_count (3 个 stage) ===
    for stage in ["M1", "M2", "M3"]:
        filters = {"enter_stage": stage}
        sql = METRIC_SQL["collection_case_count"](filters)
        val = con.execute(sql).fetchone()[0] or 0
        known_values.append({
            "metric": "collection_case_count",
            "filters": filters,
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # === model_psi (3 个 stat_date model_v2) ===
    for d in ["2025-09-30", "2025-12-31", "2026-03-31"]:
        filters = {"stat_date": d, "model_name": "model_v2"}
        sql = METRIC_SQL["model_psi"](filters)
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "model_psi",
            "filters": filters,
            "expected_value": round(float(val), 4),
            "tolerance": 0.05,
        })

    # === vintage_* (3 metric × 2 cell)：vintage SQL 输出多行，
    #     这里跑全表后筛 cohort × mob × segment='all' 单 cell 入 manifest.
    #     verify.py 用同样筛法比对（filters 含 cohort/mob 字符串）. ===
    target_pairs = [
        {"cohort": "2025-01-01", "mob": 12},
        {"cohort": "2025-04-01", "mob": 6},
    ]
    for vmetric in ["vintage_d30plus_rate", "vintage_d7plus_rate", "vintage_d1plus_rate"]:
        try:
            sql = METRIC_SQL[vmetric]({})
            all_rows = con.execute(sql).fetchall()
        except Exception:
            continue
        for tp in target_pairs:
            val = next(
                (r[3] for r in all_rows
                 if r[0].strftime("%Y-%m-%d") == tp["cohort"]
                 and int(r[1]) == tp["mob"]
                 and r[2] == "all"),
                None,
            )
            if val is None:
                continue
            known_values.append({
                "metric": vmetric,
                "filters": {"cohort": tp["cohort"], "mob": str(tp["mob"])},
                "expected_value": round(float(val), 4),
                "tolerance": 0.05,
            })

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

    # first_disbursement_customer_count（4 月）
    for month in ("2025-07", "2025-10", "2026-01", "2026-03"):
        try:
            sql = METRIC_SQL["first_disbursement_customer_count"]({"month": month})
            val = con.execute(sql).fetchone()[0] or 0
        except Exception:
            continue
        known_values.append({
            "metric": "first_disbursement_customer_count",
            "filters": {"month": month},
            "expected_value": float(val),
            "tolerance": 1.0,
        })

    # avg_loan_amount（4 月）
    for month in ("2025-07", "2025-10", "2026-01", "2026-03"):
        try:
            sql = METRIC_SQL["avg_loan_amount"]({"month": month})
            val = con.execute(sql).fetchone()[0] or 0.0
        except Exception:
            continue
        known_values.append({
            "metric": "avg_loan_amount",
            "filters": {"month": month},
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })

    # fpd_d{1,7,30}_rate（总 + CL）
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

    # current_overdue_count（总 + 3 段 stage）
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

    # credit_grant_amount + credit_utilization（总 + 3 product_type）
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

    # credit_grant_count (总数)
    try:
        sql = METRIC_SQL["credit_grant_count"]({})
        val = con.execute(sql).fetchone()[0] or 0
        known_values.append({
            "metric": "credit_grant_count",
            "filters": {},
            "expected_value": float(val),
            "tolerance": 1.0,
        })
    except Exception:
        pass

    con.close()

    manifest = {
        "data_version": "1.0.0",
        "seed": seed,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "known_values": known_values,
    }
    # 验证 schema 合规（确保未来加 entry 时结构正确）
    Manifest.model_validate(manifest)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True))
