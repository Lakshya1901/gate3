from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from gate3.api import create_app
from gate3.auth import Actor
from gate3.cognito import CognitoVerifier
from gate3.service import Handoff
from gate3.storage import SQLiteStorage


def test_access_token_validation():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = CognitoVerifier("https://example.test/pool", "web-client")
    verifier.keys.get_signing_key_from_jwt = lambda token: type(
        "Jwk", (), {"key": key.public_key()}
    )()
    now = datetime.now(UTC)
    claims = {
        "sub": "account",
        "iss": verifier.issuer,
        "client_id": "web-client",
        "token_use": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "cognito:groups": ["caretaker"],
        "gate3_tenant": "team-a",
        "gate3_shelter": "lotus",
    }

    def check(**changes):
        return verifier(jwt.encode({**claims, **changes}, key, algorithm="RS256"))

    actor = check()
    assert (actor.tenant, actor.role, actor.shelter_id) == (
        "team-a",
        "caretaker",
        "lotus",
    )
    assert check(token_use="id") is None
    assert check(client_id="different") is None
    assert check(iss="https://example.test/wrong") is None
    assert check(gate3_shelter="unknown") is None
    assert check(**{"cognito:groups": ["volunteer", "caretaker"]}) is None
    assert check(exp=now - timedelta(seconds=1)) is None


def test_cross_tenant_resource_is_invisible(tmp_path):
    class TenantSQLite(SQLiteStorage):
        def __init__(self, tenant):
            super().__init__(tmp_path / f"{tenant}.sqlite")
            self.tenant = tenant

    clock = lambda: datetime.now(UTC)
    services = {
        tenant: Handoff(TenantSQLite(tenant), clock, b"test", timedelta(minutes=20))
        for tenant in ("team-a", "team-b")
    }
    tokens = {
        key: Actor(
            id="same-subject",
            role="volunteer",
            shelter_id=None,
            tenant=tenant,
            run_id=None,
            expires_at=clock() + timedelta(minutes=2),
        )
        for key, tenant in (("a", "team-a"), ("b", "team-b"))
    }
    with TestClient(
        create_app(None, verify_identity=tokens.get, tenant_service=services.get)
    ) as client:
        a, b = ({"Authorization": f"Bearer {key}"} for key in ("a", "b"))
        body = {"size": 1}
        rec = client.post("/api/recommendations", headers=a, json=body).json()
        placement = client.post(
            "/api/holds",
            headers={**a, "Idempotency-Key": "test-test-abc"},
            json={**body, "shelter_id": "lotus", "rescue_id": rec["rescue_id"]},
        )
        assert placement.status_code == 201
        id = placement.json()["reservation"]["id"]
        assert client.get(f"/api/reservations/{id}", headers=a).status_code == 200
        assert client.get(f"/api/reservations/{id}", headers=b).status_code == 404
        assert (
            client.post("/api/demo/session", json={"role": "volunteer"}).status_code
            == 404
        )
