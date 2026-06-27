"""Bearer-token auth — one shared token for an internal single-team tool, plus an
optional per-user token map for the Layer 5 review workflow's RBAC.

The legacy token is read from `API_AUTH_TOKEN` (backend/.env, loaded by common.config).
Existing read routers depend on `require_token`; only `/health` is open. This surfaces
draft political strategy before it's public, so the gate is not optional even for an
internal tool.

Layer 5 adds roles (analyst | reviewer | approver | admin) because Approve/Reject must be
human-only *and* attributable (PRD I.6 / II.9). Routers that act on the review state
machine depend on `current_user`, which resolves a bearer token to a `User`:

  - `API_USERS` (JSON env): {"<token>": {"name": "...", "role": "approver"}, ...}
  - the legacy `API_AUTH_TOKEN` always resolves to a built-in `admin` user, so nothing
    breaks if `API_USERS` is unset.
"""
from __future__ import annotations

import json
import logging
import os

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import backend.common.config  # noqa: F401  — import side-effect loads .env via dotenv
from backend.layer5_copilot.schema import User, make_user_id

log = logging.getLogger("api.auth")

_bearer = HTTPBearer(auto_error=False)


def _expected_token() -> str:
    token = os.environ.get("API_AUTH_TOKEN")
    if not token:
        # Misconfiguration, not an auth failure — fail loudly rather than allow-all.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API_AUTH_TOKEN is not set on the server",
        )
    return token


def require_token(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    """FastAPI dependency: 401 unless a correct `Authorization: Bearer <token>` is sent."""
    if creds is None or creds.scheme.lower() != "bearer" or creds.credentials != _expected_token():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# --------------------------------------------------------------------------- #
# Layer 5 RBAC — resolve a bearer token to a User with a role.
# --------------------------------------------------------------------------- #
def _user_registry() -> dict[str, User]:
    """token -> User. Built fresh each call (cheap; keeps tests that set env honest).

    `API_USERS` is JSON {token: {"name", "role"}}; the legacy `API_AUTH_TOKEN` is always
    mapped to a built-in admin so the new routers work even before any users are defined.
    """
    registry: dict[str, User] = {}
    raw = os.environ.get("API_USERS")
    if raw:
        try:
            for token, info in json.loads(raw).items():
                name = (info or {}).get("name", token[:8])
                role = (info or {}).get("role", "analyst")
                registry[token] = User(id=make_user_id(name), name=name, role=role)
        except (json.JSONDecodeError, AttributeError) as e:
            log.warning("API_USERS is set but unparseable (%s); ignoring it", e)
    legacy = os.environ.get("API_AUTH_TOKEN")
    if legacy:
        registry.setdefault(
            legacy, User(id=make_user_id("system-admin"), name="system-admin", role="admin"))
    return registry


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """FastAPI dependency for Layer 5 routers: 401 unless the bearer token resolves to a
    known User. The User (and its role) is then used to gate review-state transitions."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = _user_registry().get(creds.credentials)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
