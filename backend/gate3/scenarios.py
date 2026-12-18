"""Synthetic inputs for the replay and benchmark. Independent of scoring."""

import random
from datetime import UTC, datetime, timedelta

from .batch import Group
from .models import MatchRequest
from .storage import seed as facility_seed

SCENARIOS = {
    "historical": ("11 December occupancy", "Historical occupancy"),
    "family": (
        "Keep two families together",
        "One simultaneous wave of two singles and two pairs.",
    ),
    "surge": (
        "Demand surge",
        "More groups arrive than the cluster has space to accept.",
    ),
    "closure": (
        "Shelter closure",
        "Intake pauses before the next wave; earlier placements stay put.",
    ),
    "access": (
        "Access bottleneck",
        "Groups requiring verified wheelchair access compete for limited places.",
    ),
    "race": (
        "Last-place race",
        "Two separate volunteers compete for one available place.",
    ),
    "retry": (
        "Lost-response retry",
        "A response is discarded after commit and the same key is retried.",
    ),
    "expiry": (
        "15-second expiry",
        "A confirmed code expires; the next access releases the held place.",
    ),
}
LIVE = {"race", "retry", "expiry"}
AT = datetime(2026, 12, 17, 5, 0, tzinfo=UTC)


def family_wave():
    ledger = facility_seed(AT)
    sites = [
        ledger.shelters["lotus"].model_copy(
            update={
                "capacity": 3,
                "occupied": 0,
                "name": "Shelter A",
                "accessibility": [],
            }
        ),
        ledger.shelters["cedar"].model_copy(
            update={
                "capacity": 3,
                "occupied": 0,
                "name": "Shelter B",
                "policy": "general",
                "accessibility": [],
            }
        ),
    ]
    groups = [
        Group(f"G{index + 1}", MatchRequest(size=size), AT)
        for index, size in enumerate((1, 1, 2, 2))
    ]
    return sites, [groups], frozenset()


def generate(seed: int, scenario: str):
    if scenario == "family":
        return family_wave()
    rng = random.Random(seed)
    sites = list(facility_seed(AT).shelters.values())
    sites[-1] = sites[-1].model_copy(
        update={"last_verified": AT - timedelta(minutes=3)}
    )
    length = rng.randint(5, 10) if scenario == "low" else rng.randint(12, 22)
    groups = []
    for index in range(length):
        size = rng.choice(
            (1, 1, 2, 3, 4, 5) if scenario in {"surge", "families"} else (1, 1, 1, 2, 3)
        )
        profile = "family" if size >= 2 else rng.choice(("general", "women", "men"))
        requirements = MatchRequest(
            landmark=rng.choice(("gate3", "metro", "trauma")),
            size=size,
            profile=profile,
            access=["wheelchair"]
            if rng.random() < (0.66 if scenario == "access" else 0.17)
            else [],
        )
        groups.append(
            Group(
                f"G{index:02}", requirements, AT + timedelta(minutes=rng.randint(0, 19))
            )
        )
    waves = [
        [g for g in groups if left <= (g.arrived - AT).total_seconds() / 60 < right]
        for left, right in [(0, 5), (5, 10), (10, 15), (15, 20)]
    ]
    return sites, waves, frozenset({1, 2, 3} if scenario == "closure" else set())
