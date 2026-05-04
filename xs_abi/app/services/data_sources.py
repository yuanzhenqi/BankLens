"""底表库浏览数据 — 合并 dwm view registry + yml datasources block."""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from pathlib import Path

from xs_abi.data.views import load_registry
from xs_abi.semantic.loader import load_directory

# dwm 衍生字段 description fallback（不在 raw 表里的计算字段）
_DWM_DERIVED_FIELDS_DESC: dict[str, str] = {
    "disbursement_month": "放款月份（YYYY-MM）",
    "disbursement_quarter": "放款季度",
    "apply_month": "申请月份",
    "repay_month": "还款月份",
    "grant_month": "授信月份",
    "age_bin": "年龄段",
    "is_first_loan": "是否首贷",
    "is_first_apply": "是否首次申请",
    "is_currently_overdue": "是否当前在逾",
    "is_flagged": "是否欺诈拦截",
    "is_first_disbursement": "是否首次放款",
    "mob_at_fpd1": "首逾 D1+ 时的 MOB",
    "mob_at_fpd7": "首逾 D7+ 时的 MOB",
    "mob_at_fpd30": "首逾 D30+ 时的 MOB",
    "first_fpd1_date": "首次 D1+ 逾期日期",
    "first_fpd7_date": "首次 D7+ 逾期日期",
    "first_fpd30_date": "首次 D30+ 逾期日期",
    "overdue_stage_basic": "在逾阶段（5 段：M0/M1/M2/M3/M3+）",
    "overdue_stage_fine": "在逾阶段（7 段：M0-M5/M6+）",
    "overdue_balance": "在逾余额",
    "available_amount": "可用额度",
    "utilization_rate": "额度使用率",
    "latest_score": "最新评分",
    "snapshot_date": "快照日期",
    "days_since_disbursement": "距放款天数",
    "mob": "Month on book（账龄月）",
    "interest_rate": "年化利率（APR）",
    "rating_grade": "客户评级（A/B/C/D）",
    "score_bin": "评分段（0-4）",
    "credit_score_bin": "信用分段（0-4）",
}


@dataclass(frozen=True)
class DataSourceField:
    name: str
    type: str = "string"
    description: str = ""


@dataclass(frozen=True)
class DataSourceTable:
    name: str
    layer: str   # "dwm" / "raw"
    description: str
    grain: str
    fields: list[DataSourceField] = dc_field(default_factory=list)


def get_data_sources(
    views_yml: Path = Path("semantic/views/_registry.yml"),
    models_dir: Path = Path("semantic/models"),
) -> list[DataSourceTable]:
    """返回底表库（dwm + raw）合并清单.

    顺序：dwm 在前（按 _registry.yml 顺序），raw 在后（按 name 字母序）。
    跨域重复的 raw 表（如 dwd_loan_apply）只保留第一次出现。
    """
    out: list[DataSourceTable] = []

    # DWM views
    if views_yml.exists():
        registry = load_registry(views_yml)
        for v in registry:
            base_str = ", ".join(v.base_tables[:3])
            if len(v.base_tables) > 3:
                base_str += f"... 共 {len(v.base_tables)}"
            out.append(DataSourceTable(
                name=v.name,
                layer="dwm",
                description=f"宽表（base: {base_str}）" if v.base_tables else "宽表",
                grain="",  # _registry.yml 没存 grain
                fields=[
                    DataSourceField(name=f.name, type=f.type, description="")
                    for f in v.fields
                ],
            ))

    # Raw tables from yml datasources block
    seen_names = {t.name for t in out}
    raw_tables: dict[str, DataSourceTable] = {}
    layer = load_directory(models_dir)
    for d in layer.domains:
        for ds in d.datasources:
            if ds.name in seen_names or ds.name in raw_tables:
                continue
            raw_tables[ds.name] = DataSourceTable(
                name=ds.name,
                layer="raw",
                description=ds.description or "",
                grain=ds.grain or "",
                fields=[
                    DataSourceField(
                        name=f.name,
                        type=f.type,
                        description=f.description or "",
                    )
                    for f in ds.fields
                ],
            )
    out.extend(sorted(raw_tables.values(), key=lambda t: t.name))

    # === dwm 字段 description 汉化（借 raw 同名字段 desc） ===
    field_desc_pool: dict[str, str] = {}
    # 收集所有 raw 表字段的 desc
    for t in out:
        if t.layer != "raw":
            continue
        for f in t.fields:
            if f.description and f.name not in field_desc_pool:
                field_desc_pool[f.name] = f.description

    out2: list[DataSourceTable] = []
    for t in out:
        if t.layer == "dwm":
            new_fields = [
                DataSourceField(
                    name=f.name,
                    type=f.type,
                    description=(
                        f.description
                        or field_desc_pool.get(f.name)
                        or _DWM_DERIVED_FIELDS_DESC.get(f.name, "")
                    ),
                )
                for f in t.fields
            ]
            out2.append(DataSourceTable(
                name=t.name, layer=t.layer,
                description=t.description, grain=t.grain,
                fields=new_fields,
            ))
        else:
            out2.append(t)
    return out2
