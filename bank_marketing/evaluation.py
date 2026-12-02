"""Apply a contact budget and evaluate selected records."""

from random import Random

import pandas as pd

from .data import top_tenth, training_split_points
from .scoring import FEATURE_SETS, fit_age_spline, logistic_scores, product_scores

TIE_SEED = 42


def rank_scores(scores, seed=TIE_SEED):
    """Use a stable descending sort so only ties depend on the shuffle."""
    order = list(range(len(scores)))
    Random(seed).shuffle(order)
    return sorted(order, key=scores.__getitem__, reverse=True)


def rank_candidates(train, candidates):
    rankings = {}
    for name, features in FEATURE_SETS.items():
        inputs = candidates[features]
        for method, score_candidates in [
            ("가입률 곱", product_scores),
            ("로지스틱 회귀", logistic_scores),
        ]:
            scores = score_candidates(train, inputs)
            rankings[(name, method)] = scores, rank_scores(scores)
    return rankings


def mean_subscriptions_with_ties(candidates, scores, order, budget):
    cutoff = scores[order[budget - 1]]
    above = [row for row in order[:budget] if scores[row] > cutoff]
    tied = [row for row in order if scores[row] == cutoff]
    labels = candidates["subscribed"]
    return labels.iloc[above].sum() + (budget - len(above)) * labels.iloc[tied].mean()


def selection_metrics(selected):
    group_counts = selected.groupby(["job", "age_group"], observed=True).size()
    job, age_group = group_counts.idxmax()
    subscribers = int(selected["subscribed"].sum())
    return {
        "선정 건수": len(selected),
        "실제 가입": subscribers,
        "가입률 (%)": 100 * subscribers / len(selected),
        "최다 교차집단": f"{job} / {age_group}",
        "최다 집단 비중 (%)": 100 * group_counts.max() / len(selected),
        "30~59세 비중 (%)": 100 * selected["age"].between(30, 59).mean(),
        "교차집단 수": len(group_counts),
    }


def evaluate_rankings(candidates, rankings, budget):
    rows = []
    for (features, method), (scores, order) in rankings.items():
        selected = candidates.iloc[order[:budget]]
        rows.append({
            "변수 조합": features,
            "점수": method,
            "동점 평균 가입": mean_subscriptions_with_ties(candidates, scores, order, budget),
            **selection_metrics(selected),
        })
    return pd.DataFrame(rows)


def compare_age_models(train, candidates, budget):
    spline_model = fit_age_spline(train)
    model_scores = {
        "직업 + 연령대": logistic_scores(train, candidates[["job", "age_group"]]),
        "직업 + 나이 스플라인": spline_model.decision_function(candidates[["job", "age"]]),
    }
    rankings = {
        (name, "L2 로지스틱 회귀"): (scores, rank_scores(scores))
        for name, scores in model_scores.items()
    }
    comparison = evaluate_rankings(candidates, rankings, budget).drop(columns="점수")
    return comparison, spline_model


def evaluate_temporal_baselines(development):
    split_points = training_split_points(development)
    validation_rows, pool_rows = [], []
    windows = {}
    for fold, (start, stop) in enumerate(zip(split_points, split_points[1:]), start=1):
        train, valid = development.iloc[:start], development.iloc[start:stop]
        budget = top_tenth(valid)
        rankings = rank_candidates(train, valid)
        windows[fold] = valid, rankings, budget
        validation_rows.append(evaluate_rankings(valid, rankings, budget).assign(구간=fold))
        pool_rows.append({
            "구간": fold,
            "학습 건수": len(train),
            "검증 건수": len(valid),
            "선정 건수": budget,
            "무작위 기대 가입": budget * valid["subscribed"].mean(),
        })

    validation = pd.concat(validation_rows, ignore_index=True).set_index(["구간", "변수 조합", "점수"])
    summary = validation.groupby(level=["변수 조합", "점수"], sort=False).agg(
        동점_평균_가입_합계=("동점 평균 가입", "sum"),
        실제_가입_합계=("실제 가입", "sum"),
        선정_건수=("선정 건수", "sum"),
        평균_최다_집단_비중=("최다 집단 비중 (%)", "mean"),
        평균_30에서59세_비중=("30~59세 비중 (%)", "mean"),
    )
    return windows, pool_rows, validation, summary


def cap_selection(candidates, order, budget, cap_percent):
    limit = budget * cap_percent // 100
    ranked_candidates = candidates.iloc[order]
    position_in_group = ranked_candidates.groupby(["job", "age_group"], observed=True).cumcount()
    selected = ranked_candidates.loc[position_in_group.lt(limit)].head(budget)
    if len(selected) != budget:
        raise ValueError(f"집단당 {limit}건 상한으로는 {budget}건을 채울 수 없습니다.")
    return selected


def selected_counts(candidates, mask, order, budget):
    positions = order[:budget]
    chosen = candidates.iloc[positions].loc[mask.iloc[positions]]
    return len(chosen), int(chosen["subscribed"].sum())
