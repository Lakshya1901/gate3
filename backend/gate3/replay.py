from datetime import timedelta
from time import monotonic

from .batch import baseline, put, solve, validate
from .scenarios import AT, generate
from .solver import distance_metres


def replay(seed, scenario, policies):
    sites, waves, closures = generate(seed, scenario)
    return {
        policy: policy_trace(seed, scenario, policy, sites, waves, closures)
        for policy in policies
    }


def policy_trace(seed, scenario, policy, sites, waves, closures):
    stock = {site.id: site for site in sites}
    waiting = {}
    placed, travel, families, wait_seconds, observed = 0, 0, 0, 0, 0
    frames, timings, statuses, fallbacks = [], [], [], 0
    decision_index = 0

    def frame(event, detail, wave, holdings=0):
        frames.append(
            {
                "event": event,
                "detail": detail,
                "wave": wave,
                "decision": decision_index,
                "people_placed": placed,
                "people_waiting": sum(g.request.size for g in waiting.values()),
                "travel_m": travel,
                "families": families,
                "held": holdings,
                "violations": 0,
                "stock": [
                    {
                        "id": id,
                        "name": site.name,
                        "free": site.available,
                        "occupied": site.occupied,
                        "held": site.held,
                        "paused": site.intake == "paused",
                    }
                    for id, site in stock.items()
                ],
            }
        )

    frame("start", "Shelters opened with synthetic inventory.", 0)
    for index, wave in enumerate(waves):
        decision_index = 0
        wave_at = (
            AT if scenario == "family" else AT + timedelta(minutes=5 * (index + 1))
        )
        if index in closures and stock["lotus"].intake != "paused":
            stock["lotus"] = stock["lotus"].model_copy(update={"intake": "paused"})
            frame(
                "intake_paused",
                "Lotus paused intake. Existing placements are preserved.",
                index + 1,
            )
        observed += sum(group.request.size for group in wave)
        online = policy in {"nearest-online", "online"}
        if online:
            windows = [
                [group] for group in sorted(wave, key=lambda g: (g.arrived, g.id))
            ]
        else:
            waiting.update((group.id, group) for group in wave)
            frame(
                "arrivals",
                f"{len(wave)} {'group' if len(wave) == 1 else 'groups'} reached the decision window.",
                index + 1,
            )
            windows = [list(waiting.values())]
        for candidates in windows:
            if not candidates:
                continue
            if online:
                decision_index += 1
                group = candidates[0]
                waiting[group.id] = group
                frame(
                    "arrivals",
                    f"{group.id} arrived with {group.request.size} people.",
                    index + 1,
                )
            at = candidates[0].arrived if online else wave_at
            now = monotonic()
            if policy == "batch" and len(candidates) >= 2:
                decision = solve(candidates, list(stock.values()), at, seed=seed)
                choices = decision.assignments
                statuses.append(decision.status)
                fallbacks += decision.fallback
            else:
                method = {"nearest-online": "nearest", "batch": "online"}.get(
                    policy, policy
                )
                choices = baseline(candidates, list(stock.values()), at, method)
            timings.append(round((monotonic() - now) * 1000, 4))
            validate(candidates, list(stock.values()), at, choices)
            for group_id, site_id in choices.items():
                group = waiting[group_id]
                size = group.request.size
                site = stock[site_id]
                frame(
                    "recommendation",
                    f"{group_id} · {size} {'person' if size == 1 else 'people'} → {site.name}.",
                    index + 1,
                )
                stock[site_id] = site.model_copy(update={"held": site.held + size})
                frame(
                    "hold",
                    f"{site.name} holds {size} places. Awaiting caretaker.",
                    index + 1,
                    holdings=size,
                )
                stock[site_id] = site
                put(stock, site_id, size)
                waiting.pop(group_id)
                placed += size
                travel += size * distance_metres(site, group.request)
                families += group.request.profile == "family"
                wait_seconds += max(0, int((at - group.arrived).total_seconds())) * size
                frame(
                    "check_in",
                    f"Simulated caretaker confirmed and checked in {group_id} together.",
                    index + 1,
                )
        if waiting:
            frame(
                "waiting",
                f"{len(waiting)} {'group' if len(waiting) == 1 else 'groups'} still waiting for a compatible space.",
                index + 1,
            )
    assert placed + sum(group.request.size for group in waiting.values()) == observed
    return {
        "frames": frames,
        "timings_ms": timings,
        "solver_statuses": statuses,
        "fallbacks": fallbacks,
        "wait_seconds_placed": wait_seconds,
        "unplaced_wait_seconds": sum(
            max(0, int((AT + timedelta(minutes=20) - g.arrived).total_seconds()))
            * g.request.size
            for g in waiting.values()
        ),
    }
