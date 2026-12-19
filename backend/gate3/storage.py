import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field

from .models import AuditEvent, Reservation, Shelter, ShelterId

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "simulation.json"


class StoredReservation(BaseModel):
    reservation: Reservation
    owner: str
    code_nonce: str | None = None


class IdempotentResult(BaseModel):
    request_hash: str
    result: dict
    error_status: int | None = None


class Ledger(BaseModel):
    run_id: str
    dataset: Literal["Simulation", "Operator-verified"] = "Simulation"
    shelters: dict[ShelterId, Shelter] = Field(default_factory=dict)
    reservations: dict[str, StoredReservation] = Field(default_factory=dict)
    codes: dict[str, str] = Field(default_factory=dict)
    idempotency: dict[str, IdempotentResult] = Field(default_factory=dict)
    audit: list[AuditEvent] = Field(default_factory=list)
    discrepancies: set[ShelterId] = Field(default_factory=set)
    failed_code_attempts: dict[ShelterId, list[datetime]] = Field(default_factory=dict)


def seed(now: datetime) -> Ledger:
    import json

    shelters = {}
    for row in json.loads(SEED_PATH.read_text()):
        age = row.pop("verified_minutes_ago")
        shelter = Shelter(
            **row,
            held=0,
            intake="open",
            version=0,
            last_verified=now - timedelta(minutes=age),
        )
        shelters[shelter.id] = shelter
    return Ledger(run_id=uuid4().hex, shelters=shelters)


@dataclass(frozen=True)
class DynamoRevision:
    head: int
    shelters: dict[str, int | None]


Revision = int | DynamoRevision


class Storage(Protocol):
    label: Literal["DynamoDB Local", "SQLite", "DynamoDB"]

    def read(self) -> tuple[Revision, Ledger] | None: ...

    def put(
        self, expected: Revision | None, ledger: Ledger, previous: Ledger | None = None
    ) -> bool: ...


class SQLiteStorage:
    label = "SQLite"

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS ledger (pk INTEGER PRIMARY KEY, version INTEGER, data TEXT)"
            )

    def connect(self):
        return closing(sqlite3.connect(self.path, timeout=5, isolation_level=None))

    def read(self):
        with self.connect() as db:
            row = db.execute("SELECT version, data FROM ledger WHERE pk = 1").fetchone()
        return (row[0], Ledger.model_validate_json(row[1])) if row else None

    def put(
        self, expected: int | None, ledger: Ledger, previous: Ledger | None = None
    ) -> bool:
        payload = ledger.model_dump_json(exclude_computed_fields=True)
        with self.connect() as db:
            if expected is None:
                cursor = db.execute(
                    "INSERT OR IGNORE INTO ledger VALUES (1, 0, ?)", (payload,)
                )
            else:
                cursor = db.execute(
                    "UPDATE ledger SET version = ?, data = ? WHERE pk = 1 AND version = ?",
                    (expected + 1, payload, expected),
                )
            return cursor.rowcount == 1


def build_storage() -> Storage:
    adapter = os.getenv("GATE3_STORAGE", "sqlite")
    if adapter == "sqlite":
        return SQLiteStorage(
            Path(os.getenv("GATE3_SQLITE_PATH", ".state/gate3.sqlite3"))
        )
    if adapter == "dynamo":
        from .dynamo import DynamoStorage

        return DynamoStorage(
            os.getenv("GATE3_DYNAMO_URL", "http://127.0.0.1:8010"),
            os.getenv("GATE3_DYNAMO_TABLE", "gate3-simulation"),
        )
    raise ValueError("GATE3_STORAGE must be sqlite or dynamo")
