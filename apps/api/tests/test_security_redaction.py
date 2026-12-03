"""Focused security redaction, header, and error disclosure tests."""

import logging

from app.core.logging import StructuredJsonFormatter, redact_sensitive_text
from fastapi.testclient import TestClient


def test_redacts_postgres_and_generic_url_passwords() -> None:
    raw = (
        "DB error postgresql+psycopg://svc_user:P@ssw0rd!123@db.internal:5432/nexttrace "
        "and https://ci_user:tok3n_val@registry.internal/repo"
    )
    redacted = redact_sensitive_text(raw)
    assert "P@ssw0rd!123" not in redacted
    assert "tok3n_val" not in redacted
    assert "postgresql+psycopg://svc_user:***@db.internal:5432/nexttrace" in redacted
    assert "https://ci_user:***@registry.internal/repo" in redacted


def test_redacts_authorization_and_bearer_tokens() -> None:
    raw = (
        "Headers: Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc+/= "
        "Fallback: Authorization=Basic dXNlcjpwYXNz"
    )
    redacted = redact_sensitive_text(raw)
    assert "eyJhbGciOiJIUzI1NiJ9.abc+/=" not in redacted
    assert "dXNlcjpwYXNz" not in redacted
    assert "Bearer ***" in redacted
    assert "Basic ***" in redacted


def test_redacts_cookies_and_set_cookie_headers() -> None:
    raw = (
        "Cookie: nt_session=secret_sess_991; csrftoken=csrf_123\n"
        "Set-Cookie: nt_session=abc; HttpOnly"
    )
    redacted = redact_sensitive_text(raw)
    assert "secret_sess_991" not in redacted
    assert "csrf_123" not in redacted
    assert "nt_session=abc" not in redacted


def test_redacts_api_keys_passwords_and_secret_env_vars() -> None:
    raw = (
        'x-api-key: key_live_987654 api_key="ak_12345" '
        'password=mySecretPassword123 "session_secret": "sess_xyz" '
        "DATABASE_URL=postgresql+psycopg://u:p@h:5432/db"
    )
    redacted = redact_sensitive_text(raw)
    for secret in ("key_live_987654", "ak_12345", "mySecretPassword123", "sess_xyz"):
        assert secret not in redacted
    assert "u:p@" not in redacted


def test_redacts_sensitive_query_parameters() -> None:
    raw = "GET /callback?token=tok_abc123&api_key=key_999&password=pw_456&page=2"
    redacted = redact_sensitive_text(raw)
    assert "tok_abc123" not in redacted
    assert "key_999" not in redacted
    assert "pw_456" not in redacted
    assert "page=2" in redacted


def test_structured_json_formatter_redacts_diagnostic_output_and_omits_tracebacks() -> None:
    formatter = StructuredJsonFormatter()
    try:
        raise RuntimeError("diag failed with api_key=diag_secret_999")
    except RuntimeError as exc:
        record = logging.LogRecord(
            name="nexttrace.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Diagnostic output: %s",
            args=("password=diag_pw_111",),
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    formatted = formatter.format(record)
    assert "diag_pw_111" not in formatted
    assert "Traceback" not in formatted
    assert '"exception_type": "RuntimeError"' in formatted


def test_invalid_correlation_id_is_replaced_with_generated_uuid(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"X-Correlation-ID": "bad\nvalue;drop table"},
    )
    assert response.status_code == 200
    cid = response.headers["X-Correlation-ID"]
    assert "bad" not in cid
    assert len(cid) == 36
