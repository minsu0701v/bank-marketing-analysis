"""Compare contact caps and diversity penalties on chronological validation windows."""

from collections import Counter
from dataclasses import asdict
from itertools import product
from pathlib import Path
from random import Random

import numpy as np
import pandas as pd
from scipy.special import expit
from threadpoolctl import threadpool_limits

from bank_marketing.data import chronological_split, load_campaign, top_tenth, training_split_points
from bank_marketing.evaluation import TIE_SEED
from campaign_feature_experiment import (
    BASELINE, FEATURES, GROUP, score_candidates, selection_by_group, summarize_selection,
)
from campaign_ilp import ContactCaps, select_ilp

PRIMARY_MODELS = {
    "spline": BASELINE,
    "age_credit_loan": ("age", "default", "loan"),
    "job_age_education_credit_housing": ("job", "age", "education", "default", "housing"),
    "job_marital": ("job", "marital"),
}
BASELINE_POLICY = ("spline", False, None, None)
PRESERVE_CAPTURE_POLICY = ("spline", True, 40, 45)
MIN_CAPTURE_FRACTION = 0.95
PENALTY_STRENGTHS = (0, 0.0005, 0.001, 0.002, 0.004, 0.008, 0.016, 0.032, 0.064)
PENALTY_CAPTURE_FLOORS = (MIN_CAPTURE_FRACTION, 0.90)
PENALTY_RECHECKS = {
    "감쇠 재검증 · 포착 우선": (0.0005, 0.001),
    "감쇠 재검증 · 같은 강도": (0.004, 0.004),
}
ILP_TIE_RULES = {"source_row": False, "seed_42": True}
ILP_AGE_FLOORS = ("proportional_0", "proportional_25", "proportional_50", "capped_5")


def seeded_tie_order(size):
    shuffle = list(range(size))
    Random(TIE_SEED).shuffle(shuffle)
    return np.argsort(shuffle)


def prepare_window(past, later):
    source_order = np.arange(len(later))
    seeded_order = seeded_tie_order(len(later))
    secondary = score_candidates(past, later, FEATURES)
    scores = {name: score_candidates(past, later, fields) for name, fields in PRIMARY_MODELS.items()}
    orders = {}
    for name, primary in scores.items():
        for seeded, last in ((False, source_order), (True, seeded_order)):
            orders[name, False, seeded] = np.lexsort((last, -primary))
            orders[name, True, seeded] = np.lexsort((last, -secondary, -primary))

    return {
        "candidates": later,
        "budget": top_tenth(later),
        "group_codes": pd.factorize(pd.MultiIndex.from_frame(later[GROUP]))[0],
        "job_codes": pd.factorize(later["job"])[0],
        "age_codes": pd.factorize(later["age_group"])[0],
        "scores": scores,
        "secondary_scores": secondary,
        "tie_orders": {"source_row": source_order, "seed_42": seeded_order},
        "orders": orders,
    }


def select_positions(window, policy, seeded):
    model, use_secondary, group_cap, age_cap = policy
    order = window["orders"][model, use_secondary, seeded]
    budget = window["budget"]
    if group_cap is None and age_cap is None:
        return order[:budget]

    group_limit = budget if group_cap is None else budget * group_cap // 100
    age_limit = budget if age_cap is None else budget * age_cap // 100
    group_counts, age_counts = Counter(), Counter()
    group_codes, age_codes = window["group_codes"], window["age_codes"]
    positions = []
    for position in order:
        group, age = group_codes[position], age_codes[position]
        if group_counts[group] < group_limit and age_counts[age] < age_limit:
            positions.append(position)
            group_counts[group] += 1
            age_counts[age] += 1
            if len(positions) == budget:
                return np.asarray(positions)
    raise ValueError("주어진 상한으로 전화 예산을 채울 수 없습니다.")


def validate_policy(windows, policy):
    totals = []
    for seeded in (False, True):
        results = []
        for window in windows:
            positions = select_positions(window, policy, seeded)
            results.append(summarize_selection(window["candidates"].iloc[positions]))
        totals.append({
            "captured": sum(run["captured"] for run in results),
            "captured_by_window": [run["captured"] for run in results],
            **{
                metric: np.mean([run[metric] for run in results])
                for metric in ("top_two_group_share", "largest_age_share")
            },
        })
    return totals


def select_spread_policy(windows):
    baseline = validate_policy(windows, BASELINE_POLICY)
    choices = []
    for policy in product(PRIMARY_MODELS, (True,), (None, 40, 35, 30), (None, 45, 40)):
        try:
            results = validate_policy(windows, policy)
        except ValueError:
            # A cap combination may have too few eligible candidates in a window.
            continue
        if all(
            result["captured"] >= MIN_CAPTURE_FRACTION * reference["captured"]
            and result["largest_age_share"] <= reference["largest_age_share"]
            for result, reference in zip(results, baseline, strict=True)
        ):
            choices.append((policy, results))

    if not choices:
        raise ValueError("검증에서 포착 및 연령대 비중 기준을 충족한 방식이 없습니다.")

    return min(choices, key=lambda item: (
        max(run["top_two_group_share"] for run in item[1]),
        max(run["largest_age_share"] for run in item[1]),
        -min(run["captured"] for run in item[1]),
        sum(cap is not None for cap in item[0][2:]),
    ))[0]


def select_balanced_policy(windows):
    baseline = validate_policy(windows, BASELINE_POLICY)
    choices = []
    for policy in product(PRIMARY_MODELS, (True,), (None, *range(25, 46, 5)), (None, *range(35, 51, 5))):
        try:
            results = validate_policy(windows, policy)
        except ValueError:
            continue

        capture_ratios = [
            captured / reference if reference else 1.0
            for result, baseline_result in zip(results, baseline, strict=True)
            for captured, reference in zip(
                result["captured_by_window"], baseline_result["captured_by_window"], strict=True
            )
        ]
        if min(capture_ratios) < MIN_CAPTURE_FRACTION or any(
            result["largest_age_share"] >= reference["largest_age_share"]
            for result, reference in zip(results, baseline, strict=True)
        ):
            continue

        key = (
            max(result["top_two_group_share"] for result in results),
            max(result["largest_age_share"] for result in results),
            -min(capture_ratios),
            sum(cap is not None for cap in policy[2:]),
        )
        choices.append((key, policy))

    if not choices:
        raise ValueError("모든 검증 구간에서 포착과 연령대 비중 기준을 충족한 방식이 없습니다.")

    return min(choices, key=lambda choice: choice[0])[1]


def select_with_penalty(window, model, use_secondary, alpha, beta, seeded):
    order = window["orders"][model, use_secondary, seeded]
    budget = window["budget"]
    if budget == 0 or (alpha == 0 and beta == 0):
        return order[:budget]

    groups = window["group_codes"][order]
    group_sizes = np.bincount(groups)
    ranks_by_group = np.split(np.argsort(groups, kind="stable"), group_sizes.cumsum()[:-1])
    # All candidates in a cell receive the same penalty, so only its best remaining rank can win.
    exhausted_rank = len(order)
    queues = np.full((len(group_sizes), group_sizes.max() + 1), exhausted_rank)
    for group, ranks in enumerate(ranks_by_group):
        queues[group, :len(ranks)] = ranks
    cells = np.arange(len(group_sizes))
    first = order[queues[:, 0]]
    jobs = window["job_codes"][first]
    ages = window["age_codes"][first]
    probabilities = np.r_[expit(window["scores"][model][order]), -np.inf]
    job_counts = np.zeros(jobs.max() + 1, dtype=int)
    age_counts = np.zeros(ages.max() + 1, dtype=int)
    cell_counts = np.zeros(len(cells), dtype=int)
    selected_ranks = np.empty(budget, dtype=int)

    for step in range(budget):
        heads = queues[cells, cell_counts]
        discount = (1 + alpha * job_counts[jobs]) * (1 + beta * age_counts[ages])
        adjusted = probabilities[heads] / discount
        rank = heads[adjusted == adjusted.max()].min()
        cell = groups[rank]
        selected_ranks[step] = rank
        job_counts[jobs[cell]] += 1
        age_counts[ages[cell]] += 1
        cell_counts[cell] += 1
    return order[selected_ranks]


def concentration(window, positions):
    group_codes = window["group_codes"]
    pool_cells = np.bincount(group_codes)
    cell_counts = np.bincount(group_codes[positions], minlength=len(pool_cells))
    pool_jobs = np.bincount(window["job_codes"])
    pool_ages = np.bincount(window["age_codes"])
    job_counts = np.bincount(window["job_codes"][positions], minlength=len(pool_jobs))
    age_counts = np.bincount(window["age_codes"][positions], minlength=len(pool_ages))
    cell_shares = cell_counts / len(positions)
    job_shares = job_counts / len(positions)
    return {
        "top_two_cell_share": np.sort(cell_shares)[-2:].sum(),
        "largest_age_share": age_counts.max() / len(positions),
        "top_two_job_share": np.sort(job_shares)[-2:].sum(),
        "job_hhi": np.square(job_shares).sum(),
        "jobs_not_selected": int((job_counts == 0).sum()),
        "zero_selected_cell_share": (cell_counts == 0).mean(),
        "job_tvd": 0.5 * np.abs(job_shares - pool_jobs / len(group_codes)).sum(),
        "age_tvd": 0.5 * np.abs(age_counts / len(positions) - pool_ages / len(group_codes)).sum(),
        "cell_tvd": 0.5 * np.abs(cell_shares - pool_cells / len(group_codes)).sum(),
    }


def tune_penalty(windows, model, use_secondary):
    baseline = validate_policy(windows, BASELINE_POLICY)
    trials = []
    for alpha, beta in product(PENALTY_STRENGTHS, repeat=2):
        row = {"alpha_job": alpha, "beta_age": beta}
        ratios, averages, age_40s_averages = [], [], []
        for seeded, reference, rule in zip((False, True), baseline, ("source_row", "seed_42"), strict=True):
            captures, distributions, age_40s_results = [], [], []
            for window, baseline_capture in zip(windows, reference["captured_by_window"], strict=True):
                positions = select_with_penalty(window, model, use_secondary, alpha, beta, seeded)
                outcomes = window["candidates"]["subscribed"].to_numpy()[positions]
                age_40s = window["candidates"]["age_group"].eq("40-49").to_numpy()[positions]
                captured = outcomes.sum()
                captures.append(int(captured))
                ratios.append(captured / baseline_capture if baseline_capture else 1.0)
                distributions.append(concentration(window, positions))
                age_40s_results.append((age_40s.sum(), age_40s.mean(), outcomes[age_40s].sum()))
            row[f"captured_{rule}"] = sum(captures)
            averages.append(pd.DataFrame(distributions).mean())
            age_40s_averages.append(np.mean(age_40s_results, axis=0))
        worst = pd.DataFrame(averages).max()
        selected_40s, share_40s, captured_40s = np.min(age_40s_averages, axis=0)
        trials.append({
            **row,
            "min_capture_ratio": min(ratios),
            **{f"max_mean_{metric}": value for metric, value in worst.items()},
            "min_mean_age_40_to_49_selected": selected_40s,
            "min_mean_age_40_to_49_share": share_40s,
            "min_mean_age_40_to_49_captured": captured_40s,
            "keeps_age_share": all(
                avg["largest_age_share"] <= ref["largest_age_share"]
                for avg, ref in zip(averages, baseline, strict=True)
            ),
        })

    comparisons = pd.DataFrame(trials)
    ranked = comparisons.loc[
        (comparisons["alpha_job"] > 0) & (comparisons["beta_age"] > 0) & comparisons["keeps_age_share"]
    ].sort_values(
        ["max_mean_top_two_job_share", "max_mean_job_hhi", "min_capture_ratio", "alpha_job", "beta_age"],
        ascending=[True, True, False, True, True],
    )
    picks = {}
    for floor in PENALTY_CAPTURE_FLOORS:
        eligible = ranked.loc[ranked["min_capture_ratio"] >= floor]
        column = f"chosen_at_{floor:.0%}".removesuffix("%")
        comparisons[column] = False
        if not eligible.empty:
            chosen = eligible.iloc[0]
            comparisons.loc[chosen.name, column] = True
            picks[floor] = (float(chosen["alpha_job"]), float(chosen["beta_age"]))
    return picks, comparisons


def selection_summary(window, positions):
    selected = window["candidates"].iloc[positions]
    middle = selected["age"].between(30, 59)
    age_40s = selected["age_group"].eq("40-49")
    age_40s_count = int(age_40s.sum())
    age_40s_captured = int(selected.loc[age_40s, "subscribed"].sum())
    return {
        "selected": len(positions),
        "captured": int(selected["subscribed"].sum()),
        **concentration(window, positions),
        "age_30_to_59_captured": int(selected.loc[middle, "subscribed"].sum()),
        "age_40_to_49_selected": age_40s_count,
        "age_40_to_49_captured": age_40s_captured,
        "age_40_to_49_share": age_40s_count / len(positions),
        "age_40_to_49_selected_rate": age_40s_captured / age_40s_count if age_40s_count else np.nan,
    }


def with_capture_ratios(metrics, spline_capture, balanced_capture):
    return {
        **metrics,
        "capture_vs_spline": metrics["captured"] / spline_capture if spline_capture else np.nan,
        "capture_vs_balanced_scores": metrics["captured"] / balanced_capture if balanced_capture else np.nan,
    }


def existing_selections(window, policies, penalties, model, use_secondary, seeded):
    lists = {
        name: (policy[0], select_positions(window, policy, seeded))
        for name, policy in policies.items()
    }
    for name, (alpha, beta) in penalties.items():
        lists[name] = (model, select_with_penalty(window, model, use_secondary, alpha, beta, seeded))
    return lists


def pick_ilp_policies(validation):
    complete = validation.groupby("policy_id")["solver_status"].apply(lambda status: status.eq("optimal").all())
    viable = validation.loc[validation["policy_id"].isin(complete.index[complete])]
    if viable.empty:
        return {}, set()

    rule_means = viable.groupby(["policy_id", "tie_rule"]).mean(numeric_only=True)
    by_policy = rule_means.groupby(level="policy_id")
    scores = pd.DataFrame({
        "mean_captured": by_policy["captured"].min(),
        "mean_capture_ratio": by_policy["capture_vs_spline"].min(),
        "min_capture_ratio": viable.groupby("policy_id")["capture_vs_spline"].min(),
        "top_two_job_share": by_policy["top_two_job_share"].max(),
        "largest_age_share": by_policy["largest_age_share"].max(),
        "age_40_to_49_share": by_policy["age_40_to_49_share"].min(),
        "cell_tvd": by_policy["cell_tvd"].max(),
        "zero_selected_cell_share": by_policy["zero_selected_cell_share"].max(),
        "age_floor": viable.groupby("policy_id")["age_floor"].first(),
    })
    frontier = set()
    for policy_id, row in scores.iterrows():
        dominates = (
            (scores["mean_captured"] >= row.mean_captured) & (scores["cell_tvd"] <= row.cell_tvd)
            & ((scores["mean_captured"] > row.mean_captured) | (scores["cell_tvd"] < row.cell_tvd))
        )
        if not dominates.any():
            frontier.add(policy_id)

    age_ok = scores["largest_age_share"] <= 0.35
    capture = age_ok & (scores["min_capture_ratio"] >= 0.95)
    balance = (age_ok & (scores["mean_capture_ratio"] >= 0.90) & (scores["min_capture_ratio"] >= 0.85)
               & (scores["top_two_job_share"] <= 0.60) & (scores["age_40_to_49_share"] >= 0.05))
    diversity = (age_ok & (scores["mean_capture_ratio"] >= 0.85) & (scores["top_two_job_share"] <= 0.50)
                 & scores["age_floor"].eq("proportional_50"))
    choices = {}
    for label, matches, keys, ascending in (
        ("ILP 포착 우선", capture, ["cell_tvd", "mean_captured"], [True, False]),
        ("ILP 포착·분산 균형", balance, ["mean_captured", "cell_tvd"], [False, True]),
        ("ILP 분산 강화", diversity, ["cell_tvd", "zero_selected_cell_share", "mean_captured"], [True, True, False]),
    ):
        eligible = scores.loc[matches].sort_values(keys, ascending=ascending)
        if eligible.empty:
            print(f"{label}의 Train 검증 기준을 충족한 조합이 없습니다.")
        else:
            choices[label] = eligible.index[0]
    return choices, frontier


def validate_ilp(windows, model, use_secondary, policies, penalties):
    settings = product((35, 30, 25), (35, 30), ILP_AGE_FLOORS, (False, True))
    grid = {policy_id: ContactCaps(*args) for policy_id, args in enumerate(settings, start=1)}
    rows, references = [], []
    for fold, window in enumerate(windows, start=1):
        denominators = {}
        for rule, seeded in ILP_TIE_RULES.items():
            existing = existing_selections(window, policies, penalties, model, use_secondary, seeded)
            metrics = {name: selection_summary(window, positions) for name, (_, positions) in existing.items()}
            denominators[rule] = metrics["기존 스플라인"]["captured"], metrics["균형 모델 점수순"]["captured"]
            metrics["무작위 선정 기대치"] = {
                "selected": window["budget"],
                "captured": window["budget"] * window["candidates"]["subscribed"].mean(),
            }
            for name, summary in metrics.items():
                references.append({"model_name": name, "fold": fold, "tie_rule": rule,
                                   **with_capture_ratios(summary, *denominators[rule])})

        for policy_id, policy in grid.items():
            selections, status = select_ilp(window, model, policy, ILP_TIE_RULES)
            for rule in ILP_TIE_RULES:
                row = {"policy_id": policy_id, "fold": fold, "tie_rule": rule,
                       **asdict(policy), "solver_status": status}
                if rule in selections:
                    metrics = selection_summary(window, selections[rule])
                    row.update(with_capture_ratios(metrics, *denominators[rule]))
                rows.append(row)

    validation = pd.DataFrame(rows)
    choices, frontier = pick_ilp_policies(validation)
    validation["pareto_capture_cell_tvd"] = validation["policy_id"].isin(frontier)
    validation["chosen_for"] = validation["policy_id"].map({
        policy_id: " / ".join(name for name, chosen in choices.items() if chosen == policy_id)
        for policy_id in choices.values()
    })
    return {name: grid[policy_id] for name, policy_id in choices.items()}, pd.concat(
        [validation, pd.DataFrame(references)], ignore_index=True,
    )


def main():
    train, test = chronological_split(load_campaign())
    points = training_split_points(train)
    with threadpool_limits(limits=1, user_api="blas"):
        windows = [
            prepare_window(train.iloc[:start], train.iloc[start:stop])
            for start, stop in zip(points, points[1:])
        ]
        balanced = select_balanced_policy(windows)
        model, use_secondary, _, _ = balanced
        policies = {
            "기존 스플라인": BASELINE_POLICY,
            "포착 유지": PRESERVE_CAPTURE_POLICY,
            "쏠림 완화": select_spread_policy(windows),
            "포착·쏠림 균형": balanced,
            "균형 모델 점수순": (model, use_secondary, None, None),
        }
        penalty_picks, penalty_trials = tune_penalty(windows, model, use_secondary)
        penalties = {
            **{f"직업·연령대 감쇠 ({floor:.0%})": strengths for floor, strengths in penalty_picks.items()},
            **PENALTY_RECHECKS,
        }
        ilp_picks, ilp_trials = validate_ilp(windows, model, use_secondary, policies, penalties)
        final_window = prepare_window(train, test)
        ilp_results = {
            policy: select_ilp(final_window, model, policy, ("seed_42",))
            for policy in dict.fromkeys(ilp_picks.values())
        }

    lists = existing_selections(final_window, policies, penalties, model, use_secondary, seeded=True)
    for floor in PENALTY_CAPTURE_FLOORS:
        if floor not in penalty_picks:
            print(f"내부 검증에서 포착 {floor:.0%} 조건을 충족한 감쇠 설정이 없습니다.")
    for name, (alpha, beta) in penalties.items():
        print(f"{name} 강도  직업 {alpha:g} · 연령대 {beta:g}")

    ilp_details = {}
    for name, policy in ilp_picks.items():
        selections, status = ilp_results[policy]
        ilp_details[name] = {"model_name": name, **asdict(policy), "solver_status": status}
        print(name, policy, status)
        if "seed_42" in selections:
            lists[name] = (model, selections["seed_42"])

    spline_capture, balanced_capture = (
        int(test["subscribed"].to_numpy()[lists[name][1]].sum())
        for name in ("기존 스플라인", "균형 모델 점수순")
    )
    tables, summaries = [], []
    for name, (model, positions) in lists.items():
        summary = {
            **ilp_details.get(name, {"model_name": name}),
            **with_capture_ratios(selection_summary(final_window, positions), spline_capture, balanced_capture),
        }
        if name in penalties:
            summary["alpha_job"], summary["beta_age"] = penalties[name]
        summaries.append(summary)
        tables.append(selection_by_group(test, final_window["scores"][model], positions, name))
    summaries.extend(details for name, details in ilp_details.items() if name not in lists)
    summaries.append({
        "model_name": "무작위 선정 기대치",
        **with_capture_ratios({"selected": final_window["budget"],
                               "captured": final_window["budget"] * test["subscribed"].mean()},
                              spline_capture, balanced_capture),
    })

    output = Path(__file__).resolve().parent / "results"
    output.mkdir(exist_ok=True)
    pd.concat(tables, ignore_index=True).to_csv(
        output / "tableau_selection_policy_comparison.csv", index=False, encoding="utf-8-sig",
    )
    summary = pd.DataFrame(summaries)
    summary.to_csv(output / "campaign_selection_policy_summary.csv", index=False, encoding="utf-8-sig")
    penalty_trials.to_csv(output / "campaign_penalty_validation.csv", index=False, encoding="utf-8-sig")
    ilp_trials.to_csv(output / "campaign_ilp_validation.csv", index=False, encoding="utf-8-sig")
    columns = ["model_name", "selected", "captured", "top_two_job_share", "largest_age_share",
               "age_40_to_49_selected", "age_40_to_49_captured", "jobs_not_selected", "cell_tvd"]
    print(summary[columns].to_string(index=False, float_format=lambda value: f"{value:.4f}"))


if __name__ == "__main__":
    main()
