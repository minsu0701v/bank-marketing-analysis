"""Estimate and validate conversion rates for joint customer groups."""

from fractions import Fraction

import numpy as np
import pandas as pd

from .data import training_split_points
from .evaluation import rank_scores
from .scoring import FEATURE_SETS

JOB_AGE_PRIOR_SIZE = 50


def joint_group_counts(train, features):
    counts = train.groupby(features, observed=True)["subscribed"].agg(["sum", "size"])
    return {group: (int(yes), int(total)) for group, yes, total in counts.itertuples()}


def joint_rate(yes, total, prior, strength):
    if total == 0:
        return prior
    return (yes + strength * prior) / (total + strength)


def job_age_scores(train, candidates, strength=JOB_AGE_PRIOR_SIZE):
    """Shrink each job-age rate toward that job's rate using training data."""
    if train.empty:
        raise ValueError("보정 기준을 계산할 학습 기록이 필요합니다.")
    if strength < 0:
        raise ValueError("보정 강도는 0 이상이어야 합니다.")

    overall_rate = Fraction(int(train["subscribed"].sum()), len(train))
    job_counts = joint_group_counts(train, "job")
    job_rates = {job: Fraction(yes, total) for job, (yes, total) in job_counts.items()}
    groups = ["job", "age_group"]
    group_rates = {
        (job, age_group): joint_rate(yes, total, job_rates[job], strength)
        for (job, age_group), (yes, total) in joint_group_counts(train, groups).items()
    }
    return [
        group_rates.get((job, age_group), job_rates.get(job, overall_rate))
        for job, age_group in candidates[groups].itertuples(index=False, name=None)
    ]


def rank_joint_groups(train, candidates):
    prior = Fraction(int(train["subscribed"].sum()), len(train))
    rankings = {}
    training_sizes = {}
    coverage_rows = []

    for name, features in FEATURE_SETS.items():
        group_counts = joint_group_counts(train, features)
        groups = list(candidates[features].itertuples(index=False, name=None))
        sizes = [group_counts.get(group, (0, 0))[1] for group in groups]
        coverage_rows.append({
            "변수 조합": name,
            "학습에서 관측된 집단": len(group_counts),
            "검증 후보의 집단": len(set(groups)),
            "학습 30건 미만 집단의 검증 후보": sum(n < 30 for n in sizes),
            "미관측 집단의 검증 후보": sizes.count(0),
        })

        for strength in (0, 30, 50, 100):
            method = "교차집단 관측률" if strength == 0 else f"교차집단 보정 (m={strength})"
            rates = {
                group: joint_rate(yes, total, prior, strength)
                for group, (yes, total) in group_counts.items()
            }
            scores = [rates.get(group, prior) for group in groups]
            order = rank_scores(scores)
            key = (name, method)
            rankings[key] = scores, order
            training_sizes[key] = sizes

    return rankings, training_sizes, coverage_rows


def cross_group_reliability(development):
    """Compare group forecasts against later records within the training data."""
    split_points = training_split_points(development)
    reliability_methods = {
        "학습 구간 전체율": None,
        "교차집단 관측률": 0,
        "보정 30": 30,
        "보정 50": 50,
        "보정 100": 100,
    }
    support_labels = ["0", "1–9", "10–29", "30–99", "100+"]
    reliability_frames = []

    for fold, (start, stop) in enumerate(zip(split_points, split_points[1:]), start=1):
        past, following = development.iloc[:start], development.iloc[start:stop]
        overall_rate = Fraction(int(past["subscribed"].sum()), len(past))
        for feature_name, features in FEATURE_SETS.items():
            observed = following.groupby(features, observed=True)["subscribed"].agg(
                validation_n="size", validation_yes="sum"
            )
            history = joint_group_counts(past, features)
            previous_counts = [history.get(group, (0, 0)) for group in observed.index]
            past_sizes = [total for _, total in previous_counts]
            observed = observed.assign(
                **{
                    "조합": observed.index.to_flat_index().tolist(),
                    "검증 구간": fold,
                    "변수 조합": feature_name,
                    "과거 표본 구간": pd.cut(
                        past_sizes, [-1, 0, 9, 29, 99, np.inf], labels=support_labels
                    ),
                    "past_n": past_sizes,
                }
            )

            for method, strength in reliability_methods.items():
                forecast = (
                    float(overall_rate)
                    if strength is None
                    else [float(joint_rate(yes, total, overall_rate, strength)) for yes, total in previous_counts]
                )
                reliability_frames.append(observed.assign(방법=method, forecast=forecast))

    group_reliability_records = pd.concat(reliability_frames, ignore_index=True)
    validation_n = group_reliability_records["validation_n"]
    validation_yes = group_reliability_records["validation_yes"]
    forecast = group_reliability_records["forecast"]
    group_reliability_records["expected_yes"] = validation_n * forecast
    group_reliability_records["squared_error_sum"] = (
        validation_yes * (1 - forecast) ** 2 + (validation_n - validation_yes) * forecast**2
    )
    group_reliability_records["weighted_absolute_error"] = abs(validation_n * forecast - validation_yes)


    def reliability_summary(group_by):
        sums = group_reliability_records.groupby(group_by, sort=False, observed=True).agg(
            검증_건수=("validation_n", "sum"),
            집단_구간_수=("validation_n", "size"),
            실제_가입=("validation_yes", "sum"),
            기대_가입=("expected_yes", "sum"),
            제곱오차_합=("squared_error_sum", "sum"),
            가중_절대오차_합=("weighted_absolute_error", "sum"),
        )
        n = sums["검증_건수"]
        return pd.DataFrame({
            "검증 건수": n,
            "집단·구간 수": sums["집단_구간_수"],
            "평균 예측 (%)": 100 * sums["기대_가입"] / n,
            "실제 가입률 (%)": 100 * sums["실제_가입"] / n,
            "Brier 점수": sums["제곱오차_합"] / n,
            "가중 절대오차 (%p)": 100 * sums["가중_절대오차_합"] / n,
        })


    reliability_overall = reliability_summary(["변수 조합", "방법"])
    reliability_by_support = reliability_summary(["변수 조합", "과거 표본 구간", "방법"])
    reliability_by_fold = reliability_summary(["변수 조합", "검증 구간", "방법"])
    return reliability_overall, reliability_by_support, reliability_by_fold
