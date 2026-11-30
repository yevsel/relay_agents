"""Optional Keycloak JWT verification for owner-scoped tenant access."""

import os
from functools import lru_cache

import jwt
from jwt import PyJWKClient

from app.config import KEYCLOAK_URL, KEYCLOAK_REALM


def keycloak_enabled() -> bool:
    return bool(KEYCLOAK_URL)


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient | None:
    if not keycloak_enabled():
        return None
    url = f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs"
    return PyJWKClient(url)


def verify_token(token: str) -> dict | None:
    if not keycloak_enabled() or not token:
        return None
    client = _jwks_client()
    if client is None:
        return None
    try:
        signing_key = client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience="account",
            options={"verify_aud": False},
        )
        return payload
    except Exception:  # noqa: BLE001
        return None


def owner_from_request(request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        payload = verify_token(auth[7:].strip())
        if payload:
            return payload.get("sub")
    return None


def email_from_request(request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        payload = verify_token(auth[7:].strip())
        if payload:
            return payload.get("email")
    return None