import re
from datetime import UTC, datetime

import jwt
from pydantic import ValidationError

from .auth import Actor
from .models import ShelterId

ROLES = {"volunteer", "caretaker", "dispatcher"}
SHELTERS = {"lotus", "cedar", "peepal", "birch"}


class CognitoVerifier:
    def __init__(self, issuer: str, client_id: str):
        self.issuer = issuer
        self.client_id = client_id
        self.keys = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=3)

    def __call__(self, token: str) -> Actor | None:
        if len(token) > 8192:
            return None
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                options={
                    "require": ["exp", "iss", "sub", "iat", "client_id", "token_use"],
                    "verify_aud": False,
                },
            )
            if (
                claims.get("client_id") != self.client_id
                or claims.get("token_use") != "access"
            ):
                return None
            groups = claims.get("cognito:groups")
            tenant = claims.get("gate3_tenant")
            shelter: ShelterId | None = claims.get("gate3_shelter")
            if not isinstance(groups, list) or not isinstance(tenant, str):
                return None
            roles = {item for item in groups if isinstance(item, str)} & ROLES
            if len(roles) != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", tenant):
                return None
            role = roles.pop()
            if (role == "caretaker" and shelter not in SHELTERS) or (
                role != "caretaker" and shelter
            ):
                return None
            return Actor(
                id=claims["sub"],
                role=role,
                shelter_id=shelter,
                run_id=None,
                tenant=tenant,
                expires_at=datetime.fromtimestamp(claims["exp"], UTC),
            )
        except (jwt.PyJWTError, ValidationError, TypeError, ValueError, OverflowError):
            return None
