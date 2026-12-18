from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from time import monotonic

from ortools.sat.python import cp_model

from .models import MatchRequest, Shelter, ShelterId
from .solver import distance_metres, exclusion_reasons, rank


@dataclass(frozen=True)
class Group:
    id: str
    request: MatchRequest
    arrived: datetime


@dataclass(frozen=True)
class Decision:
    assignments: dict[str, ShelterId]
    status: str
    fallback: bool
    seed: int
    elapsed_ms: float
    stages: tuple[str, ...]


def feasible(shelters, group, at):
    return [site for site in shelters if not exclusion_reasons(site, group.request, at)]


def put(shelters, site_id, size):
    site = shelters[site_id]
    shelters[site_id] = site.model_copy(update={"occupied": site.occupied + size})


def baseline(groups, shelters, at, policy="nearest"):
    remaining = {site.id: site for site in shelters}
    assignments = {}
    ordered = sorted(
        groups,
        key=lambda g: (-g.request.size if policy == "largest" else 0, g.arrived, g.id),
    )
    for group in ordered:
        if policy == "online":
            choices, _ = rank(list(remaining.values()), group.request, at)
            site = choices[0].shelter if choices else None
        else:
            site = min(
                feasible(remaining.values(), group, at),
                key=lambda s: (distance_metres(s, group.request), s.id),
                default=None,
            )
        if site:
            assignments[group.id] = site.id
            put(remaining, site.id, group.request.size)
    return assignments


def validate(groups, shelters, at, assignments):
    by_group = {group.id: group for group in groups}
    remaining = {site.id: site for site in shelters}
    for group_id, site_id in assignments.items():
        group = by_group[group_id]
        site = remaining[site_id]
        if exclusion_reasons(site, group.request, at):
            raise ValueError(f"Invalid batch assignment for {group_id} at {site_id}")
        put(remaining, site.id, group.request.size)


def solve(
    groups: list[Group],
    shelters: list[Shelter],
    at: datetime,
    *,
    seed: int = 3,
    budget_ms: int = 500,
    elapsed: Callable[[], float] = monotonic,
) -> Decision:
    if not 2 <= len(groups) <= 25:
        raise ValueError("Batch placement needs 2–25 known groups.")
    start = elapsed()
    groups = sorted(groups, key=lambda row: (row.arrived, row.id))
    if any(group.arrived > at for group in groups):
        raise ValueError("A batch may only use arrivals known at its decision point.")
    shelters = sorted(shelters, key=lambda site: site.id)
    model = cp_model.CpModel()
    variables = {
        (group.id, site.id): model.new_bool_var(f"{group.id}:{site.id}")
        for group in groups
        for site in feasible(shelters, group, at)
    }
    for group in groups:
        model.add(
            sum(var for (group_id, _), var in variables.items() if group_id == group.id)
            <= 1
        )
    peak = model.new_int_var(0, 1000, "peak_per_mille")
    for site in shelters:
        filled = sum(
            group.request.size * variables[(group.id, site.id)]
            for group in groups
            if (group.id, site.id) in variables
        )
        model.add(filled <= site.available)
        if site.capacity:
            model.add(
                1000 * (site.occupied + site.held + filled) <= peak * site.capacity
            )
    pairs = [
        (g, s, variables[(g.id, s.id)])
        for g in groups
        for s in shelters
        if (g.id, s.id) in variables
    ]
    stages = (
        (True, sum(g.request.size * var for g, _, var in pairs)),
        (
            True,
            sum(
                max(0, int((at - g.arrived).total_seconds())) * var
                for g, _, var in pairs
            ),
        ),
        (
            False,
            sum(
                distance_metres(s, g.request) * g.request.size * var
                for g, s, var in pairs
            ),
        ),
        (False, peak),
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    deadline = start + min(budget_ms, 500) / 1000
    statuses = []
    incumbent = None
    for maximize, objective in stages:
        remaining = deadline - elapsed()
        if remaining <= 0:
            statuses.append("UNKNOWN")
            break
        solver.parameters.max_time_in_seconds = remaining
        if maximize:
            model.maximize(objective)
        else:
            model.minimize(objective)
        status = solver.solve(model)
        statuses.append(solver.status_name(status))
        if status in {cp_model.MODEL_INVALID, cp_model.INFEASIBLE}:
            return Decision(
                {},
                statuses[-1],
                False,
                seed,
                (elapsed() - start) * 1000,
                tuple(statuses),
            )
        if status == cp_model.UNKNOWN:
            break
        incumbent = {
            (group_id): shelter_id
            for (group_id, shelter_id), var in variables.items()
            if solver.value(var)
        }
        if status == cp_model.FEASIBLE:
            break
        model.add(objective == solver.value(objective))
    fallback = incumbent is None
    assignments = baseline(groups, shelters, at, "online") if fallback else incumbent
    validate(groups, shelters, at, assignments)
    status = (
        "OPTIMAL"
        if statuses == ["OPTIMAL"] * len(stages)
        else "FEASIBLE"
        if incumbent is not None
        else statuses[-1]
    )
    return Decision(
        assignments, status, fallback, seed, (elapsed() - start) * 1000, tuple(statuses)
    )
