"""Record default-seed decisions for reproducible Winter Replay playback."""

import json
from pathlib import Path

from gate3.replay import replay
from gate3.scenarios import SCENARIOS

DESTINATION = Path(__file__).resolve().parents[1] / "backend/data/replay-defaults.json"
DEFAULT_SEED = 3


def main():
    runs = {}
    for scenario in ("family", "surge", "closure", "access"):
        policies = (
            ("nearest", "batch")
            if scenario == "family"
            else ("nearest-online", "online")
        )
        runs[scenario] = {
            "scenario": scenario,
            "seed": DEFAULT_SEED,
            "policies": policies,
            "description": SCENARIOS[scenario][1],
            "dataset": "Simulation",
            "trace_environment": "Local",
            "traces": replay(DEFAULT_SEED, scenario, policies),
        }
    DESTINATION.write_text(
        json.dumps(runs, separators=(",", ":"), sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
