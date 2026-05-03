"""根据 result.metric + intent 派生 contextual 控件清单.

Phase 4h M3: Quick Action 后端服务.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from xs_abi.agents.state import ParsedIntent


@dataclass
class QuickAction:
    type: str           # "swap_metric" / "swap_dim" / "toggle_filter" / "swap_granularity"
    group: str          # "阈值" / "分段" / "粒度" / "产品" / "维度"
    label: str          # 显示文字
    intent: ParsedIntent
    is_active: bool


# 阈值切换 family
_FPD_RATE_FAMILY = ("fpd_d1_rate", "fpd_d7_rate", "fpd_d30_rate")
_FPD_COUNT_FAMILY = ("fpd_d1_count", "fpd_d7_count", "fpd_d30_count")


# 维度中文 label 映射（避免依赖 semantic loader）
_DIM_LABELS = {
    "product_type": "产品",
    "channel": "渠道",
    "region": "地区",
    "income_level": "收入层",
    "age_bin": "年龄段",
    "gender": "性别",
    "credit_score_bin": "信用分段",
    "rating_grade": "评级",
    "model_name": "模型",
    "model_version": "模型版本",
    "score_bin": "分数段",
    "fraud_type": "欺诈类型",
    "reason_code": "拒绝原因",
}


def _get_metric_meta(metric_name: str, layer: Any) -> Any | None:
    """从 SemanticLayer 找到 metric 对象（通过遍历 domains）."""
    if not layer or not metric_name:
        return None
    for d in layer.domains:
        for m in d.metrics:
            if m.name == metric_name:
                return m
    return None


def derive_actions(
    current_intent: ParsedIntent,
    current_metric: str,
    layer: Any,
) -> list[QuickAction]:
    """按 metric 类型 + intent 当前状态，派生可点的 quick action."""
    actions: list[QuickAction] = []
    if not current_metric:
        return actions

    metric_obj = _get_metric_meta(current_metric, layer)

    # 1. 阈值切换：fpd 系列
    for siblings in (_FPD_RATE_FAMILY, _FPD_COUNT_FAMILY):
        if current_metric in siblings:
            for sibling in siblings:
                threshold = sibling.split("_")[1].upper()  # D1, D7, D30
                new_intent = current_intent.model_copy(update={"metrics": [sibling]})
                actions.append(QuickAction(
                    type="swap_metric", group="阈值",
                    label=threshold, intent=new_intent,
                    is_active=(sibling == current_metric),
                ))
            break  # 一个 metric 只在一个 family 里

    # 2. 5/7 段切换
    if current_metric in ("current_overdue_count", "overdue_balance"):
        cur_dims = current_intent.dimensions or []
        for label_zh, dim in (("5 段", "overdue_stage_basic"), ("7 段", "overdue_stage_fine")):
            new_dims = [d for d in cur_dims if d not in ("overdue_stage_basic", "overdue_stage_fine")]
            new_dims.append(dim)
            new_intent = current_intent.model_copy(update={"dimensions": new_dims})
            actions.append(QuickAction(
                type="swap_dim", group="分段",
                label=label_zh, intent=new_intent,
                is_active=(dim in cur_dims),
            ))

    # 3. 时间粒度
    if metric_obj and metric_obj.valid_grains:
        label_map = {"day": "日", "week": "周", "month": "月", "quarter": "季", "year": "年"}
        for g in metric_obj.valid_grains:
            if g not in label_map:
                continue
            new_intent = current_intent.model_copy(update={"granularity": g})
            actions.append(QuickAction(
                type="swap_granularity", group="粒度",
                label=label_map[g], intent=new_intent,
                is_active=(current_intent.granularity == g),
            ))

    # 4. product_type filter（如果 metric 支持 product_type 维度）
    if metric_obj and "product_type" in (metric_obj.valid_dimensions or ()):
        cur_pt = (current_intent.filters or {}).get("product_type")
        for pt_value, pt_label in [(None, "全部"), ("CC", "CC"), ("CL", "CL"), ("AUTO", "AUTO")]:
            new_filters = dict(current_intent.filters or {})
            if pt_value is None:
                new_filters.pop("product_type", None)
            else:
                new_filters["product_type"] = pt_value
            new_intent = current_intent.model_copy(update={"filters": new_filters})
            actions.append(QuickAction(
                type="toggle_filter", group="产品",
                label=pt_label, intent=new_intent,
                is_active=(cur_pt == pt_value),
            ))

    # 5. 维度切换（chip — 替换为单一维度）
    if metric_obj:
        cur_dims = set(current_intent.dimensions or [])
        added = 0
        for dim_name in (metric_obj.valid_dimensions or ()):
            if dim_name in ("overdue_stage_basic", "overdue_stage_fine"):
                continue  # 已在 #2
            if dim_name in cur_dims and len(cur_dims) <= 1:
                continue  # 当前已是唯一维度，跳过
            label_zh = _DIM_LABELS.get(dim_name, dim_name)
            new_intent = current_intent.model_copy(update={"dimensions": [dim_name]})
            actions.append(QuickAction(
                type="swap_dim", group="维度",
                label=f"按{label_zh}", intent=new_intent,
                is_active=(dim_name in cur_dims),
            ))
            added += 1
            if added >= 4:  # 最多 4 个
                break

    return actions
