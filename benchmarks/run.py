"""Compare policies on identical generated inputs and retain every outcome."""

import argparse
import hashlib
import json
import platform
import statistics
from pathlib import Path

import ortools

from gate3.replay import policy_trace
from gate3.scenarios import generate
from gate3.solver import EXTRA_JOURNEY_METRES, FRESHNESS_MINUTES

ROOT = Path(__file__).resolve().parent
MIX = ("low", "surge", "families", "access", "closure")
ONLINE = ("nearest-online", "online")
WAVES = ("nearest", "largest", "batch")


def digest(items):
    return hashlib.sha256(
        json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def summary(samples):
    ordered = sorted(samples)
    return {
        "samples": len(ordered),
        "p50_ms": round(statistics.median(ordered), 4),
        "p95_ms": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 4),
    }


def summarize(traces):
    record = traces["frames"][-1]
    return {
        "placed": record["people_placed"],
        "unplaced": record["people_waiting"],
        "families": record["families"],
        "travel_person_metres": record["travel_m"],
        "wait_person_seconds_placed": traces["wait_seconds_placed"],
        "wait_person_seconds_unplaced": traces["unplaced_wait_seconds"],
        "violations": record["violations"],
        "fallbacks": traces["fallbacks"],
        "status": traces["solver_statuses"],
        "latency": summary(traces["timings_ms"]),
    }


def compare(cases, better, baseline):
    result = {key: 0 for key in ("wins", "ties", "losses")}
    for case in cases:
        left, right = (
            case["policies"][better]["placed"],
            case["policies"][baseline]["placed"],
        )
        result["wins" if left > right else "ties" if left == right else "losses"] += 1
    return result


def run(count):
    cases, samples = [], {policy: [] for policy in ONLINE + WAVES}
    for seed in range(count):
        scenario = MIX[seed % len(MIX)]
        sites, waves, closure = generate(seed, scenario)
        input_hash = digest(
            {
                "shelters": [site.model_dump(mode="json") for site in sites],
                "waves": [
                    [
                        (g.id, g.arrived.isoformat(), g.request.model_dump())
                        for g in wave
                    ]
                    for wave in waves
                ],
                "closures": sorted(closure),
            }
        )
        policies = {}
        for policy, latency_samples in samples.items():
            trace = policy_trace(seed, scenario, policy, sites, waves, closure)
            policies[policy] = summarize(trace)
            latency_samples.extend(trace["timings_ms"])
            if policies[policy]["violations"] or {"MODEL_INVALID", "INFEASIBLE"} & set(
                policies[policy]["status"]
            ):
                raise ValueError(f"Invalid policy outcome: {seed} {policy}")
        cases.append(
            {
                "seed": seed,
                "scenario": scenario,
                "input_hash": input_hash,
                "policies": policies,
            }
        )

    outcomes = {}
    fields = (
        "placed",
        "unplaced",
        "families",
        "travel_person_metres",
        "wait_person_seconds_placed",
        "wait_person_seconds_unplaced",
        "violations",
        "fallbacks",
    )
    for policy, times in samples.items():
        totals = {
            field: sum(case["policies"][policy][field] for case in cases)
            for field in fields
        }
        totals["travel_per_person"] = round(
            totals["travel_person_metres"] / max(totals["placed"], 1), 2
        )
        totals["latency"] = summary(times)
        outcomes[policy] = totals

    report = {
        "dataset": "Simulation",
        "environment": "Local",
        "nights": count,
        "runtime": {
            "os": platform.system(),
            "hardware": platform.machine(),
            "python": platform.python_version(),
            "ortools": ortools.__version__,
        },
        "source_hash": digest(
            {
                name: (ROOT.parent / "backend/gate3" / name).read_text()
                for name in (
                    "batch.py",
                    "replay.py",
                    "scenarios.py",
                    "solver.py",
                    "storage.py",
                )
            }
        ),
        "policy_config": {
            "freshness_min": FRESHNESS_MINUTES,
            "extra_journey_max_m": EXTRA_JOURNEY_METRES,
            "scarcity_penalty": 250,
            "occupancy_threshold_pct": 80,
            "occupancy_weight": 5,
            "batch_budget_ms": 500,
            "workers": 1,
            "distance": "straight_line",
        },
        "online_vs_nearest": compare(cases, "online", "nearest-online"),
        "batch_vs_nearest": compare(cases, "batch", "nearest"),
        "batch_vs_largest": compare(cases, "batch", "largest"),
        "totals": outcomes,
        "cases": cases,
    }
    (ROOT / "results.json").write_text(
        json.dumps(report, separators=(",", ":"), sort_keys=True) + "\n"
    )
    return report


def markdown(report):
    lines = [
        "# Synthetic allocation benchmark",
        "",
        f"{report['nights']:,} synthetic nights · Local · Python {report['runtime']['python']} · OR-Tools {report['runtime']['ortools']}",
        "",
        "Online policies saw one arrival at a time. Wave policies saw the same pending groups at each five-minute decision point. Shelter closures affected the same decisions. All policies used one eligibility check and straight-line distance.",
        "",
        "| Policy | Placed | Unplaced | Families together | Travel m per person placed | Placed wait person-seconds | Unplaced wait person-seconds | p50 / p95 ms | Samples | Solver fallbacks | Violations |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |",
    ]
    for name, row in report["totals"].items():
        latency = row["latency"]
        lines.append(
            f"| {name} | {row['placed']} | {row['unplaced']} | {row['families']} | {row['travel_per_person']} | {row['wait_person_seconds_placed']} | {row['wait_person_seconds_unplaced']} | {latency['p50_ms']} / {latency['p95_ms']} | {latency['samples']} | {row['fallbacks']} | {row['violations']} |"
        )
    lines.append("")
    for label, key in [
        ("Gate 3 online vs nearest-first online", "online_vs_nearest"),
        ("CP-SAT vs nearest-first wave", "batch_vs_nearest"),
        ("CP-SAT vs largest-first wave", "batch_vs_largest"),
    ]:
        result = report[key]
        lines.append(
            f"- {label} by people placed: {result['wins']} wins, {result['ties']} ties, {result['losses']} losses."
        )
    lines += [
        "",
        "Results measure generated inputs under a simulation policy. Travel uses synthetic coordinates. Timings use one local runner and are not AWS endpoint timings. The JSON preserves each case, configuration, input hash and solver status.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--nights", type=int, default=1000)
    args = parser.parse_args()
    report = run(args.nights)
    (ROOT / "REPORT.md").write_text(markdown(report))
    print(markdown(report))
