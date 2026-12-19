import hashlib
import hmac
import json
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta
from time import sleep
from typing import TypeVar
from uuid import UUID, uuid4

from .auth import Actor
from .models import (
    AuditEvent,
    ErrorBody,
    HoldRequest,
    Inventory,
    MatchRequest,
    Queue,
    Reason,
    Recommendations,
    Reservation,
    Shelter,
    ShelterId,
    Status,
    Transition,
    Verify,
)
from .solver import exclusion_reasons, rank
from .storage import IdempotentResult, Ledger, Storage, StoredReservation, seed

T = TypeVar("T")
LEASED = {"held", "confirmed"}
ACTIVE = LEASED | {"checked_in"}
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class Failure(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        reasons: list[Reason] | None = None,
        *,
        changed: bool = False,
    ):
        super().__init__(message)
        self.status = status
        self.changed = changed
        self.body = ErrorBody(code=code, message=message, reasons=reasons or [])


def authorize(actor: Actor, role: str, shelter_id: ShelterId | None = None):
    if actor.role != role or (
        shelter_id is not None and actor.shelter_id != shelter_id
    ):
        raise Failure(403, "forbidden", "This session cannot perform that action.")


def get_shelter(state: Ledger, shelter_id: ShelterId) -> Shelter:
    shelter = state.shelters.get(shelter_id)
    if shelter is None:
        raise Failure(
            404, "shelter_not_found", "This shelter is unavailable in your tenant."
        )
    return shelter


def update_shelter(state: Ledger, shelter_id: ShelterId, **changes) -> Shelter:
    current = state.shelters[shelter_id]
    updated = Shelter.model_validate(
        {
            **current.model_dump(exclude_computed_fields=True),
            **changes,
            "version": current.version + 1,
        }
    )
    state.shelters[shelter_id] = updated
    return updated


def audit(
    state: Ledger,
    now: datetime,
    actor: str,
    action: str,
    shelter_id: ShelterId,
    correlation: str,
    reservation_id: UUID | None = None,
    before: Status | None = None,
    after: Status | None = None,
):
    state.audit.append(
        AuditEvent(
            id=uuid4(),
            actor=actor,
            action=action,
            at=now,
            correlation_id=correlation,
            shelter_id=shelter_id,
            reservation_id=reservation_id,
            before=before,
            after=after,
        )
    )


def change_status(
    state: Ledger,
    stored: StoredReservation,
    target: Status,
    now: datetime,
    actor: str,
    correlation: str,
) -> Reservation:
    current = stored.reservation
    shelter = state.shelters[current.shelter_id]
    size = current.requirements.size
    if target in {"expired", "rejected", "cancelled", "checked_in"}:
        update_shelter(
            state,
            shelter.id,
            held=shelter.held - size,
            occupied=shelter.occupied + (size if target == "checked_in" else 0),
        )
    elif target == "checked_out":
        update_shelter(state, shelter.id, occupied=shelter.occupied - size)
    stored.reservation = current.model_copy(
        update={"status": target, "updated_at": now}
    )
    audit(
        state,
        now,
        actor,
        target,
        shelter.id,
        correlation,
        current.id,
        current.status,
        target,
    )
    return stored.reservation


class Handoff:
    def __init__(
        self,
        storage: Storage,
        clock: Callable[[], datetime],
        secret: bytes,
        lease: timedelta,
        *,
        initialize: bool = True,
    ):
        self.storage = storage
        self.clock = clock
        self.secret = secret
        self.lease = lease
        self.initialize = initialize

    def run(
        self, operation: Callable[[Ledger, datetime], T], actor: Actor | None = None
    ) -> T:
        for attempt in range(4):
            snapshot = self.storage.read()
            now = self.clock()
            if snapshot is None:
                if not self.initialize:
                    raise Failure(
                        404,
                        "tenant_unavailable",
                        "This tenant has no configured inventory.",
                    )
                self.storage.put(None, seed(now))
                continue
            revision, state = snapshot
            if actor is not None and (
                (actor.run_id is not None and actor.run_id != state.run_id)
                or actor.tenant != getattr(self.storage, "tenant", "local")
                or now >= actor.expires_at
            ):
                raise Failure(401, "session_expired", "Start a fresh demo session.")
            original = state.model_copy(deep=True)
            due = [
                row
                for row in state.reservations.values()
                if row.reservation.status in LEASED
                and now >= row.reservation.expires_at
            ]
            for stored in due[:12]:
                change_status(state, stored, "expired", now, "system", uuid4().hex)
            if len(due) > 12:
                self.storage.put(revision, state, original)
                continue
            error = None
            try:
                result = operation(state, now)
            except Failure as exc:
                error = exc
            if original == state or self.storage.put(revision, state, original):
                if error:
                    raise error
                return result
            sleep((2**attempt + secrets.randbelow(4)) / 1000)
        raise Failure(
            503, "ledger_busy", "Inventory is busy. Retry the same operation."
        )

    def reset(self):
        for _ in range(4):
            snapshot = self.storage.read()
            revision, previous = snapshot if snapshot else (None, None)
            if self.storage.put(revision, seed(self.clock()), previous):
                return
        raise RuntimeError("Demo ledger is busy")

    def mutate(self, actor: Actor, key: str, operation: str, payload: dict, apply):
        scoped_key = f"{actor.id}:{operation}:{key}"
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        request_hash = hmac.new(
            self.secret, canonical.encode(), hashlib.sha256
        ).hexdigest()
        correlation = uuid4().hex

        def update(state: Ledger, now: datetime):
            previous = state.idempotency.get(scoped_key)
            if previous:
                if previous.request_hash != request_hash:
                    raise Failure(
                        409,
                        "idempotency_conflict",
                        "This retry key was used with a different payload.",
                    )
                return previous.result, True, previous.error_status
            try:
                result = apply(state, now, correlation).model_dump(mode="json")
                status = None
            except Failure as exc:
                if not exc.changed:
                    raise
                result = exc.body.model_dump(mode="json")
                status = exc.status
            state.idempotency[scoped_key] = IdempotentResult(
                request_hash=request_hash,
                result=result,
                error_status=status,
            )
            return result, False, status

        return self.run(update, actor)

    def inventory(self, state: Ledger, now: datetime, actor: Actor):
        shelters = (
            list(state.shelters.values())
            if actor.shelter_id is None
            else [get_shelter(state, actor.shelter_id)]
        )
        return Inventory(
            shelters=shelters,
            server_time=now,
            adapter=self.storage.label,
            dataset=state.dataset,
            environment="AWS" if self.storage.label == "DynamoDB" else "Local",
        )

    def recommend(self, state: Ledger, now: datetime, request: MatchRequest):
        options, excluded = rank(list(state.shelters.values()), request, now)
        return Recommendations(
            rescue_id=uuid4(), options=options, excluded=excluded, server_time=now
        )

    def reserve(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        request: HoldRequest,
    ):
        if any(
            row.reservation.rescue_id == request.rescue_id
            and row.reservation.status in ACTIVE
            for row in state.reservations.values()
        ):
            raise Failure(
                409, "active_placement", "This group already has an active placement."
            )
        shelter = get_shelter(state, request.shelter_id)
        reasons = exclusion_reasons(shelter, request, now)
        if reasons:
            raise Failure(
                409,
                "placement_unavailable",
                "Inventory changed. Choose another shelter.",
                reasons,
            )
        requirements = MatchRequest.model_validate(
            request.model_dump(exclude={"rescue_id", "shelter_id"})
        )
        reservation = Reservation(
            id=uuid4(),
            rescue_id=request.rescue_id,
            alias=f"G3-{request.rescue_id.hex[-6:].upper()}",
            shelter_id=shelter.id,
            shelter_name=shelter.name,
            requirements=requirements,
            status="held",
            created_at=now,
            expires_at=now + self.lease,
            updated_at=now,
        )
        state.reservations[str(reservation.id)] = StoredReservation(
            reservation=reservation, owner=actor.id
        )
        update_shelter(state, shelter.id, held=shelter.held + requirements.size)
        audit(
            state,
            now,
            actor.id,
            "held",
            shelter.id,
            correlation,
            reservation.id,
            after="held",
        )
        return Transition(reservation=reservation, server_time=now)

    def find(
        self, state: Ledger, actor: Actor, reservation_id: UUID
    ) -> StoredReservation:
        stored = state.reservations.get(str(reservation_id))
        if stored is None or (actor.role == "volunteer" and stored.owner != actor.id):
            raise Failure(
                404, "reservation_not_found", "Reservation not found in this session."
            )
        if actor.role == "caretaker":
            authorize(actor, "caretaker", stored.reservation.shelter_id)
        return stored

    def code(self, stored: StoredReservation) -> str:
        message = f"check-in:{stored.reservation.shelter_id}:{stored.reservation.id}:{stored.code_nonce}".encode()
        digest = hmac.digest(self.secret, message, "sha256")
        return "".join(CODE_ALPHABET[byte % len(CODE_ALPHABET)] for byte in digest[:6])

    def lookup_key(self, state: Ledger, shelter_id: ShelterId, code: str) -> str:
        domain = f"lookup:{state.run_id}:{shelter_id}:{code}".encode()
        return hmac.digest(self.secret, domain, "sha256").hex()

    def current(self, state: Ledger, now: datetime, actor: Actor, reservation_id: UUID):
        stored = self.find(state, actor, reservation_id)
        code = (
            self.code(stored)
            if actor.role == "volunteer" and stored.reservation.status == "confirmed"
            else None
        )
        return Transition(reservation=stored.reservation, server_time=now, code=code)

    def queue(self, state: Ledger, now: datetime, shelter_id: ShelterId):
        reservations = [
            row.reservation
            for row in state.reservations.values()
            if row.reservation.shelter_id == shelter_id
            and row.reservation.status in ACTIVE
        ]
        return Queue(
            reservations=sorted(reservations, key=lambda row: (row.created_at, row.id)),
            server_time=now,
        )

    def decide(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        id: UUID,
        target: Status,
    ):
        stored = self.find(state, actor, id)
        status = stored.reservation.status
        if status == "expired":
            raise Failure(410, "expired", "The hold has expired.")
        allowed = {
            "confirmed": {"held"},
            "rejected": {"held"},
            "cancelled": LEASED,
            "checked_out": {"checked_in"},
        }
        if status not in allowed[target]:
            raise Failure(
                409,
                "invalid_transition",
                "This reservation is already in a different state.",
            )
        if target == "confirmed":
            for _ in range(8):
                stored.code_nonce = secrets.token_hex(16)
                digest = self.lookup_key(
                    state, stored.reservation.shelter_id, self.code(stored)
                )
                if digest not in state.codes:
                    state.codes[digest] = str(stored.reservation.id)
                    break
            else:
                stored.code_nonce = None
                raise Failure(
                    503, "code_unavailable", "Retry confirmation to generate a code."
                )
        result = change_status(state, stored, target, now, actor.id, correlation)
        return Transition(reservation=result, server_time=now)

    def check_in(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        shelter_id: ShelterId,
        code: str,
    ):
        failures = state.failed_code_attempts.get(shelter_id, [])
        recent = [at for at in failures if at > now - timedelta(minutes=1)]
        if len(recent) >= 8:
            raise Failure(
                429, "too_many_attempts", "Wait a minute before checking another code."
            )
        digest = self.lookup_key(state, shelter_id, code)
        stored = state.reservations.get(state.codes.get(digest, ""))
        if stored:
            current = stored.reservation
            if current.status == "confirmed":
                result = change_status(
                    state, stored, "checked_in", now, actor.id, correlation
                )
                return Transition(reservation=result, server_time=now)
            if current.status == "expired":
                raise Failure(410, "expired", "That check-in code has expired.")
            raise Failure(
                409, "code_inactive", "That check-in code is no longer active."
            )
        state.failed_code_attempts[shelter_id] = [*recent, now]
        raise Failure(
            404,
            "code_not_found",
            "That code does not match a confirmed group at this shelter.",
            changed=True,
        )

    def verify(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        shelter_id: ShelterId,
        body: Verify,
    ):
        shelter = get_shelter(state, shelter_id)
        checked_in = sum(
            row.reservation.requirements.size
            for row in state.reservations.values()
            if row.reservation.shelter_id == shelter_id
            and row.reservation.status == "checked_in"
        )
        if body.occupied + shelter.held > body.capacity or body.occupied < checked_in:
            state.discrepancies.add(shelter_id)
            update_shelter(state, shelter_id, intake="paused")
            audit(state, now, actor.id, "capacity_discrepancy", shelter_id, correlation)
            raise Failure(
                409,
                "capacity_discrepancy",
                "Intake paused. The counts conflict with existing commitments.",
                changed=True,
            )
        result = update_shelter(
            state,
            shelter_id,
            capacity=body.capacity,
            occupied=body.occupied,
            last_verified=now,
        )
        state.discrepancies.discard(shelter_id)
        audit(state, now, actor.id, "verified", shelter_id, correlation)
        return result

    def walk_in(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        shelter_id: ShelterId,
        size: int,
    ):
        shelter = get_shelter(state, shelter_id)
        request = MatchRequest(size=size, profile=shelter.policy)
        reasons = exclusion_reasons(shelter, request, now)
        if reasons:
            raise Failure(
                409, "placement_unavailable", "Walk-in could not be recorded.", reasons
            )
        result = update_shelter(state, shelter_id, occupied=shelter.occupied + size)
        audit(state, now, actor.id, "walk_in", shelter_id, correlation)
        return result

    def set_intake(
        self,
        state: Ledger,
        now: datetime,
        correlation: str,
        actor: Actor,
        shelter_id: ShelterId,
        paused: bool,
    ):
        if not paused and shelter_id in state.discrepancies:
            raise Failure(
                409,
                "capacity_discrepancy",
                "Verify the capacity before resuming intake.",
            )
        result = update_shelter(
            state, shelter_id, intake="paused" if paused else "open"
        )
        audit(
            state,
            now,
            actor.id,
            "intake_paused" if paused else "intake_opened",
            shelter_id,
            correlation,
        )
        return result
