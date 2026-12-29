import json
import pathlib
import re

import pytest

TRACES_DIR = pathlib.Path(__file__).resolve().parents[2] / "traces"
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"SECRET-MARKER-[A-Za-z0-9_-]+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]+"),
]


def test_committed_trace_artifacts_are_valid_and_redacted():
    if not TRACES_DIR.exists():
        pytest.skip("traces/ directory is outside backend-only Docker build context")
    files = sorted(TRACES_DIR.glob("*.json"))
    assert len(files) >= 3

    for fp in files:
        raw = fp.read_text(encoding="utf-8")
        data = json.loads(raw)
        for key in ("run_id", "task_type", "provider_mode", "status", "events"):
            assert key in data, f"{fp.name} missing required key '{key}'"
        assert data["provider_mode"] == "mock"
        assert isinstance(data["events"], list) and len(data["events"]) > 0
        for pat in SECRET_PATTERNS:
            assert not pat.search(raw), f"{fp.name} contains unredacted secret pattern: {pat.pattern}"
