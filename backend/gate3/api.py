import json
import os
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .auth import Actor, issue, local_secret, read_token
from .models import (
    CheckIn,
    ErrorBody,
    HoldRequest,
    Intake,
    Inventory,
    MatchRequest,
    OperationsState,
    Queue,
    Recommendations,
    Session,
    SessionRequest,
    Shelter,
    ShelterId,
    Transition,
    Verify,
    WalkIn,
)
from .service import Failure, Handoff, authorize

ERRORS = {
    401: "Session required or expired",
    403: "Forbidden",
    404: "Resource not found",
    409: "Conflict",
    410: "Reservation expired",
    422: "Invalid request",
    429: "Too many attempts",
    503: "Storage unavailable or busy",
}
bearer = HTTPBearer(auto_error=False)
Key = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
        pattern=r"^[a-zA-Z0-9._:-]+$",
    ),
]


def utc_now():
    return datetime.now(UTC)


@lru_cache(maxsize=1)
def recorded_replays():
    path = Path(__file__).resolve().parent.parent / "data" / "replay-defaults.json"
    return json.loads(path.read_text())


def create_app(
    get_handoff: Callable[[], Handoff] | None,
    *,
    verify_identity: Callable[[str], Actor | None] | None = None,
    tenant_service: Callable[[str], Handoff] | None = None,
) -> FastAPI:
    def selected(session: Actor) -> Handoff:
        if tenant_service is not None:
            return tenant_service(session.tenant)
        return get_handoff()

    app = FastAPI(
        title="Gate 3 Handoff API",
        version="0.1.0",
        responses={
            code: {"model": ErrorBody, "description": message}
            for code, message in ERRORS.items()
        },
    )

    @app.exception_handler(Failure)
    def handling_failure(_request, exc: Failure):
        return JSONResponse(exc.body.model_dump(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_request, _exc):
        body = ErrorBody(
            code="invalid_request", message="Check the required fields and try again."
        )
        return JSONResponse(body.model_dump(), status_code=422)

    @app.exception_handler(BotoCoreError)
    @app.exception_handler(ClientError)
    @app.exception_handler(sqlite3.Error)
    def storage_unavailable(_request, _exc):
        body = ErrorBody(
            code="storage_unavailable",
            message="Storage is unavailable. Retry the same operation.",
        )
        return JSONResponse(body.model_dump(), status_code=503)

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def actor(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Actor:
        session = None
        if credentials and verify_identity is not None:
            session = verify_identity(credentials.credentials)
        elif credentials and get_handoff is not None:
            service = get_handoff()
            session = read_token(
                service.secret, credentials.credentials, service.clock()
            )
        if not session:
            raise Failure(401, "session_required", "Sign in to continue.")
        return session

    SessionActor = Annotated[Actor, Depends(actor)]

    def mutation(
        response: Response,
        session: Actor,
        key: str,
        operation: str,
        payload: dict,
        apply,
    ):
        result, replay, error_status = selected(session).mutate(
            session, key, operation, payload, apply
        )
        if error_status is not None:
            replay_header = {"X-Idempotent-Replay": "true"} if replay else None
            return JSONResponse(result, status_code=error_status, headers=replay_header)
        if replay:
            response.headers["X-Idempotent-Replay"] = "true"
        return result

    @app.post("/api/demo/session", response_model=Session)
    def demo_session(body: SessionRequest):
        if get_handoff is None:
            raise Failure(
                404,
                "demo_unavailable",
                "Demo sessions are available in the local sandbox.",
            )
        if (body.role == "caretaker") != (body.shelter_id is not None):
            raise Failure(
                422, "invalid_scope", "Choose one shelter for the caretaker session."
            )
        service = get_handoff()
        return service.run(
            lambda state, now: issue(service.secret, body, state.run_id, now)
        )

    @app.get("/api/shelters", response_model=Inventory)
    def inventory(session: SessionActor):
        service = selected(session)
        return service.run(
            lambda state, now: service.inventory(state, now, session), session
        )

    @app.get("/api/operations", response_model=OperationsState)
    def operations(session: SessionActor):
        authorize(session, "dispatcher")
        service = selected(session)
        return service.run(
            lambda state, now: OperationsState(
                inventory=service.inventory(state, now, session),
                reservations=[
                    row.reservation
                    for row in state.reservations.values()
                    if row.reservation.status in {"held", "confirmed", "checked_in"}
                ],
            ),
            session,
        )

    @app.post("/api/recommendations", response_model=Recommendations)
    def recommendations(body: MatchRequest, session: SessionActor):
        authorize(session, "volunteer")
        service = selected(session)
        return service.run(
            lambda state, now: service.recommend(state, now, body), session
        )

    @app.post("/api/holds", response_model=Transition, status_code=201)
    def hold(body: HoldRequest, key: Key, response: Response, session: SessionActor):
        service = selected(session)
        authorize(session, "volunteer")
        return mutation(
            response,
            session,
            key,
            "hold",
            body.model_dump(mode="json"),
            lambda state, now, correlation: service.reserve(
                state, now, correlation, session, body
            ),
        )

    @app.get("/api/reservations/{reservation_id}", response_model=Transition)
    def reservation(reservation_id: UUID, session: SessionActor):
        service = selected(session)
        return service.run(
            lambda state, now: service.current(state, now, session, reservation_id),
            session,
        )

    @app.get("/api/shelters/{shelter_id}/queue", response_model=Queue)
    def queue(shelter_id: ShelterId, session: SessionActor):
        authorize(session, "caretaker", shelter_id)
        service = selected(session)
        return service.run(
            lambda state, now: service.queue(state, now, shelter_id), session
        )

    def decision(target, allowed_role):
        def route(
            reservation_id: UUID, key: Key, response: Response, session: SessionActor
        ):
            authorize(session, allowed_role)
            service = selected(session)
            return mutation(
                response,
                session,
                key,
                target,
                {"reservation_id": str(reservation_id)},
                lambda state, now, correlation: service.decide(
                    state, now, correlation, session, reservation_id, target
                ),
            )

        return route

    for action, target, role in [
        ("confirm", "confirmed", "caretaker"),
        ("reject", "rejected", "caretaker"),
        ("cancel", "cancelled", "volunteer"),
        ("checkout", "checked_out", "caretaker"),
    ]:
        app.add_api_route(
            f"/api/reservations/{{reservation_id}}/{action}",
            decision(target, role),
            methods=["POST"],
            response_model=Transition,
            name=action,
        )

    @app.post("/api/shelters/{shelter_id}/check-in", response_model=Transition)
    def check_in(
        shelter_id: ShelterId,
        body: CheckIn,
        key: Key,
        response: Response,
        session: SessionActor,
    ):
        authorize(session, "caretaker", shelter_id)
        service = selected(session)
        return mutation(
            response,
            session,
            key,
            "check_in",
            {"shelter_id": shelter_id, "code": body.code},
            lambda state, now, correlation: service.check_in(
                state, now, correlation, session, shelter_id, body.code
            ),
        )

    @app.post("/api/shelters/{shelter_id}/verify", response_model=Shelter)
    def verify(
        shelter_id: ShelterId,
        body: Verify,
        key: Key,
        response: Response,
        session: SessionActor,
    ):
        authorize(session, "caretaker", shelter_id)
        service = selected(session)
        return mutation(
            response,
            session,
            key,
            "verify",
            {"shelter_id": shelter_id, **body.model_dump()},
            lambda state, now, correlation: service.verify(
                state, now, correlation, session, shelter_id, body
            ),
        )

    @app.post("/api/shelters/{shelter_id}/walk-ins", response_model=Shelter)
    def walk_in(
        shelter_id: ShelterId,
        body: WalkIn,
        key: Key,
        response: Response,
        session: SessionActor,
    ):
        authorize(session, "caretaker", shelter_id)
        service = selected(session)
        return mutation(
            response,
            session,
            key,
            "walk_in",
            {"shelter_id": shelter_id, **body.model_dump()},
            lambda state, now, correlation: service.walk_in(
                state, now, correlation, session, shelter_id, body.size
            ),
        )

    @app.post("/api/shelters/{shelter_id}/intake", response_model=Shelter)
    def intake(
        shelter_id: ShelterId,
        body: Intake,
        key: Key,
        response: Response,
        session: SessionActor,
    ):
        authorize(session, "caretaker", shelter_id)
        service = selected(session)
        return mutation(
            response,
            session,
            key,
            "intake",
            {"shelter_id": shelter_id, **body.model_dump()},
            lambda state, now, correlation: service.set_intake(
                state, now, correlation, session, shelter_id, body.paused
            ),
        )

    @app.get("/api/replay/{scenario}")
    def replay_scenario(
        scenario: Literal["family", "surge", "closure", "access"],
        seed: Annotated[int, Query(ge=0, le=2147483647)] = 3,
    ):
        from .replay import replay
        from .scenarios import SCENARIOS

        if seed == 3:
            return recorded_replays()[scenario]
        policies = (
            ("nearest", "batch")
            if scenario == "family"
            else ("nearest-online", "online")
        )
        return {
            "scenario": scenario,
            "seed": seed,
            "description": SCENARIOS[scenario][1],
            "policies": policies,
            "traces": replay(seed, scenario, policies),
            "dataset": "Simulation",
            "trace_environment": "AWS" if verify_identity is not None else "Local",
        }

    @app.post("/api/replay-live/{scenario}")
    def replay_live(scenario: Literal["race", "retry", "expiry"]):
        from .live import live_run

        if get_handoff is None:
            raise Failure(
                404,
                "demo_unavailable",
                "Live scenarios run only on disposable local state.",
            )
        return live_run(get_handoff(), scenario)

    return app


def runtime():
    from .storage import build_storage

    lease = int(os.getenv("GATE3_LEASE_SECONDS", "1200"))
    if not 1 <= lease <= 1200:
        raise ValueError("GATE3_LEASE_SECONDS must be between 1 and 1200")
    return Handoff(build_storage(), utc_now, local_secret(), timedelta(seconds=lease))
