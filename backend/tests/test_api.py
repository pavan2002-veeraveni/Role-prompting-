import pytest


@pytest.mark.asyncio
async def test_health_endpoint(client):
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "provider_mode": "mock"}


@pytest.mark.asyncio
async def test_persona_crud_and_version_increment(client):
    listed = await client.get("/api/v1/personas")
    assert listed.status_code == 200
    assert [p["key"] for p in listed.json()] == ["auditor", "planner", "teacher"]

    created = await client.post(
        "/api/v1/personas",
        json={
            "key": "reviewer",
            "display_name": "Reviewer",
            "objective": "Review handoffs for evidence and open risks.",
            "tone": "Objective, structured",
            "hard_constraints": ["Flag unsupported claims."],
        },
    )
    assert created.status_code == 201
    persona = created.json()
    assert persona["version"] == 1
    assert persona["key"] == "reviewer"

    # Duplicate key returns 409
    dup = await client.post(
        "/api/v1/personas",
        json={
            "key": "reviewer",
            "display_name": "Reviewer Dup",
            "objective": "Duplicate objective text.",
            "tone": "Direct",
            "hard_constraints": ["Reject duplicates."],
        },
    )
    assert dup.status_code == 409

    # PATCH increments version and preserves untouched fields
    updated = await client.patch(
        f"/api/v1/personas/{persona['id']}",
        json={"tone": "Crisp, evidence-first", "enabled": False},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["version"] == 2
    assert body["tone"] == "Crisp, evidence-first"
    assert body["enabled"] is False
    assert body["display_name"] == "Reviewer"

    # Unknown persona ID returns 404
    missing = await client.patch("/api/v1/personas/nonexistent-id", json={"enabled": True})
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_run_retrieval_traces_and_evidence_endpoints(client):
    run_res = await client.post(
        "/api/v1/runs/isolation",
        json={
            "input_text": "Verify trace redaction end to end.",
            "secret_marker": "SECRET-MARKER-API-99",
            "token_budget": 2500,
        },
    )
    assert run_res.status_code == 200
    run_id = run_res.json()["id"]

    fetched = await client.get(f"/api/v1/runs/{run_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == run_id

    traces = await client.get(f"/api/v1/runs/{run_id}/traces")
    assert traces.status_code == 200
    trace_list = traces.json()
    assert len(trace_list) == 3
    steps = [t["step"] for t in trace_list]
    assert steps == sorted(steps)
    assert "SECRET-MARKER-API-99" not in traces.text

    evidence = await client.get(f"/api/v1/runs/{run_id}/evidence")
    assert evidence.status_code == 200
    ev_body = evidence.json()
    assert ev_body["run_id"] == run_id
    assert ev_body["provider_mode"] == "mock"
    assert ev_body["trace_count"] == len(trace_list)
    assert "deterministic fixtures" in ev_body["note"].lower()
    assert "SECRET-MARKER-API-99" not in evidence.text


@pytest.mark.asyncio
async def test_missing_run_returns_404_and_empty_traces(client):
    assert (await client.get("/api/v1/runs/does-not-exist")).status_code == 404
    assert (await client.get("/api/v1/runs/does-not-exist/evidence")).status_code == 404
    traces = await client.get("/api/v1/runs/does-not-exist/traces")
    assert traces.status_code == 200
    assert traces.json() == []


@pytest.mark.asyncio
async def test_input_validation_errors_return_422(client):
    bad_persona = await client.post(
        "/api/v1/personas",
        json={
            "key": "BAD KEY",
            "display_name": "X",
            "objective": "no",
            "tone": "ok",
            "hard_constraints": [],
        },
    )
    assert bad_persona.status_code == 422

    bad_run = await client.post(
        "/api/v1/runs/behavior-delta",
        json={"input_text": "no", "token_budget": 10},
    )
    assert bad_run.status_code == 422

    bad_iso = await client.post(
        "/api/v1/runs/isolation",
        json={"input_text": "Valid prompt text.", "secret_marker": "x"},
    )
    assert bad_iso.status_code == 422


@pytest.mark.asyncio
async def test_cors_headers_present(client):
    res = await client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "*"
