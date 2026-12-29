import re
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._-]+"),
    re.compile(r'''(?i)(api[_-]?key\s*[:=]\s*)['"]?[A-Za-z0-9._-]+['"]?'''),
    re.compile(r"SECRET-MARKER-[A-Za-z0-9_-]+"),
]


def redact_text(value: str, extra_secrets: list[str] | None = None) -> str:
    result = value
    for pat in SECRET_PATTERNS:
        result = pat.sub("[REDACTED]", result)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 4:
                result = result.replace(secret, "[REDACTED]")
    return result


def redact_obj(obj: Any, extra_secrets: list[str] | None = None) -> Any:
    if isinstance(obj, str):
        return redact_text(obj, extra_secrets)
    if isinstance(obj, list):
        return [redact_obj(i, extra_secrets) for i in obj]
    if isinstance(obj, dict):
        return {k: redact_obj(v, extra_secrets) for k, v in obj.items()}
    return obj
