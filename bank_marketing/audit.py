"""Summarize who was selected and compare predicted with observed group ranks."""

import numpy as np
import pandas as pd

COHORT_LABELS = {
    "records": "전체 후보",
    "subscribed": "실제 가입",
    "selected": "선정",
    "captured": "포착 가입",
    "missed": "놓친 가입",
    "selected_no": "선정한 미가입",
}


def capture_audit(candidates, order, budget):
    selected_flags = np.zeros(len(candidates), dtype=bool)
    selected_flags[order[:budget]] = True
    audit = candidates.assign(records=1, selected=selected_flags)
    subscribed = audit["subscribed"].eq(1)
    audit["captured"] = audit["selected"] & subscribed
    audit["missed"] = ~audit["selected"] & subscribed
    audit["selected_no"] = audit["selected"] & ~subscribed
    return audit


VARIABLE_LABELS = {
    "job": "직업",
    "age_group": "연령대",
    "marital": "혼인 상태",
    "education": "교육 수준",
    "default": "신용 채무불이행 여부",
    "housing": "주택대출 여부",
    "loan": "개인대출 여부",
}


def audit_counts(audit, features):
    return audit.groupby(features, observed=True, dropna=False)[list(COHORT_LABELS)].sum()


def audit_display(counts, audit_totals):
    totals_index = (
        pd.MultiIndex.from_tuples([("전체", "")], names=counts.index.names)
        if isinstance(counts.index, pd.MultiIndex)
        else pd.Index(["전체"], name=counts.index.name)
    )
    totals_row = pd.DataFrame([audit_totals.to_dict()], index=totals_index)
    with_totals = pd.concat([counts, totals_row])

    table = pd.DataFrame(index=with_totals.index.rename(
        [VARIABLE_LABELS[name] for name in with_totals.index.names]
        if isinstance(with_totals.index, pd.MultiIndex)
        else VARIABLE_LABELS[with_totals.index.name]
    ))
    for cohort, label in COHORT_LABELS.items():
        table[label] = [
            f"{count:,} ({count / audit_totals[cohort]:.1%})" if audit_totals[cohort] else f"{count:,}"
            for count in with_totals[cohort]
        ]
    table["전체 가입률"] = [
        f"{yes / total:.2%}" for yes, total in zip(with_totals["subscribed"], with_totals["records"])
    ]
    table["가입자 포착률"] = [
        f"{hit / yes:.2%}" if yes else "—"
        for hit, yes in zip(with_totals["captured"], with_totals["subscribed"])
    ]
    return table


def aggregate_rank_audit(train, predicted_test, dimensions):
    train_counts = train.groupby(dimensions, observed=True)["subscribed"].size().rename("train_n")
    counts = predicted_test.groupby(dimensions, observed=True).agg(
        test_n=("subscribed", "size"),
        test_yes=("subscribed", "sum"),
        predicted=("predicted", "mean"),
    )
    counts = counts.join(train_counts)
    counts["train_n"] = counts["train_n"].fillna(0).astype(int)
    counts["actual"] = counts["test_yes"] / counts["test_n"]
    return counts


def add_group_ranks(counts):
    ranks = counts.copy()
    ranks["predicted_rank"] = ranks["predicted"].rank(ascending=False, method="min").astype(int)
    ranks["actual_rank"] = ranks["actual"].rank(ascending=False, method="min").astype(int)
    ranks["rank_gap"] = ranks["predicted_rank"] - ranks["actual_rank"]
    return ranks.sort_values(["predicted_rank", "test_n"], ascending=[True, False])


def rank_table_for_display(ranks):
    table = ranks[[
        "train_n", "test_n", "test_yes", "predicted", "actual",
        "predicted_rank", "actual_rank", "rank_gap",
    ]].copy()
    table[["predicted", "actual"]] = (100 * table[["predicted", "actual"]]).round(2)
    if "loan" in table.index.names:
        table = table.rename(index={"no": "없음", "yes": "있음", "unknown": "미상"}, level="loan")
    return table.rename(columns=RANK_AUDIT_COLUMN_LABELS)


RANK_AUDIT_COLUMN_LABELS = {
    "train_n": "Train 건수", "test_n": "Test 건수", "test_yes": "Test 가입",
    "predicted": "평균 예측 확률 (%)", "actual": "실제 가입률 (%)",
    "predicted_rank": "예측 순위", "actual_rank": "실제 순위", "rank_gap": "순위 차이",
}
