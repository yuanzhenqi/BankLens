"""客户评级造数：每位首贷客户在其放款过的产品上有一条评级记录；
约 30% 客户在 6-12 个月后被重评（产生第二条 + 把第一条 expire_date 回填）。

逻辑：
1. 对 customers + scores + applies (APPROVED) 取交集，每 (cust_id, product_type) 首贷时记一条评级。
2. score → grade 通过 dim_rating_grade 区间映射（per product）。
3. 30% 取样客户重评：在 first_rating_date + 6~12 月之间随机一日。重评 score 是原 score ± rng.normal(0, 30)，钳到 [300, 850]。
4. 重评的 grade 重新查表得到（可能升降）。
5. 第一条 expire_date 回填为重评日期；重评条目 effective_date=重评日期，expire_date=NULL。

RNG 消费顺序：
  per cust × product 首贷一次：无 RNG（基于 score 直接查表）。
  重评抽样：random() 决定是否重评 → integers(180, 360) 决定时间间隔 → normal(0, 30) 决定 score 漂移。
Do NOT reorder.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from xs_abi.data.generators.static_dictionaries import get_rating_grades


_REASSESS_RATE = 0.30  # 30% 重评


def _score_to_grade(score: float, product: str, grades_df: pd.DataFrame) -> str:
    sub = grades_df[grades_df["product_type"] == product]
    for _, r in sub.iterrows():
        if int(r.score_min) <= score <= int(r.score_max):
            return str(r.grade)
    # 兜底：最低 D
    return "D"


def gen_customer_rating(
    applies: pd.DataFrame,
    scores: pd.DataFrame,
    snapshot: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """返回 dwd_customer_rating DataFrame.

    输入：
      applies — 含 apply_id, cust_id, product_type, apply_status, apply_date
      scores  — 含 apply_id, score, model_name, model_version
      snapshot — 含 loan_id, cust_id, product_type, disbursement_date（用于确认首贷）
    """
    grades_df = get_rating_grades()

    # 仅 APPROVED 申请才进入评级
    approved = applies[applies["apply_status"] == "APPROVED"].copy()
    merged = approved.merge(scores[["apply_id", "score", "model_name", "model_version"]], on="apply_id")

    # 取每个 (cust_id, product_type) 的首贷（首次 apply_date 最早的那条）
    first_rated = merged.sort_values("apply_date").drop_duplicates(["cust_id", "product_type"], keep="first")

    rows: list[dict] = []
    seq_per_cust_prod: dict[tuple, int] = {}

    # 第一轮：每客户 × 每产品 首次评级
    for r in first_rated.itertuples(index=False):
        key = (r.cust_id, r.product_type)
        seq_per_cust_prod[key] = 1
        grade = _score_to_grade(float(r.score), str(r.product_type), grades_df)
        apply_date = pd.Timestamp(r.apply_date).date()
        rows.append({
            "rating_id":      f"RT_{r.cust_id}_{r.product_type}_1",
            "cust_id":        r.cust_id,
            "product_type":   r.product_type,
            "grade":          grade,
            "score":          int(r.score),
            "model_name":     r.model_name,
            "model_version":  r.model_version,
            "rated_at":       apply_date,
            "effective_date": apply_date,
            "expire_date":    None,
        })

    # 第二轮：30% 客户随机重评（仅对已存在评级的 (cust, product) 对）
    df_first = pd.DataFrame(rows)
    n_first = len(df_first)
    is_reassess = rng.random(n_first) < _REASSESS_RATE
    reassess_rows = []
    for i, do_reassess in enumerate(is_reassess):
        if not do_reassess:
            continue
        original = df_first.iloc[i]
        days_offset = int(rng.integers(180, 360))
        reassess_date = original["rated_at"] + timedelta(days=days_offset)
        # 漂移
        new_score = float(original["score"]) + float(rng.normal(0, 30))
        new_score = max(300, min(850, new_score))
        new_grade = _score_to_grade(new_score, str(original["product_type"]), grades_df)
        # 回填原行的 expire_date
        df_first.at[i, "expire_date"] = reassess_date
        # 新增重评行（seq=2）
        seq_per_cust_prod[(original["cust_id"], original["product_type"])] = 2
        reassess_rows.append({
            "rating_id":      f"RT_{original['cust_id']}_{original['product_type']}_2",
            "cust_id":        original["cust_id"],
            "product_type":   original["product_type"],
            "grade":          new_grade,
            "score":          int(new_score),
            "model_name":     original["model_name"],
            "model_version":  original["model_version"],
            "rated_at":       reassess_date,
            "effective_date": reassess_date,
            "expire_date":    None,
        })

    return pd.concat([df_first, pd.DataFrame(reassess_rows)], ignore_index=True)
