"""Compare pre-contact feature sets and export the selected comparisons for Tableau."""

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from threadpoolctl import threadpool_limits

from bank_marketing.audit import capture_audit
from bank_marketing.data import chronological_split, load_campaign, top_tenth, training_split_points
from bank_marketing.evaluation import rank_scores
from bank_marketing.scoring import fit_age_spline, logistic_scores

FEATURES = ("job", "age", "marital", "education", "default", "housing", "loan")
BASELINE = ("job", "age")
GROUP = ["job", "age_group"]


def score_candidates(train, candidates, features):
    inputs = candidates[list(features)]
    if "age" in features:
        categories = [feature for feature in features if feature != "age"]
        return fit_age_spline(train, categories).decision_function(inputs)
    return logistic_scores(train, inputs)


def summarize_selection(selected):
    group_sizes = selected.groupby(GROUP, observed=True).size()
    age_sizes = selected["age_group"].value_counts()
    return {
        "captured": int(selected["subscribed"].sum()),
        "top_two_group_share": group_sizes.nlargest(2).sum() / len(selected),
        "largest_age_share": age_sizes.max() / len(selected),
    }


def validate_feature_sets(train):
    points = training_split_points(train)
    folds = [(train.iloc[:start], train.iloc[start:stop]) for start, stop in zip(points, points[1:])]
    rows = []
    for size in range(1, len(FEATURES) + 1):
        for features in combinations(FEATURES, size):
            by_tie_rule = {"source_row": [], "seed_42": []}
            for past, valid in folds:
                scores = score_candidates(past, valid, features)
                budget = top_tenth(valid)
                orders = {
                    "source_row": np.lexsort((valid.index.to_numpy(), -scores)),
                    "seed_42": rank_scores(scores),
                }
                for rule, order in orders.items():
                    by_tie_rule[rule].append(summarize_selection(valid.iloc[order[:budget]]))

            row = {"features": features, "feature_count": size}
            for rule, results in by_tie_rule.items():
                row[f"captured_{rule}"] = sum(run["captured"] for run in results)
                for metric in ("top_two_group_share", "largest_age_share"):
                    row[f"{metric}_{rule}"] = np.mean([run[metric] for run in results])
            rows.append(row)

    trials = pd.DataFrame(rows)
    trials["min_captured"] = trials[["captured_source_row", "captured_seed_42"]].min(axis=1)
    for metric in ("top_two_group_share", "largest_age_share"):
        trials[f"max_{metric}"] = trials[[f"{metric}_source_row", f"{metric}_seed_42"]].max(axis=1)
    return trials


def select_comparisons(trials):
    baseline = trials.loc[trials["features"].map(lambda features: features == BASELINE)].iloc[0]
    capture_columns = ["captured_source_row", "captured_seed_42"]
    retains_baseline = trials[capture_columns].ge(baseline[capture_columns]).all(axis=1)
    retains_90_percent = trials[capture_columns].ge(0.90 * baseline[capture_columns]).all(axis=1)
    most_captures = trials.sort_values(
        ["min_captured", "max_top_two_group_share", "feature_count"], ascending=[False, True, True],
    ).iloc[0]
    group_spread = trials.loc[retains_baseline].sort_values(
        ["max_top_two_group_share", "min_captured", "feature_count"], ascending=[True, False, True],
    ).iloc[0]
    age_spread = trials.loc[retains_90_percent].sort_values(
        ["max_largest_age_share", "max_top_two_group_share", "min_captured", "feature_count"],
        ascending=[True, True, False, True],
    ).iloc[0]
    return {
        "기존 스플라인": baseline,
        "검증 포착 최다": most_captures,
        "교차집단 분산": group_spread,
        "연령대 분산": age_spread,
    }


def selection_by_group(candidates, scores, positions, model_name):
    audit = capture_audit(candidates, positions, len(positions))
    audit["expected_subscriptions"] = expit(scores) * audit["selected"]
    counts = audit.groupby(GROUP, observed=True, sort=True).agg(
        test_records=("records", "sum"), subscribed=("subscribed", "sum"),
        selected=("selected", "sum"), captured=("captured", "sum"), missed=("missed", "sum"),
        expected_subscriptions=("expected_subscriptions", "sum"),
    ).reset_index()
    counts.insert(0, "model_name", model_name)
    return counts


def compare_on_test(train, test, comparisons):
    budget = top_tenth(test)
    group_results, headline_results = [], []
    for name, trial in comparisons.items():
        features = trial["features"]
        scores = score_candidates(train, test, features)
        positions = np.lexsort((test.index.to_numpy(), -scores))[:budget]
        selected = test.iloc[positions]
        headline_results.append({
            "model_name": name,
            "features": " + ".join(features),
            "selected": budget,
            **summarize_selection(selected),
            "middle_age_selected": int(selected["age"].between(30, 59).sum()),
        })

        group_results.append(selection_by_group(test, scores, positions, name))

    return pd.DataFrame(headline_results), pd.concat(group_results, ignore_index=True)


def main():
    train, test = chronological_split(load_campaign())
    with threadpool_limits(limits=1, user_api="blas"):
        trials = validate_feature_sets(train)
        comparisons = select_comparisons(trials)
        summary, group_results = compare_on_test(train, test, comparisons)

    labels = {trial["features"]: name for name, trial in comparisons.items()}
    trials["comparison"] = trials["features"].map(labels).fillna("")
    trials["features"] = trials["features"].map(" + ".join)
    output = Path(__file__).resolve().parent / "results"
    output.mkdir(exist_ok=True)
    trials.to_csv(output / "campaign_feature_trials.csv", index=False, encoding="utf-8-sig")
    group_results.to_csv(output / "tableau_feature_comparison.csv", index=False, encoding="utf-8-sig")
    print(summary.to_string(index=False, float_format=lambda value: f"{value:.2%}"))


if __name__ == "__main__":
    main()
