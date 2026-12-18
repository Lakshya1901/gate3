import base64
import binascii
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from .models import Role, Session, SessionRequest, ShelterId


class Actor(BaseModel):
    id: str
    role: Role
    shelter_id: ShelterId | None
    run_id: str | None
    tenant: str = "local"
    expires_at: datetime


def local_secret() -> bytes:
    secret = os.getenv("GATE3_DEMO_SECRET")
    if secret:
        return secret.encode()
    path = Path(".state/demo.key")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        candidate = path.with_name(f"demo-{uuid4().hex}.key")
        try:
            with os.fdopen(
                os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as handle:
                handle.write(secrets.token_bytes(32))
            try:
                os.link(candidate, path)
            except FileExistsError:
                pass
        finally:
            candidate.unlink(missing_ok=True)
    return path.read_bytes()


def issue(
    secret: bytes, request: SessionRequest, run_id: str, now: datetime
) -> Session:
    actor = Actor(
        id=uuid4().hex,
        role=request.role,
        shelter_id=request.shelter_id,
        run_id=run_id,
        expires_at=now + timedelta(hours=4),
    )
    body = base64.urlsafe_b64encode(actor.model_dump_json().encode()).decode()
    signature = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()
    return Session(
        token=f"{body}.{signature}",
        role=actor.role,
        shelter_id=actor.shelter_id,
        expires_at=actor.expires_at,
    )


def read_token(secret: bytes, token: str, now: datetime) -> Actor | None:
    if len(token) > 1500:
        return None
    body, _, signature = token.partition(".")
    expected = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        return None
    try:
        actor = Actor.model_validate_json(base64.urlsafe_b64decode(body))
    except (ValueError, binascii.Error, ValidationError):
        return None
    return actor if now < actor.expires_at else None
