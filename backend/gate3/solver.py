from datetime import datetime
from math import asin, cos, radians, sin, sqrt

from .models import Excluded, MatchRequest, Option, Reason, Score, Shelter

FRESHNESS_MINUTES = 90
EXTRA_JOURNEY_METRES = 350
LANDMARKS = {
    "gate3": (28.5650, 77.2080),
    "metro": (28.5688, 77.2076),
    "trauma": (28.5618, 77.2046),
}


def verification_age(shelter: Shelter, now: datetime) -> int:
    return max(0, int((now - shelter.last_verified).total_seconds() // 60))


def exclusion_reasons(
    shelter: Shelter, request: MatchRequest, now: datetime
) -> list[Reason]:
    reasons: list[Reason] = []
    if shelter.intake != "open":
        reasons.append("intake_paused")
    if verification_age(shelter, now) >= FRESHNESS_MINUTES:
        reasons.append("stale_inventory")
    if shelter.policy != "general" and shelter.policy != request.profile:
        reasons.append("policy_incompatible")
    if not set(request.access).issubset(shelter.accessibility):
        reasons.append("access_unverified")
    if shelter.available < request.size:
        reasons.append("insufficient_capacity")
    return reasons


def distance_metres(shelter: Shelter, request: MatchRequest) -> int:
    lat, lng = LANDMARKS[request.landmark]
    lat1, lat2 = radians(lat), radians(shelter.latitude)
    delta = radians(shelter.longitude - lng)
    arc = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta / 2) ** 2
    return round(12_742_000 * asin(sqrt(min(1.0, arc))))


def rank(shelters: list[Shelter], request: MatchRequest, now: datetime):
    feasible: list[tuple[int, Shelter]] = []
    excluded: list[Excluded] = []
    for shelter in shelters:
        reasons = exclusion_reasons(shelter, request, now)
        if reasons:
            excluded.append(
                Excluded(shelter_id=shelter.id, name=shelter.name, reasons=reasons)
            )
        else:
            feasible.append((distance_metres(shelter, request), shelter))

    if not feasible:
        return [], excluded
    nearest = min(distance for distance, _ in feasible)
    options = []
    for distance, shelter in feasible:
        age = verification_age(shelter, now)
        projected = (
            100 * (shelter.occupied + shelter.held + request.size) // shelter.capacity
        )
        scarce = (
            (bool(shelter.accessibility) and not request.access)
            or (shelter.policy == "family" and request.profile != "family")
            or (
                shelter.available >= 3
                and request.size < 3
                and shelter.available - request.size < 3
            )
        )
        preservation = 250 if scarce else 0
        utilisation = max(0, projected - 80) * 5
        reasons = ["Group can stay together", "Staff verification is current"]
        if request.access:
            reasons.append("Verified access matches")
        if projected > 80:
            reasons.append("Above 80% after placement")
        if preservation:
            reasons.append("Uses scarce capacity")
        score = Score(
            travel=distance,
            capacity_preservation=preservation,
            utilisation=utilisation,
            verification_age=age,
            total=distance + preservation + utilisation + age,
        )
        options.append(
            Option(
                shelter=shelter,
                distance_m=distance,
                verification_age_minutes=age,
                score=score,
                reasons=reasons,
            )
        )
    options.sort(
        key=lambda option: (
            option.distance_m > nearest + EXTRA_JOURNEY_METRES,
            option.score.total,
            option.shelter.id,
        )
    )
    return options[:3], excluded
