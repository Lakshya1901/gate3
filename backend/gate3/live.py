from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, BoundedSemaphore
from time import monotonic, sleep
from uuid import uuid4

from .auth import Actor
from .dynamo import DynamoStorage
from .models import HoldRequest
from .service import Failure, Handoff
from .storage import SQLiteStorage, seed

SLOTS = BoundedSemaphore(1)
RACE_REQUESTS = 20
RACE_PLACES = 3


def scenario_result(service, name, tenant, state):
    request = HoldRequest(rescue_id=uuid4(), shelter_id="peepal", size=1)

    def actor(role="volunteer"):
        return Actor(
            id=uuid4().hex,
            role=role,
            tenant=tenant,
            run_id=state.run_id,
            expires_at=service.clock() + timedelta(minutes=2),
            shelter_id="peepal" if role == "caretaker" else None,
        )

    def hold(volunteer, placement, key):
        try:
            return service.mutate(
                volunteer,
                key,
                "hold",
                placement.model_dump(mode="json"),
                lambda ledger, now, correlation: service.reserve(
                    ledger, now, correlation, volunteer, placement
                ),
            )
        except Failure as exc:
            return {"result": exc.body.code}, False, exc.status

    if name == "race":
        gate = Barrier(RACE_REQUESTS)

        def race(_):
            volunteer = actor()
            placement = request.model_copy(update={"rescue_id": uuid4()})
            gate.wait(timeout=5)
            return hold(volunteer, placement, uuid4().hex)

        with ThreadPoolExecutor(max_workers=RACE_REQUESTS) as pool:
            responses = list(pool.map(race, range(RACE_REQUESTS)))
        holds = sum(status is None for _, _, status in responses)
        conflicts = sum(
            status == 409 and result.get("result") == "placement_unavailable"
            for result, _, status in responses
        )
        if holds != RACE_PLACES or holds + conflicts != RACE_REQUESTS:
            raise RuntimeError(
                "The capacity race did not produce the expected holds and conflicts."
            )
        detail = [
            f"{len(responses)} simultaneous requests for {RACE_PLACES} places.",
            f"{holds} holds · {conflicts} capacity conflicts.",
        ]
    elif name == "retry":
        volunteer, key = actor(), uuid4().hex
        committed, _, status = hold(volunteer, request, key)
        retried, replay, retry_status = hold(volunteer, request, key)
        if status or retry_status or committed != retried or not replay:
            raise RuntimeError("Retry did not recover the original hold.")
        detail = [
            "Discarded the first response after commit.",
            "Repeated the same payload and key. The original result was replayed.",
        ]
    else:
        volunteer, caretaker = actor(), actor("caretaker")
        first, _, status = hold(volunteer, request, uuid4().hex)
        if status:
            raise RuntimeError("The demonstration hold failed.")
        from uuid import UUID

        current_id = UUID(first["reservation"]["id"])
        service.mutate(
            caretaker,
            uuid4().hex,
            "confirmed",
            {"id": str(current_id)},
            lambda ledger, now, correlation: service.decide(
                ledger, now, correlation, caretaker, current_id, "confirmed"
            ),
        )
        deadline = service.run(
            lambda ledger, now: service.current(ledger, now, volunteer, current_id),
            volunteer,
        )
        wait = max(
            0, (deadline.reservation.expires_at - service.clock()).total_seconds()
        )
        sleep(wait)
        current = service.run(
            lambda ledger, now: service.current(ledger, now, volunteer, current_id),
            volunteer,
        )
        if current.reservation.status != "expired":
            raise RuntimeError("The hold remained active after its deadline.")
        detail = [
            f"Server lease was {service.lease.total_seconds():g} seconds.",
            "The first status read after the deadline expired the hold and released its place.",
        ]
    _, finished = service.storage.read()
    shelter = finished.shelters["peepal"]
    return detail, shelter.available, shelter.held


def live_run(original, name):
    if not SLOTS.acquire(blocking=False):
        raise Failure(429, "demo_busy", "A live demonstration is already running.")
    started = monotonic()
    tenant = f"replay-{uuid4().hex}"
    try:
        root = Path(".state")
        root.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=root) as directory:
            store = original.storage
            if isinstance(store, DynamoStorage):
                demo = store.isolated(tenant)
                scope = tenant
            else:
                demo = SQLiteStorage(Path(directory) / "replay.db")
                scope = "local"
            service = Handoff(
                demo, original.clock, original.secret, timedelta(seconds=15)
            )
            state = seed(service.clock())
            if name == "race":
                shelter = state.shelters["peepal"]
                shelter.capacity = shelter.occupied + shelter.held + RACE_PLACES
            demo.put(None, state)
            try:
                detail, available, held = scenario_result(service, name, scope, state)
            finally:
                if isinstance(demo, DynamoStorage):
                    demo.dispose(state.run_id)
        return {
            "scenario": name,
            "dataset": "Simulation",
            "environment": "Local",
            "adapter": demo.label,
            "steps": detail,
            "free": available,
            "held": held,
            "elapsed_ms": round((monotonic() - started) * 1000, 2),
        }
    finally:
        SLOTS.release()
