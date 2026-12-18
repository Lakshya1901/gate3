from itertools import product

import pytest

from gate3.batch import baseline, solve
from gate3.replay import replay
from gate3.scenarios import AT, family_wave, generate
from gate3.solver import distance_metres, exclusion_reasons


def objective(groups, sites, assignments):
    filled = {site.id: 0 for site in sites}
    placed = waiting = travel = 0
    for group in groups:
        if group.id not in assignments:
            continue
        site = next(site for site in sites if site.id == assignments[group.id])
        if exclusion_reasons(site, group.request, AT):
            return None
        filled[site.id] += group.request.size
        if filled[site.id] > site.available:
            return None
        placed += group.request.size
        waiting += int((AT - group.arrived).total_seconds())
        travel += distance_metres(site, group.request) * group.request.size
    peak = max(
        (1000 * (s.occupied + s.held + filled[s.id]) + s.capacity - 1) // s.capacity
        for s in sites
        if s.capacity
    )
    return -placed, -waiting, travel, peak


@pytest.mark.parametrize("seed", range(8))
def test_small_batches_match_exhaustive_oracle(seed):
    sites, waves, _ = generate(seed, "low")
    groups = [group for wave in waves for group in wave][:4]
    groups = [
        type(group)(group.id, group.request, AT - (group.arrived - AT))
        for group in groups
    ]
    decision = solve(groups, sites, AT, seed=seed)
    assert decision.status == "OPTIMAL"
    options = [None, *(site.id for site in sites)]
    universe = (
        objective(
            groups,
            sites,
            {
                group.id: site
                for group, site in zip(groups, assignments, strict=True)
                if site
            },
        )
        for assignments in product(options, repeat=len(groups))
    )
    assert objective(groups, sites, decision.assignments) == min(
        item for item in universe if item is not None
    )


def test_family_replay_strands_the_last_pair_only_in_baseline():
    traces = replay(3, "family", ("nearest", "batch"))
    assert [
        traces[policy]["frames"][-1]["people_placed"] for policy in ("nearest", "batch")
    ] == [4, 6]
    assert [
        traces[policy]["frames"][-1]["people_waiting"]
        for policy in ("nearest", "batch")
    ] == [2, 0]
    assert all(
        frame["violations"] == 0
        for trace in traces.values()
        for frame in trace["frames"]
    )


def test_budget_fallback_is_deterministic():
    sites, waves, _ = family_wave()
    decision = solve(waves[0], sites, AT, budget_ms=0)
    assert decision.status == "UNKNOWN" and decision.fallback
    assert decision.assignments == baseline(waves[0], sites, AT, "online")


def test_default_playback_matches_saved_decisions():
    from gate3.api import recorded_replays

    for scenario, record in recorded_replays().items():
        replayed = replay(record["seed"], scenario, record["policies"])
        for policy, trace in replayed.items():
            assert trace["frames"] == record["traces"][policy]["frames"]
