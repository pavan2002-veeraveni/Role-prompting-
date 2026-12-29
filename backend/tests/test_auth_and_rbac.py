import pytest

from app.persistence.models import User
from app.persistence.seed import seed_users
from app.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    get_role_modules,
    hash_password,
    verify_password,
)


def test_scrypt_hash_salted_and_verifiable():
    h1 = hash_password("Secret@123")
    h2 = hash_password("Secret@123")
    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert verify_password("Secret@123", h1) is True
    assert verify_password("Wrong@123", h1) is False
    assert verify_password("Secret@123", "invalid-format") is False


def test_token_roundtrip_tamper_and_expiry():
    token, ttl = create_access_token("u-1", "alice", "auditor", ttl_minutes=5)
    assert ttl == 300
    claims = decode_access_token(token)
    assert claims["sub"] == "u-1"
    assert claims["role"] == "auditor"

    tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    with pytest.raises(TokenError):
        decode_access_token(tampered)

    expired, _ = create_access_token("u-1", "alice", "auditor", ttl_minutes=-1)
    with pytest.raises(TokenError, match="expired"):
        decode_access_token(expired)

    with pytest.raises(TokenError):
        decode_access_token("not.a.valid.jwt.token")


def test_seed_users_is_idempotent(test_db):
    seed_users(test_db)
    usernames = sorted(u.username for u in test_db.query(User).all())
    assert usernames == ["admin", "auditor", "planner", "teacher"]


def test_seeded_ids_are_deterministic_across_instances():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.persistence.db import Base
    from app.persistence.models import Persona
    from app.persistence.seed import seed_personas

    def create_seeded_ids():
        eng = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(bind=eng)
        with sessionmaker(bind=eng)() as s:
            seed_personas(s)
            seed_users(s)
            u_ids = {u.username: u.id for u in s.query(User).all()}
            p_ids = {p.key: p.id for p in s.query(Persona).all()}
        eng.dispose()
        return u_ids, p_ids

    u1, p1 = create_seeded_ids()
    u2, p2 = create_seeded_ids()
    assert u1 == u2
    assert p1 == p2


@pytest.mark.asyncio
async def test_unauthenticated_requests_return_401(anon_client):
    assert (await anon_client.get("/api/v1/health")).status_code == 200
    assert (await anon_client.get("/api/v1/auth/me")).status_code == 401
    assert (await anon_client.get("/api/v1/personas")).status_code == 401
    assert (await anon_client.get("/api/v1/users")).status_code == 401
    assert (
        await anon_client.post("/api/v1/runs/behavior-delta", json={"input_text": "hello world"})
    ).status_code == 401
    assert (
        await anon_client.post("/api/v1/runs/isolation", json={"input_text": "hello world"})
    ).status_code == 401
    assert (
        await anon_client.post("/api/v1/runs/handoff", json={"input_text": "hello world"})
    ).status_code == 401
    assert (
        await anon_client.post("/api/v1/runs/failure-demo", json={"input_text": "hello world"})
    ).status_code == 401


@pytest.mark.asyncio
async def test_login_username_email_bad_password_and_logout(anon_client):
    ok = await anon_client.post("/api/v1/auth/login", json={"username": "teacher", "password": "Teacher@12345"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "teacher"
    assert body["user"]["allowed_modules"] == get_role_modules("teacher")
    assert "password_hash" not in body["user"]

    ok_email = await anon_client.post(
        "/api/v1/auth/login",
        json={"username": "AUDITOR@ROLELAB.LOCAL", "password": "Auditor@12345"},
    )
    assert ok_email.status_code == 200
    assert ok_email.json()["user"]["role"] == "auditor"

    bad = await anon_client.post("/api/v1/auth/login", json={"username": "teacher", "password": "WrongPassword"})
    assert bad.status_code == 401

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = await anon_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "teacher"

    out = await anon_client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200


@pytest.mark.asyncio
async def test_self_registration_blocks_admin_and_duplicates(anon_client):
    blocked = await anon_client.post(
        "/api/v1/auth/register",
        json={
            "username": "sneaky",
            "email": "sneaky@example.com",
            "display_name": "Sneaky User",
            "password": "Password@123",
            "role": "admin",
        },
    )
    assert blocked.status_code == 422

    created = await anon_client.post(
        "/api/v1/auth/register",
        json={
            "username": "new_planner",
            "email": "new_planner@example.com",
            "display_name": "New Planner",
            "password": "Password@123",
            "role": "planner",
        },
    )
    assert created.status_code == 201
    assert created.json()["user"]["role"] == "planner"

    dup = await anon_client.post(
        "/api/v1/auth/register",
        json={
            "username": "new_planner",
            "email": "other@example.com",
            "display_name": "Dup",
            "password": "Password@123",
            "role": "teacher",
        },
    )
    assert dup.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,allowed_endpoints,forbidden_endpoints",
    [
        (
            "teacher",
            ["/api/v1/runs/behavior-delta"],
            ["/api/v1/runs/isolation", "/api/v1/runs/handoff", "/api/v1/runs/failure-demo"],
        ),
        (
            "auditor",
            ["/api/v1/runs/isolation", "/api/v1/runs/failure-demo"],
            ["/api/v1/runs/behavior-delta", "/api/v1/runs/handoff"],
        ),
        (
            "planner",
            ["/api/v1/runs/behavior-delta", "/api/v1/runs/handoff"],
            ["/api/v1/runs/isolation", "/api/v1/runs/failure-demo"],
        ),
        (
            "admin",
            [
                "/api/v1/runs/behavior-delta",
                "/api/v1/runs/isolation",
                "/api/v1/runs/handoff",
                "/api/v1/runs/failure-demo",
            ],
            [],
        ),
    ],
)
async def test_role_endpoint_access_matrix(anon_client, auth_headers, role, allowed_endpoints, forbidden_endpoints):
    headers = auth_headers(role)
    payload = {"input_text": "Verify RBAC role matrix access.", "token_budget": 2500}

    assert (await anon_client.get("/api/v1/personas", headers=headers)).status_code == 200

    for ep in allowed_endpoints:
        res = await anon_client.post(ep, json=payload, headers=headers)
        assert res.status_code == 200, f"{role} should access {ep}"
        assert res.json()["created_by_role"] == role

    for ep in forbidden_endpoints:
        res = await anon_client.post(ep, json=payload, headers=headers)
        assert res.status_code == 403, f"{role} must be blocked from {ep}"

    # Non-admins cannot mutate personas or manage users
    if role != "admin":
        assert (await anon_client.get("/api/v1/users", headers=headers)).status_code == 403
        assert (
            await anon_client.post(
                "/api/v1/personas",
                headers=headers,
                json={
                    "key": f"blocked_{role}",
                    "display_name": "Blocked",
                    "objective": "Must be denied for non-admin.",
                    "tone": "Strict",
                    "hard_constraints": ["Denied"],
                },
            )
        ).status_code == 403


@pytest.mark.asyncio
async def test_cross_role_run_and_evidence_access_is_blocked(anon_client, auth_headers):
    iso_run = await anon_client.post(
        "/api/v1/runs/isolation",
        headers=auth_headers("auditor"),
        json={"input_text": "Auditor-only isolation check.", "token_budget": 2500},
    )
    assert iso_run.status_code == 200
    run_id = iso_run.json()["id"]

    # Auditor & Admin can read; Teacher & Planner are blocked (403)
    assert (await anon_client.get(f"/api/v1/runs/{run_id}", headers=auth_headers("auditor"))).status_code == 200
    assert (await anon_client.get(f"/api/v1/runs/{run_id}", headers=auth_headers("admin"))).status_code == 200
    assert (await anon_client.get(f"/api/v1/runs/{run_id}", headers=auth_headers("teacher"))).status_code == 403
    assert (await anon_client.get(f"/api/v1/runs/{run_id}/traces", headers=auth_headers("planner"))).status_code == 403
    assert (await anon_client.get(f"/api/v1/runs/{run_id}/evidence", headers=auth_headers("teacher"))).status_code == 403


@pytest.mark.asyncio
async def test_admin_user_management_and_self_protection(anon_client, auth_headers):
    admin_hdr = auth_headers("admin")
    users = await anon_client.get("/api/v1/users", headers=admin_hdr)
    assert users.status_code == 200
    assert len(users.json()) == 4
    assert all("password_hash" not in u for u in users.json())

    admin_id = next(u["id"] for u in users.json() if u["username"] == "admin")
    assert (
        await anon_client.patch(f"/api/v1/users/{admin_id}", headers=admin_hdr, json={"enabled": False})
    ).status_code == 400
    assert (
        await anon_client.patch(f"/api/v1/users/{admin_id}", headers=admin_hdr, json={"role": "teacher"})
    ).status_code == 400

    created = await anon_client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "ops_user",
            "email": "ops@rolelab.local",
            "display_name": "Ops User",
            "password": "OpsPassword@123",
            "role": "teacher",
        },
    )
    assert created.status_code == 201
    uid = created.json()["id"]

    # Disable user -> login rejected with 403
    disabled = await anon_client.patch(
        f"/api/v1/users/{uid}",
        headers=admin_hdr,
        json={"enabled": False, "role": "auditor"},
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert disabled.json()["role"] == "auditor"

    login_disabled = await anon_client.post(
        "/api/v1/auth/login",
        json={"username": "ops_user", "password": "OpsPassword@123"},
    )
    assert login_disabled.status_code == 403

    # Unknown user -> 404
    assert (
        await anon_client.patch("/api/v1/users/unknown-id", headers=admin_hdr, json={"enabled": True})
    ).status_code == 404
