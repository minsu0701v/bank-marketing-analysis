"""Select a fixed contact budget under simultaneous job and age constraints."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix, vstack
from scipy.special import expit


@dataclass(frozen=True)
class ContactCaps:
    job_cap: int
    age_cap: int
    age_floor: str
    min_per_job: bool


def contact_constraints(window, policy):
    jobs, ages, budget = window["job_codes"], window["age_codes"], window["budget"]
    job_sizes, age_sizes = np.bincount(jobs), np.bincount(ages)
    job_lower = np.minimum(int(policy.min_per_job), job_sizes)
    job_upper = np.minimum(budget * policy.job_cap // 100, job_sizes)
    age_upper = np.minimum(budget * policy.age_cap // 100, age_sizes)
    if policy.age_floor == "capped_5":
        age_lower = np.minimum(budget * 5 // 100, budget * age_sizes // (2 * len(ages)))
    else:
        ratio = int(policy.age_floor.removeprefix("proportional_"))
        age_lower = budget * ratio * age_sizes // (100 * len(ages))
    age_lower = np.minimum(age_lower, age_sizes)
    lower = np.r_[budget, job_lower, age_lower]
    upper = np.r_[budget, job_upper, age_upper]
    if (np.any(lower > upper) or job_lower.sum() > budget or age_lower.sum() > budget
            or job_upper.sum() < budget or age_upper.sum() < budget):
        return None

    columns = np.arange(len(jobs))
    rows = np.r_[np.zeros(len(jobs), dtype=int), jobs + 1, ages + 1 + len(job_sizes)]
    matrix = coo_matrix((np.ones(len(rows)), (rows, np.tile(columns, 3))), shape=(len(lower), len(jobs)))
    return LinearConstraint(matrix.tocsc(), lower, upper)


def select_ilp(window, model, policy, tie_rules):
    constraints = contact_constraints(window, policy)
    if constraints is None:
        return {}, "infeasible_precheck"

    # Job-to-age edges with integer bounds form a flow polytope. Its LP vertices are integral.
    # Lock each optimal face with active bounds rather than adding a dense objective constraint.
    primary = expit(window["scores"][model])
    secondary = window["secondary_scores"]
    matrix = constraints.A
    group_matrix = vstack((matrix[1:], -matrix[1:]), format="csc")
    lower, upper = constraints.lb.copy(), constraints.ub.copy()
    variable_lower, variable_upper = np.zeros(len(primary)), np.ones(len(primary))
    objective_values = []
    for stage, objective in (("primary", primary), ("secondary", secondary)):
        result = linprog(
            -objective * 1e6, A_eq=matrix[:1], b_eq=lower[:1],
            A_ub=group_matrix, b_ub=np.r_[upper[1:], -lower[1:]],
            bounds=np.column_stack((variable_lower, variable_upper)), method="highs-ds",
        )
        if result.status == 2 and stage == "primary":
            return {}, "infeasible_solver"
        if result.status != 0:
            return {}, f"solver_error_{stage}_{result.status}"
        objective_values.append(float(objective @ result.x))
        # Complementary slackness holds for every optimum of this stage.
        upper_dual, lower_dual = np.split(result.ineqlin.marginals, 2)
        new_lower = np.where(upper_dual < -1e-7, upper[1:], lower[1:])
        upper[1:] = np.where(lower_dual < -1e-7, lower[1:], upper[1:])
        lower[1:] = new_lower
        new_lower = np.where(result.upper.marginals < -1e-7, variable_upper, variable_lower)
        variable_upper = np.where(result.lower.marginals > 1e-7, variable_lower, variable_upper)
        variable_lower = new_lower

    selections = {}
    bounds = Bounds(variable_lower, variable_upper)
    face = LinearConstraint(matrix, lower, upper)
    for rule in tie_rules:
        rank = window["tie_orders"][rule]
        last = milp(rank, integrality=np.ones(len(primary), dtype=int), bounds=bounds,
                    constraints=face, options={"mip_rel_gap": 0.0})
        if last.status != 0:
            return {}, f"solver_error_tie_break_{last.status}"
        flags = np.rint(last.x)
        counts = constraints.A @ flags
        if (np.any(counts < constraints.lb) or np.any(counts > constraints.ub)
                or abs(primary @ flags - objective_values[0]) > 1e-9
                or abs(secondary @ flags - objective_values[1]) > 1e-9):
            return {}, "solver_error_solution_check"
        selections[rule] = np.flatnonzero(flags)
    return selections, "optimal"
