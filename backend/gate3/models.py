from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

Landmark = Literal["gate3", "metro", "trauma"]
Access = Literal["step_free", "wheelchair"]
Profile = Literal["general", "family", "women", "men"]
Role = Literal["volunteer", "caretaker", "dispatcher"]
Status = Literal[
    "held", "confirmed", "checked_in", "checked_out", "rejected", "cancelled", "expired"
]
Reason = Literal[
    "intake_paused",
    "stale_inventory",
    "policy_incompatible",
    "access_unverified",
    "insufficient_capacity",
]
ShelterId = Literal["lotus", "cedar", "peepal", "birch"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MatchRequest(Input):
    landmark: Landmark = "gate3"
    size: int = Field(ge=1, le=25, strict=True)
    stay_together: bool = True
    profile: Profile = "general"
    access: list[Access] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def distinct_access(self):
        if len(self.access) != len(set(self.access)):
            raise ValueError("Access requirements must be distinct")
        self.access.sort()
        return self


class Shelter(BaseModel):
    id: ShelterId
    name: str
    capacity: int = Field(ge=0)
    occupied: int = Field(ge=0)
    held: int = Field(ge=0)
    intake: Literal["open", "paused"]
    last_verified: datetime
    policy: Profile
    accessibility: list[Access]
    version: int = Field(ge=0)
    latitude: float
    longitude: float

    @computed_field
    @property
    def available(self) -> int:
        return self.capacity - self.held - self.occupied

    @model_validator(mode="after")
    def capacity_balance(self):
        if self.available < 0:
            raise ValueError("Occupied and held places exceed capacity")
        return self


class Score(BaseModel):
    travel: int
    capacity_preservation: int
    utilisation: int
    verification_age: int
    total: int


class Option(BaseModel):
    shelter: Shelter
    distance_m: int
    verification_age_minutes: int
    score: Score
    reasons: list[str]


class Excluded(BaseModel):
    shelter_id: ShelterId
    name: str
    reasons: list[Reason]


class Recommendations(BaseModel):
    rescue_id: UUID
    options: list[Option]
    excluded: list[Excluded]
    distance_source: Literal["straight_line"] = "straight_line"
    server_time: datetime


class HoldRequest(MatchRequest):
    rescue_id: UUID
    shelter_id: ShelterId


class Reservation(BaseModel):
    id: UUID
    rescue_id: UUID
    alias: str
    shelter_id: ShelterId
    shelter_name: str
    requirements: MatchRequest
    status: Status
    created_at: datetime
    expires_at: datetime
    updated_at: datetime


class Transition(BaseModel):
    reservation: Reservation
    server_time: datetime
    code: str | None = None


class CheckIn(Input):
    code: str = Field(pattern=r"^[A-HJ-NP-Z2-9]{6}$")


class Verify(Input):
    capacity: int = Field(ge=0, le=1000, strict=True)
    occupied: int = Field(ge=0, le=1000, strict=True)


class WalkIn(Input):
    size: int = Field(ge=1, le=25, strict=True)


class Intake(Input):
    paused: bool


class SessionRequest(Input):
    role: Role
    shelter_id: ShelterId | None = None


class Session(BaseModel):
    token: str
    role: Role
    shelter_id: ShelterId | None = None
    expires_at: datetime


class Inventory(BaseModel):
    shelters: list[Shelter]
    server_time: datetime
    dataset: Literal["Simulation", "Operator-verified"] = "Simulation"
    environment: Literal["Local", "AWS"] = "Local"
    adapter: Literal["DynamoDB Local", "SQLite", "DynamoDB"]


class Queue(BaseModel):
    reservations: list[Reservation]
    server_time: datetime


class OperationsState(BaseModel):
    inventory: Inventory
    reservations: list[Reservation]


class ErrorBody(BaseModel):
    code: str
    message: str
    reasons: list[Reason] = Field(default_factory=list)


class AuditEvent(BaseModel):
    id: UUID
    actor: str
    action: str
    at: datetime
    correlation_id: str
    shelter_id: ShelterId
    reservation_id: UUID | None = None
    before: Status | None = None
    after: Status | None = None
