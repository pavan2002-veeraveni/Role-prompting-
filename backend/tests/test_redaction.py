from app.observability.redaction import redact_obj, redact_text


def test_redacts_openai_style_key():
    raw = "Authorization failed for key sk-proj_1234567890abcdef"
    out = redact_text(raw)
    assert "sk-proj_1234567890abcdef" not in out
    assert "[REDACTED]" in out


def test_redacts_bearer_token():
    raw = "Header: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc.def"
    out = redact_text(raw)
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in out
    assert "[REDACTED]" in out


def test_redacts_api_key_assignments_with_quotes():
    samples = [
        "api_key=mysecretvalue123",
        "API_KEY='quoted_secret_456'",
        'api-key: "double_quoted_789"',
    ]
    for sample in samples:
        out = redact_text(sample)
        assert out == "[REDACTED]", f"Failed to redact: {sample} -> {out}"


def test_redacts_secret_marker_pattern():
    raw = "leak check SECRET-MARKER-ALPHA-77 done"
    out = redact_text(raw)
    assert out == "leak check [REDACTED] done"


def test_redacts_extra_secrets_and_ignores_short_strings():
    raw = "custom=TOPSECRET-TOKEN and tiny=abc"
    out = redact_text(raw, extra_secrets=["TOPSECRET-TOKEN", "abc", ""])
    assert "TOPSECRET-TOKEN" not in out
    assert "[REDACTED]" in out
    # Secrets shorter than 4 chars are ignored by design
    assert "tiny=abc" in out


def test_redact_obj_handles_nested_structures_and_primitives():
    payload = {
        "message": "Found sk-1234567890abcdef and CUSTOM-SECRET-99",
        "items": ["ok", {"nested": "SECRET-MARKER-BETA-12"}],
        "count": 3,
        "flag": True,
        "empty": None,
    }
    cleaned = redact_obj(payload, extra_secrets=["CUSTOM-SECRET-99"])
    assert cleaned["message"] == "Found [REDACTED] and [REDACTED]"
    assert cleaned["items"][0] == "ok"
    assert cleaned["items"][1]["nested"] == "[REDACTED]"
    assert cleaned["count"] == 3
    assert cleaned["flag"] is True
    assert cleaned["empty"] is None


def test_safe_text_remains_unchanged():
    raw = "RoleLab deterministic mock execution completed with 3 personas."
    assert redact_text(raw) == raw
