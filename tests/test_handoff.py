import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from gate3.api import create_app
from gate3.dynamo import DynamoStorage, head_key, value
from gate3.service import Handoff, update_shelter
from gate3.storage import SQLiteStorage

REQUEST = {
    "landmark": "gate3",
    "size": 3,
    "stay_together": True,
    "profile": "family",
    "access": ["wheelchair"],
}


class Clock:
    now = datetime(2026, 12, 17, 5, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, *, seconds=0, minutes=0):
        self.now += timedelta(seconds=seconds, minutes=minutes)


@pytest.fixture(params=["sqlite", pytest.param("dynamo", marks=pytest.mark.dynamo)])
def demo(request, tmp_path):
    clock = Clock()
    if request.param == "dynamo":
        endpoint = os.getenv("GATE3_TEST_DYNAMO_URL")
        if not endpoint:
            pytest.skip("Set GATE3_TEST_DYNAMO_URL to run against DynamoDB Local")
        storage = DynamoStorage(
            endpoint, "gate3-tests", tenant="local", include_audit=True
        )
    else:
        storage = SQLiteStorage(tmp_path / "test.sqlite")
    service = Handoff(storage, clock, b"phase-one-test-secret", timedelta(seconds=15))
    service.reset()
    with TestClient(create_app(lambda: service)) as client:
        yield client, clock, service


def session(client, role="volunteer", shelter_id=None):
    response = client.post(
        "/api/demo/session", json={"role": role, "shelter_id": shelter_id}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def command(client, path, auth, body=None, key=None):
    return client.post(
        f"/api/{path}",
        headers={**auth, "Idempotency-Key": key or uuid4().hex},
        json=body,
    )


def recommend(client, auth, **criteria):
    response = client.post(
        "/api/recommendations", headers=auth, json={**REQUEST, **criteria}
    )
    assert response.status_code == 200, response.text
    return response.json()


def hold_body(client, auth, shelter_id="lotus", **criteria):
    return {
        **REQUEST,
        **criteria,
        "shelter_id": shelter_id,
        "rescue_id": recommend(client, auth, **criteria)["rescue_id"],
    }


def get(client, path, auth):
    response = client.get(f"/api/{path}", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def shelter_state(client, auth, shelter_id="lotus"):
    inventory = get(client, "shelters", auth)
    assert inventory["dataset"] == "Simulation"
    assert inventory["environment"] == "Local"
    shelter = next(row for row in inventory["shelters"] if row["id"] == shelter_id)
    assert (
        shelter["capacity"]
        == shelter["available"] + shelter["held"] + shelter["occupied"]
    )
    return shelter


def placed(client, volunteer, shelter_id="lotus"):
    response = command(
        client, "holds", volunteer, hold_body(client, volunteer, shelter_id)
    )
    assert response.status_code == 201, response.text
    return response.json()["reservation"]["id"]


@pytest.mark.dynamo
def test_dynamo_shelter_revisions_and_reset():
    endpoint = os.getenv("GATE3_TEST_DYNAMO_URL")
    if not endpoint:
        pytest.skip("Set GATE3_TEST_DYNAMO_URL to run against DynamoDB Local")
    storage = DynamoStorage(endpoint, "gate3-tests", tenant=f"revisions-{uuid4().hex}")
    service = Handoff(storage, Clock(), b"test-secret", timedelta(seconds=15))
    service.reset()
    revision, original = storage.read()
    lotus = original.model_copy(deep=True)
    cedar = original.model_copy(deep=True)
    update_shelter(lotus, "lotus", occupied=7)
    cedar.failed_code_attempts["cedar"] = [Clock.now]
    assert storage.put(revision, lotus, original)
    assert storage.put(revision, cedar, original)
    assert not storage.put(revision, lotus, original)
    assert not storage.put(revision, cedar, original)
    revision, updated = storage.read()
    assert updated.shelters["lotus"].occupied == 7
    assert updated.shelters["cedar"].version == original.shelters["cedar"].version
    assert updated.failed_code_attempts == {"cedar": [Clock.now]}

    service.reset()
    stale = updated.model_copy(deep=True)
    update_shelter(stale, "peepal", occupied=8)
    assert not storage.put(revision, stale, updated)
    assert storage.read()[1].run_id != original.run_id


@pytest.mark.dynamo
def test_dynamo_reads_legacy_metadata_until_shelter_is_updated():
    endpoint = os.getenv("GATE3_TEST_DYNAMO_URL")
    if not endpoint:
        pytest.skip("Set GATE3_TEST_DYNAMO_URL to run against DynamoDB Local")
    tenant = f"legacy-{uuid4().hex}"
    storage = DynamoStorage(endpoint, "gate3-tests", tenant=tenant)
    Handoff(storage, Clock(), b"test-secret", timedelta(seconds=15)).reset()
    _, state = storage.read()
    state.discrepancies.add("lotus")
    state.failed_code_attempts["lotus"] = [Clock.now]
    table = storage.tables["Shelters"]
    storage.client.update_item(
        TableName=table,
        Key=head_key(tenant),
        UpdateExpression="SET #data = :data",
        ExpressionAttributeNames={"#data": "data"},
        ExpressionAttributeValues={
            ":data": value(
                state.model_dump_json(
                    include={
                        "run_id",
                        "dataset",
                        "discrepancies",
                        "failed_code_attempts",
                    }
                )
            )
        },
    )
    storage.client.update_item(
        TableName=table,
        Key={"pk": value(f"{tenant}#{state.run_id}"), "sk": value("lotus")},
        UpdateExpression="REMOVE revision, discrepancy, failed_attempts",
    )
    revision, legacy = storage.read()
    assert legacy.discrepancies == {"lotus"}
    assert legacy.failed_code_attempts == {"lotus": [Clock.now]}
    migrated = legacy.model_copy(deep=True)
    migrated.discrepancies.clear()
    migrated.failed_code_attempts.clear()
    assert storage.put(revision, migrated, legacy)
    assert not storage.put(revision, migrated, legacy)
    _, persisted = storage.read()
    assert not persisted.discrepancies
    assert not persisted.failed_code_attempts


def test_handoff_scopes_balance_and_checkout(demo):
    client, _, service = demo
    volunteer, caretaker = session(client), session(client, "caretaker", "lotus")
    other = session(client, "caretaker", "cedar")
    row = placed(client, volunteer)
    assert shelter_state(client, volunteer)["held"] == 3
    assert (
        get(client, "shelters/lotus/queue", caretaker)["reservations"][0]["id"] == row
    )
    assert get(client, f"reservations/{row}", volunteer)["code"] is None
    assert command(client, f"reservations/{row}/confirm", volunteer).status_code == 403
    assert command(client, f"reservations/{row}/confirm", other).status_code == 403
    assert (
        client.get(f"/api/reservations/{row}", headers=session(client)).status_code
        == 404
    )
    assert command(client, f"reservations/{row}/confirm", caretaker).status_code == 200
    assert get(client, f"reservations/{row}", caretaker)["code"] is None
    code = get(client, f"reservations/{row}", volunteer)["code"]
    assert len(code) == 6
    assert (
        command(client, "shelters/lotus/check-in", other, {"code": code}).status_code
        == 403
    )
    checked_in = command(client, "shelters/lotus/check-in", caretaker, {"code": code})
    assert checked_in.status_code == 200
    assert checked_in.json()["reservation"]["status"] == "checked_in"
    assert (
        command(
            client, "shelters/lotus/check-in", caretaker, {"code": code}
        ).status_code
        == 409
    )
    assert get(client, f"reservations/{row}", volunteer)["code"] is None
    assert shelter_state(client, volunteer)["occupied"] == 9
    assert command(client, f"reservations/{row}/checkout", caretaker).status_code == 200
    assert command(client, f"reservations/{row}/checkout", caretaker).status_code == 409
    assert shelter_state(client, volunteer)["occupied"] == 6
    _, ledger = service.storage.read()
    assert [item.action for item in ledger.audit] == [
        "held",
        "confirmed",
        "checked_in",
        "checked_out",
    ]
    assert f'"{code}"' not in ledger.model_dump_json()


def test_stale_inventory_and_incompatible_group(demo):
    client, clock, _ = demo
    volunteer = session(client)
    body = hold_body(client, volunteer)
    excluded = recommend(client, volunteer, profile="men")["excluded"]
    assert "policy_incompatible" in next(
        item["reasons"] for item in excluded if item["shelter_id"] == "cedar"
    )
    assert "stale_inventory" in next(
        item["reasons"] for item in excluded if item["shelter_id"] == "birch"
    )
    wrong_policy = command(
        client, "holds", volunteer, hold_body(client, volunteer, "cedar", profile="men")
    )
    assert (wrong_policy.status_code, wrong_policy.json()["reasons"]) == (
        409,
        ["policy_incompatible"],
    )
    clock.advance(minutes=86)
    stale = command(client, "holds", volunteer, body)
    assert stale.status_code == 409
    assert stale.json()["reasons"] == ["stale_inventory"]
    assert shelter_state(client, volunteer)["held"] == 0


def test_repeat_and_different_key_for_same_rescue(demo):
    client, _, _ = demo
    volunteer = session(client)
    body = hold_body(client, volunteer)
    key = uuid4().hex
    first = command(client, "holds", volunteer, body, key)
    retry = command(client, "holds", volunteer, body, key)
    assert first.status_code == retry.status_code == 201
    assert retry.headers["X-Idempotent-Replay"] == "true"
    assert retry.json() == first.json()
    assert (
        command(
            client, "holds", volunteer, {**body, "shelter_id": "cedar"}, key
        ).json()["code"]
        == "idempotency_conflict"
    )
    assert (
        command(client, "holds", volunteer, {**body, "shelter_id": "cedar"}).json()[
            "code"
        ]
        == "active_placement"
    )
    assert shelter_state(client, volunteer)["held"] == 3


def test_last_place_race(demo):
    client, _, _ = demo
    volunteers = [session(client), session(client)]
    bodies = [
        hold_body(client, auth, "peepal", size=1, access=[]) for auth in volunteers
    ]
    ready = Barrier(2)

    def claim(index):
        ready.wait(timeout=5)
        return command(client, "holds", volunteers[index], bodies[index])

    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(claim, range(2)))
    assert sorted(response.status_code for response in responses) == [201, 409]
    losing = next(response for response in responses if response.status_code == 409)
    assert losing.json()["reasons"] == ["insufficient_capacity"]
    assert shelter_state(client, volunteers[0], "peepal")["available"] == 0
    assert shelter_state(client, volunteers[0], "peepal")["held"] == 1


def test_expiry_releases_once_and_rejects_code_at_deadline(demo):
    client, clock, _ = demo
    volunteer, caretaker = session(client), session(client, "caretaker", "lotus")
    body = hold_body(client, volunteer)
    key = uuid4().hex
    row = command(client, "holds", volunteer, body, key).json()["reservation"]["id"]
    assert command(client, f"reservations/{row}/confirm", caretaker).status_code == 200
    code = get(client, f"reservations/{row}", volunteer)["code"]
    clock.advance(seconds=15)
    assert (
        command(
            client, "shelters/lotus/check-in", caretaker, {"code": code}
        ).status_code
        == 410
    )
    assert command(client, f"reservations/{row}/confirm", caretaker).status_code == 410
    replay = command(client, "holds", volunteer, body, key)
    assert replay.headers["X-Idempotent-Replay"] == "true"
    assert replay.json()["reservation"]["status"] == "held"
    assert (
        get(client, f"reservations/{row}", volunteer)["reservation"]["status"]
        == "expired"
    )
    assert shelter_state(client, volunteer)["held"] == 0
    assert shelter_state(client, volunteer)["available"] == 6


def test_decline_then_choose_alternative(demo):
    client, _, _ = demo
    volunteer, caretaker = session(client), session(client, "caretaker", "lotus")
    body = hold_body(client, volunteer)
    row = command(client, "holds", volunteer, body).json()["reservation"]["id"]
    assert command(client, f"reservations/{row}/reject", caretaker).status_code == 200
    assert (
        get(client, f"reservations/{row}", volunteer)["reservation"]["status"]
        == "rejected"
    )
    assert shelter_state(client, volunteer)["held"] == 0
    options = recommend(client, volunteer)["options"]
    assert "cedar" in [option["shelter"]["id"] for option in options]
    alternate = command(client, "holds", volunteer, {**body, "shelter_id": "cedar"})
    assert alternate.status_code == 201
    assert alternate.json()["reservation"]["shelter_id"] == "cedar"


def test_discrepancy_pauses_and_walk_in_does_not_refresh_verification(demo):
    client, clock, service = demo
    volunteer, caretaker = session(client), session(client, "caretaker", "lotus")
    placed(client, volunteer)
    verified = shelter_state(client, volunteer)["last_verified"]
    clock.advance(seconds=1)
    assert (
        command(client, "shelters/lotus/walk-ins", caretaker, {"size": 1}).status_code
        == 200
    )
    assert shelter_state(client, volunteer)["last_verified"] == verified
    key = uuid4().hex
    impossible = {"capacity": 8, "occupied": 7}
    discrepancy = command(client, "shelters/lotus/verify", caretaker, impossible, key)
    assert discrepancy.json()["code"] == "capacity_discrepancy"
    retry = command(client, "shelters/lotus/verify", caretaker, impossible, key)
    assert retry.status_code == discrepancy.status_code == 409
    assert retry.headers["X-Idempotent-Replay"] == "true"
    assert retry.json() == discrepancy.json()
    _, ledger = service.storage.read()
    assert sum(event.action == "capacity_discrepancy" for event in ledger.audit) == 1
    paused = shelter_state(client, volunteer)
    assert (paused["intake"], paused["held"], paused["capacity"]) == ("paused", 3, 12)
    assert (
        command(
            client, "shelters/lotus/intake", caretaker, {"paused": False}
        ).status_code
        == 409
    )
    assert (
        command(
            client, "shelters/lotus/verify", caretaker, {"capacity": 12, "occupied": 7}
        ).status_code
        == 200
    )
    assert (
        command(
            client, "shelters/lotus/intake", caretaker, {"paused": False}
        ).status_code
        == 200
    )
    assert shelter_state(client, volunteer)["last_verified"] != verified


def parallel_commands(calls):
    from statistics import median
    from time import perf_counter

    barrier = Barrier(len(calls))

    def measure(call):
        barrier.wait(timeout=10)
        start = perf_counter()
        response = call()
        return response, (perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=len(calls)) as workers:
        responses, durations = zip(*workers.map(measure, calls), strict=True)
    ordered = sorted(durations)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    return responses, (round(median(durations), 2), round(p95, 2))


def test_twenty_clients_three_places_and_ten_identical_retries(demo):
    client, _, service = demo
    caretaker = session(client, "caretaker", "peepal")
    assert (
        command(
            client, "shelters/peepal/verify", caretaker, {"capacity": 10, "occupied": 7}
        ).status_code
        == 200
    )
    volunteers = [session(client) for _ in range(20)]
    bodies = [
        hold_body(client, auth, "peepal", size=1, access=[]) for auth in volunteers
    ]
    calls = [
        lambda auth=auth, body=body: command(client, "holds", auth, body)
        for auth, body in zip(volunteers, bodies, strict=True)
    ]
    responses, stats = parallel_commands(calls)
    assert (
        sorted(response.status_code for response in responses) == [201] * 3 + [409] * 17
    )
    assert shelter_state(client, volunteers[0], "peepal")["available"] == 0
    assert shelter_state(client, volunteers[0], "peepal")["held"] == 3
    print(
        f"{service.storage.label} race: n=20 p50={stats[0]}ms p95={stats[1]}ms 3 holds 17 capacity conflicts"
    )

    volunteer = session(client)
    body = hold_body(client, volunteer, "lotus", size=1, access=[])
    key = uuid4().hex
    results, stats = parallel_commands(
        [lambda: command(client, "holds", volunteer, body, key)] * 10
    )
    assert all(result.status_code == 201 for result in results)
    assert (
        sum(result.headers.get("X-Idempotent-Replay") == "true" for result in results)
        == 9
    )
    assert len({result.json()["reservation"]["id"] for result in results}) == 1
    print(
        f"{service.storage.label} replay: n=10 p50={stats[0]}ms p95={stats[1]}ms 1 hold 9 safe replays"
    )


def test_expiry_sweep_races_redemption_and_redelivery(demo):
    client, clock, service = demo
    volunteer = session(client)
    caretaker = session(client, "caretaker", "lotus")
    row = placed(client, volunteer)
    assert command(client, f"reservations/{row}/confirm", caretaker).status_code == 200
    code = get(client, f"reservations/{row}", volunteer)["code"]
    clock.advance(seconds=15)
    results, _ = parallel_commands(
        [
            lambda: command(
                client, "shelters/lotus/check-in", caretaker, {"code": code}
            ),
            lambda: service.run(lambda state, now: None),
        ]
    )
    assert results[0].status_code == 410
    service.run(lambda state, now: None)
    _, ledger = service.storage.read()
    assert ledger.shelters["lotus"].available == 6
    assert sum(event.action == "expired" for event in ledger.audit) == 1
    assert ledger.reservations[row].reservation.status == "expired"
