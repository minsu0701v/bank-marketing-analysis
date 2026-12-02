"""Replay chronological contact decisions with feedback only from selected records."""

import numpy as np
import pandas as pd
from scipy.sparse import issparse
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

REPLAY_STRATEGIES = {
    "A": ("고정 점수순", 0, False),
    "B": ("순차 학습", 0, True),
    "C": ("탐색 5%", 5, True),
    "D": ("탐색 10%", 10, True),
    "E": ("탐색 20%", 20, True),
}


class CampaignReplay:
    """Share the fixed feature transformation across simulation runs."""

    def __init__(self, train, test, budget, fitted_model):
        self.round_count = 10
        self.batches = np.array_split(np.arange(len(test)), self.round_count)
        self.budgets = [
            budget // self.round_count + int(i < budget % self.round_count)
            for i in range(self.round_count)
        ]

        # The transformation stays fixed. Repeated job-age rows give identical features,
        # so the coefficient update uses one weighted row per label and job-age pair.
        self._model = fitted_model
        replay_fields = ["job", "age"]
        replay_inputs = pd.concat([train[replay_fields], test[replay_fields]], ignore_index=True)
        replay_ids, replay_levels = pd.factorize(pd.MultiIndex.from_frame(replay_inputs))
        train_ids = replay_ids[:len(train)]
        self._test_ids = replay_ids[len(train):]
        self._design = self._model[0].transform(replay_levels.to_frame(index=False, name=replay_fields))
        if issparse(self._design):
            self._design = self._design.toarray()
        n_replay_levels = len(replay_levels)
        self._training_n = np.bincount(train_ids, minlength=n_replay_levels)
        self._training_yes = np.bincount(
            train_ids, weights=train["subscribed"], minlength=n_replay_levels
        ).astype(int)
        self._fit_design = np.concatenate([self._design, self._design])
        self._fit_labels = np.repeat([0, 1], n_replay_levels)
        self._initial_scores = self._model[-1].decision_function(self._design)
        self.outcomes = test["subscribed"].to_numpy(dtype=int)

        self._discovery_ids, self._discovery_groups = pd.factorize(pd.MultiIndex.from_frame(test[["job", "age_group"]]))
        self._n_discovery_groups = len(self._discovery_groups)

    def _exploration_by_round(self, percent):
        cumulative_calls = np.r_[0, np.cumsum(self.budgets)]
        return np.diff((cumulative_calls * percent + 50) // 100)


    def _updated_scores(self, total, yes):
        weights = np.r_[total - yes, yes]
        observed = weights > 0
        model = LogisticRegression(**self._model[-1].get_params())
        model.fit(self._fit_design[observed], self._fit_labels[observed], sample_weight=weights[observed])
        return model.decision_function(self._design)


    def run_strategy(self, seed, strategy, outcomes):
        _, exploration_percent, update = REPLAY_STRATEGIES[strategy]
        exploration_budgets = self._exploration_by_round(exploration_percent)
        total, yes = self._training_n.copy(), self._training_yes.copy()
        scores = self._initial_scores
        exploit_n = np.zeros(self._n_discovery_groups, dtype=int)
        explore_n = np.zeros(self._n_discovery_groups, dtype=int)
        explore_yes = np.zeros(self._n_discovery_groups, dtype=int)
        discoveries = {}
        past_calls, past_yes = [], []
        rounds = []

        for i, (candidates, budget, explore_budget) in enumerate(zip(
            self.batches, self.budgets, exploration_budgets
        ), start=1):
            tie_random = np.random.default_rng(np.random.SeedSequence([seed, i, 0]))
            tie_order = tie_random.permutation(candidates)
            ranked = tie_order[np.argsort(-scores[self._test_ids[tie_order]], kind="stable")]
            exploitation = ranked[:budget - explore_budget]
            explore_random = np.random.default_rng(np.random.SeedSequence([seed, i, 1]))
            exploratory_order = explore_random.permutation(candidates)
            eligible = np.isin(exploratory_order, ranked[budget:])
            exploration = exploratory_order[eligible][:explore_budget]
            selected = np.r_[exploitation, exploration]

            # The strategy receives outcomes after it commits to the current list.
            revealed = outcomes[selected]
            explored_outcomes = revealed[len(exploitation):]
            groups = self._discovery_ids[selected]
            np.add.at(exploit_n, groups[:len(exploitation)], 1)
            np.add.at(explore_n, groups[len(exploitation):], 1)
            np.add.at(explore_yes, groups[len(exploitation):], explored_outcomes)
            past_calls.append(np.bincount(groups, minlength=self._n_discovery_groups))
            past_yes.append(np.bincount(groups, weights=revealed, minlength=self._n_discovery_groups))
            qualifying = np.flatnonzero(
                (exploit_n == 0) & (explore_n >= 10)
                & (explore_yes * explore_n.sum() > explore_n * explore_yes.sum())
            )
            for group in qualifying:
                if group not in discoveries:
                    job, age_group = self._discovery_groups[group]
                    discoveries[group] = {
                        "seed": seed, "strategy": strategy, "first_round": i, "job": job,
                        "age_group": age_group, "calls_at_discovery": int(explore_n[group]),
                        "yes_at_discovery": int(explore_yes[group]),
                    }

            rounds.append({
                "seed": seed, "strategy": strategy, "round": i, "calls": len(selected),
                "explore_calls": len(exploration), "explore_yes": int(explored_outcomes.sum()),
                "yes": int(revealed.sum()), "picked": selected, "score_only": ranked[:budget],
            })
            if update and i < self.round_count:
                np.add.at(total, self._test_ids[selected], 1)
                np.add.at(yes, self._test_ids[selected], revealed)
                scores = self._updated_scores(total, yes)

        for group, record in discoveries.items():
            after = record["first_round"]
            record["later_calls"] = int(sum(row[group] for row in past_calls[after:]))
            record["later_yes"] = int(sum(row[group] for row in past_yes[after:]))
        return rounds, list(discoveries.values())


def simulate_campaigns(train, test, budget, fitted_model):
    """Compare the five strategies over 100 paired random seeds."""
    replay = CampaignReplay(train, test, budget, fitted_model)
    replay_seeds = range(100)
    replay_logs, replay_discoveries = [], []
    with threadpool_limits(limits=1, user_api="blas"):
        for seed in replay_seeds:
            for strategy in REPLAY_STRATEGIES:
                rounds, found = replay.run_strategy(seed, strategy, replay.outcomes)
                replay_logs.extend(rounds)
                replay_discoveries.extend(found)

    # Counterfactual labels are read here, after all lists and updates are complete.
    replay_results = pd.DataFrame(replay_logs)
    replay_results["score_only_yes"] = replay_results["score_only"].map(
        lambda indices: replay.outcomes[indices].sum()
    )
    updated_only = replay_results.loc[replay_results["strategy"].eq("B"), ["seed", "round", "yes"]]
    replay_results = replay_results.merge(
        updated_only.rename(columns={"yes": "B_yes"}), on=["seed", "round"], validate="many_to_one"
    ).sort_values(["seed", "strategy", "round"], ignore_index=True)
    replay_results["selection_delta"] = replay_results["yes"] - replay_results["score_only_yes"]
    replay_results["update_delta_vs_B"] = replay_results["score_only_yes"] - replay_results["B_yes"]
    replay_results["net_vs_B"] = replay_results["yes"] - replay_results["B_yes"]
    replay_results["round_rate"] = 100 * replay_results["yes"] / replay_results["calls"]
    replay_groups = replay_results.groupby(["seed", "strategy"], sort=False)
    replay_results["cumulative_yes"] = replay_groups["yes"].cumsum()
    replay_results["cumulative_calls"] = replay_groups["calls"].cumsum()
    replay_results["cumulative_rate"] = 100 * replay_results["cumulative_yes"] / replay_results["cumulative_calls"]
    replay_results["cumulative_net_vs_B"] = replay_groups["net_vs_B"].cumsum()

    replay_totals = replay_groups[[
        "yes", "explore_calls", "explore_yes", "selection_delta", "update_delta_vs_B", "net_vs_B",
    ]].sum().reset_index()
    static_totals = replay_totals.loc[replay_totals["strategy"].eq("A"), ["seed", "yes"]]
    replay_totals = replay_totals.merge(
        static_totals.rename(columns={"yes": "A_yes"}), on="seed", validate="many_to_one"
    )
    replay_totals["net_vs_A"] = replay_totals["yes"] - replay_totals["A_yes"]

    replay_summary = replay_totals.groupby("strategy").agg(
        평균_가입=("yes", "mean"),
        탐색_전화=("explore_calls", "first"),
        탐색_가입=("explore_yes", "mean"),
        A_대비=("net_vs_A", "mean"),
        B_대비=("net_vs_B", "mean"),
        B보다_높은_시드_수=("net_vs_B", lambda counts: counts.gt(0).sum()),
    )
    replay_summary["시드 42 가입"] = replay_totals.loc[replay_totals["seed"].eq(42)].set_index("strategy")["yes"]
    replay_summary["전략"] = [name for name, _, _ in REPLAY_STRATEGIES.values()]

    replay_round_summary = replay_results.groupby(["round", "strategy"]).agg(
        전화=("calls", "first"),
        탐색_전화=("explore_calls", "first"),
        평균_가입=("yes", "mean"),
        평균_회차_가입률=("round_rate", "mean"),
        평균_누적_가입=("cumulative_yes", "mean"),
        평균_누적_가입률=("cumulative_rate", "mean"),
        평균_B_대비_누적_가입_차이=("cumulative_net_vs_B", "mean"),
    )

    replay_attribution = (
        replay_totals.loc[replay_totals["explore_calls"].gt(0)]
        .groupby("strategy")[["explore_calls", "update_delta_vs_B", "selection_delta", "net_vs_B"]]
        .mean().rename(columns={
            "explore_calls": "탐색 전화", "update_delta_vs_B": "후속 점수 변화의 가입 차이 vs B",
            "selection_delta": "탐색 자리 교체의 가입 차이", "net_vs_B": "순 가입 차이 vs B",
        })
    )
    replay_attribution["탐색 전화 1건당 후속 가입 차이"] = (
        replay_attribution["후속 점수 변화의 가입 차이 vs B"] / replay_attribution["탐색 전화"]
    )

    replay_discovery_table = pd.DataFrame(replay_discoveries, columns=[
        "seed", "strategy", "first_round", "job", "age_group", "calls_at_discovery",
        "yes_at_discovery", "later_calls", "later_yes",
    ])
    replay_discovery_table["rate_at_discovery"] = (
        100 * replay_discovery_table["yes_at_discovery"] / replay_discovery_table["calls_at_discovery"]
    )
    replay_discovery_summary = replay_discovery_table.groupby(["strategy", "job", "age_group"]).agg(
        발견_시드_수=("seed", "nunique"),
        발견시_평균_탐색_전화=("calls_at_discovery", "mean"),
        발견시_평균_가입률=("rate_at_discovery", "mean"),
    ).sort_values("발견_시드_수", ascending=False)
    return {
        "summary": replay_summary,
        "by_round": replay_round_summary,
        "attribution": replay_attribution,
        "seed_42_discoveries": replay_discovery_table.loc[replay_discovery_table["seed"].eq(42)],
        "discovery_summary": replay_discovery_summary,
    }
