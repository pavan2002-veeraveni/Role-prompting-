"""Authentication, password hashing (scrypt), signed bearer tokens, and RBAC policy."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Literal

from app.config import settings

RoleName = Literal["admin", "teacher", "auditor", "planner"]

ROLE_MODULES: dict[str, list[str]] = {
    "admin": ["personas", "delta", "isolation", "handoff", "failure", "traces", "users"],
    "teacher": ["personas", "delta", "traces"],
    "auditor": ["personas", "isolation", "failure", "traces"],
    "planner": ["personas", "delta", "handoff", "traces"],
}

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": [
        "personas:read",
        "personas:write",
        "runs:behavior_delta",
        "runs:isolation",
        "runs:handoff",
        "runs:failure_demo",
        "traces:read",
        "users:manage",
    ],
    "teacher": [
        "personas:read",
        "runs:behavior_delta",
        "traces:read",
    ],
    "auditor": [
        "personas:read",
        "runs:isolation",
        "runs:failure_demo",
        "traces:read",
    ],
    "planner": [
        "personas:read",
        "runs:behavior_delta",
        "runs:handoff",
        "traces:read",
    ],
}

TASK_TYPE_PERMISSION: dict[str, str] = {
    "behavior_delta": "runs:behavior_delta",
    "isolation": "runs:isolation",
    "handoff": "runs:handoff",
    "failure_demo": "runs:failure_demo",
}

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1


def get_role_modules(role: str) -> list[str]:
    return list(ROLE_MODULES.get(role, []))


def get_role_permissions(role: str) -> list[str]:
    return list(ROLE_PERMISSIONS.get(role, []))


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, [])


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_hex, digest_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user_id: str, username: str, role: str, ttl_minutes: int | None = None) -> tuple[str, int]:
    ttl_seconds = (ttl_minutes if ttl_minutes is not None else settings.auth_token_ttl_minutes) * 60
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "typ": "access",
        "iat": now,
        "exp": now + ttl_seconds,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(settings.auth_secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"
    return token, ttl_seconds


class TokenError(ValueError):
    """Raised when a bearer token is invalid, tampered with, or expired."""


def decode_access_token(token: str) -> dict:
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("Malformed token.")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(settings.auth_secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise TokenError("Invalid token encoding.") from exc
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise TokenError("Invalid token signature.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise TokenError("Invalid token payload.") from exc
    if payload.get("typ") != "access" or not payload.get("sub"):
        raise TokenError("Invalid token claims.")
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise TokenError("Token has expired.")
    return payload
