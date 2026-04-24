"""催收案件与动作生成器.

每个案件一条 dwd_collection_case 记录（进入阶段 + 退出状态）.
每个案件 2-6 条 dwd_collection_action 记录（电话/短信/上门等动作流水）.

RNG 消费顺序（per case）：
  1. simulate_case_outcome → 内部 rng.random 1-2 次
  2. integers(5, 60) 决定持续天数
  3. integers(2, 7) 决定动作数
  4. 每动作：integers(0, duration) + choice(action_type, p=...) + choice(contact_result, p=...) + integers(1,20) 催收员
Do NOT reorder.

Phase 1 简化（Task 16 manifest 需标注）：
- escalated 案件的 exit_date 被赋值但案件语义上仍未结束（已进入下一 stage）.
  消费方若要区分"真正结案 vs 进入下一阶段"应按 exit_reason 过滤.
- recovered_amount = enter_principal（全额）或 0（完全没收回）. 无部分催回（partial settlement）.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Tuple

import numpy as np
import pandas as pd

from xs_abi.data.config import SeedConfig
from xs_abi.data.rules.collection import simulate_case_outcome


def gen_collections(
    cases_input: pd.DataFrame, cfg: SeedConfig, rng: np.random.Generator,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    if cases_input.empty:
        # 预声明 DDL schema 对齐的空 DataFrame
        empty_cases = pd.DataFrame(columns=[
            "case_id", "loan_id", "cust_id", "enter_date", "enter_stage",
            "enter_principal", "exit_date", "exit_reason", "recovered_amount",
        ])
        empty_actions = pd.DataFrame(columns=[
            "action_id", "case_id", "action_date", "action_type", "contact_result",
            "promise_date", "promise_amount", "collector_id",
        ])
        return empty_cases, empty_actions

    cases: list[dict] = []
    actions: list[dict] = []
    # ... 现有逻辑
    for i, row in cases_input.iterrows():
        case_id = f"CC{i:08d}"
        stage = row["enter_stage"]
        outcome = simulate_case_outcome(stage, rng, cfg)
        duration = int(rng.integers(5, 60))
        exit_date = pd.Timestamp(row["enter_date"]) + timedelta(days=duration)
        recovered_amount = float(row["enter_principal"]) if outcome == "recovered" else 0.0
        cases.append({
            "case_id": case_id,
            "loan_id": row["loan_id"],
            "cust_id": row["cust_id"],
            "enter_date": row["enter_date"],
            "enter_stage": stage,
            "enter_principal": float(row["enter_principal"]),
            "exit_date": exit_date.date(),
            "exit_reason": outcome,
            "recovered_amount": round(recovered_amount, 2),
        })
        # 每案件 2-6 个动作
        n_actions = int(rng.integers(2, 7))
        for j in range(n_actions):
            actions.append({
                "action_id": f"{case_id}_A{j:02d}",
                "case_id": case_id,
                "action_date": (
                    pd.Timestamp(row["enter_date"]) + timedelta(days=int(rng.integers(0, duration)))
                ).date(),
                "action_type": rng.choice(["call", "sms", "visit"], p=[0.7, 0.25, 0.05]),
                "contact_result": rng.choice(["connected", "no_answer", "refused"], p=[0.5, 0.4, 0.1]),
                "promise_date": None,
                "promise_amount": None,
                "collector_id": f"COL{int(rng.integers(1, 20)):03d}",
            })
    return pd.DataFrame(cases), pd.DataFrame(actions)
