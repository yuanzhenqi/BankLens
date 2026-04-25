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
        where = f"stat_date = DATE '{filters['stat_date']}' AND loan_status IN ('NORMAL','OVERDUE')"
        if "product_type" in filters:
            where += f" AND product_type = '{filters['product_type']}'"
        sql = f"""
            SELECT SUM(CASE WHEN overdue_days >= 90 THEN principal_balance ELSE 0 END)
                   / NULLIF(SUM(principal_balance), 0)
            FROM dws_loan_daily_snapshot WHERE {where}
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "overdue_rate_m3",
            "filters": filters,
            "expected_value": round(float(val), 6),
            "tolerance": 0.003,
        })

    # === 新增放款金额（4 个月，确保 >= 20 总条目）===
    for month in ["2025-07", "2025-10", "2025-11", "2025-12"]:
        sql = f"""
            SELECT SUM(loan_amount)
            FROM dws_loan_daily_snapshot
            WHERE stat_date = disbursement_date
              AND strftime(stat_date, '%Y-%m') = '{month}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "new_loan_amount",
            "filters": {"month": month},
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })

    # === 在贷余额（4 个月末）===
    for month_end in ["2025-09-30", "2025-12-31", "2026-01-31", "2026-03-31"]:
        sql = f"""
            SELECT SUM(principal_balance)
            FROM dws_loan_daily_snapshot
            WHERE stat_date = DATE '{month_end}'
              AND loan_status IN ('NORMAL','OVERDUE')
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "principal_balance",
            "filters": {"stat_date": month_end},
            "expected_value": round(float(val), 2),
            "tolerance": 100.0,
        })

    # === 审批通过率（4 个月）===
    # 分母排除 PENDING，匹配 YAML business_rule "通过率统计排除 apply_status = 'PENDING' 的在途申请"
    for month in ["2025-07", "2025-10", "2026-01", "2026-03"]:
        sql = f"""
            SELECT SUM(CASE WHEN apply_status='APPROVED' THEN 1 ELSE 0 END) * 1.0 /
                NULLIF(SUM(CASE WHEN apply_status != 'PENDING' THEN 1 ELSE 0 END), 0)
            FROM dwd_loan_apply
            WHERE strftime(apply_date, '%Y-%m') = '{month}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "approval_rate",
            "filters": {"month": month},
            "expected_value": round(float(val), 6),
            "tolerance": 0.005,
        })

    # === KS 衰减（model_v2，2 个时间点）===
    for d in ["2025-12-31", "2026-03-31"]:
        sql = f"""
            SELECT AVG(ks) FROM dws_model_monitor_daily
            WHERE model_name = 'model_v2' AND stat_date = DATE '{d}'
        """
        val = con.execute(sql).fetchone()[0] or 0.0
        known_values.append({
            "metric": "model_v2_ks",
            "filters": {"stat_date": d},
            "expected_value": round(float(val), 4),
            "tolerance": 0.02,
        })

    # === 催收催回率（按 stage）===
    for stage in ["M1", "M2", "M3"]:
        sql = f"""
            SELECT AVG(CASE WHEN exit_reason = 'recovered' THEN 1.0 ELSE 0.0 END)
            FROM dwd_collection_case
            WHERE enter_stage = '{stage}'
        """
        result = con.execute(sql).fetchone()
        val = result[0] if result and result[0] is not None else 0.0
        known_values.append({
            "metric": "collection_recovery_rate",
            "filters": {"enter_stage": stage},
            "expected_value": round(float(val), 4),
            "tolerance": 0.05,  # 案件数量较少，方差大
        })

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
