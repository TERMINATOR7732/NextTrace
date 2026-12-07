"""Conservative upload validation, signature verification, and filename sanitization."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class UploadValidationError(ValueError):
    """Raised when an uploaded file violates size, extension, MIME, or signature policy."""


# Conservative allowlist for support & diagnostic attachments.
# Explicitly excludes HTML, SVG, JS, executables, scripts, and arbitrary archives.
ALLOWED_EXTENSION_TYPES: dict[str, tuple[str, ...]] = {
    ".txt": ("text/plain",),
    ".log": ("text/plain", "text/x-log", "application/octet-stream"),
    ".csv": ("text/csv", "text/plain", "application/csv"),
    ".json": ("application/json", "text/json", "text/plain"),
    ".png": ("image/png",),
    ".jpg": ("image/jpeg",),
    ".jpeg": ("image/jpeg",),
    ".pdf": ("application/pdf",),
}

CANONICAL_CONTENT_TYPES: dict[str, str] = {
    ".txt": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
}

_DISALLOWED_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_SAFE_FILENAME_CHARS_RE = re.compile(r"[^A-Za-z0-9._ -]")


@dataclass(frozen=True)
class ValidatedUploadHeader:
    """Validated filename, extension, and canonical content type."""

    display_filename: str
    extension: str
    canonical_content_type: str


def sanitize_display_filename(raw_filename: str | None) -> str:
    """Normalize an uploaded filename to a safe single-segment display name."""
    if not raw_filename:
        raise UploadValidationError("Filename is required")

    # Strip any Windows or POSIX directory components.
    base = raw_filename.replace("\\", "/").split("/")[-1]
    base = _DISALLOWED_CONTROL_CHARS_RE.sub("", base).strip()
    base = base.lstrip(".")
    base = _SAFE_FILENAME_CHARS_RE.sub("_", base).strip()

    if not base or base in {".", ".."}:
        raise UploadValidationError("Filename is invalid after sanitization")

    if len(base) > 180:
        stem = Path(base).stem[:150]
        ext = Path(base).suffix[:20]
        base = f"{stem}{ext}"

    return base


def validate_upload_metadata(
    *,
    raw_filename: str | None,
    declared_content_type: str | None,
) -> ValidatedUploadHeader:
    """Validate extension and declared MIME compatibility before inspecting file bytes."""
    display_filename = sanitize_display_filename(raw_filename)
    ext = Path(display_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSION_TYPES:
        raise UploadValidationError(
            f"File extension '{ext or '(none)'}' is not permitted. "
            "Allowed: .txt, .log, .csv, .json, .png, .jpg, .jpeg, .pdf"
        )

    cleaned_mime = (declared_content_type or "").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_EXTENSION_TYPES[ext]
    if cleaned_mime and cleaned_mime not in allowed_mimes:
        # Allow generic application/octet-stream only for .log or empty client MIME.
        if not (cleaned_mime == "application/octet-stream" and ext == ".log"):
            raise UploadValidationError(
                f"Declared content type '{cleaned_mime}' does not match extension '{ext}'"
            )

    return ValidatedUploadHeader(
        display_filename=display_filename,
        extension=ext,
        canonical_content_type=CANONICAL_CONTENT_TYPES[ext],
    )


def verify_file_signature(
    *,
    extension: str,
    sample_bytes: bytes,
    full_bytes_for_json: bytes | None = None,
) -> None:
    """Verify actual file bytes match the claimed extension; reject disguised payloads."""
    if not sample_bytes:
        raise UploadValidationError("Uploaded file is empty")

    if extension == ".png":
        if not sample_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise UploadValidationError("File content does not match PNG signature")
        return

    if extension in {".jpg", ".jpeg"}:
        if not sample_bytes.startswith(b"\xff\xd8\xff"):
            raise UploadValidationError("File content does not match JPEG signature")
        return

    if extension == ".pdf":
        if not sample_bytes.startswith(b"%PDF-"):
            raise UploadValidationError("File content does not match PDF signature")
        return

    if extension in {".txt", ".log", ".csv", ".json"}:
        if b"\x00" in sample_bytes:
            raise UploadValidationError(
                "Binary content is not permitted for text/structured uploads"
            )
        # Reject common executable / HTML signatures disguised as text/log/json.
        stripped = sample_bytes.lstrip().lower()
        if sample_bytes.startswith((b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe")):
            raise UploadValidationError("Executable binary signatures are prohibited")
        if stripped.startswith((b"<!doctype html", b"<html", b"<script", b"<svg")):
            raise UploadValidationError("HTML and SVG payloads are prohibited")
        try:
            sample_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UploadValidationError("Text/JSON upload must be valid UTF-8") from exc

        if extension == ".json" and full_bytes_for_json is not None:
            try:
                json.loads(full_bytes_for_json.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UploadValidationError("JSON upload is not valid JSON") from exc


def generate_opaque_object_key(
    *,
    organization_id: uuid.UUID,
    attachment_id: uuid.UUID,
    now: datetime | None = None,
) -> str:
    """Generate a backend-owned opaque storage key unrelated to the original filename."""
    ts = now or datetime.now(UTC)
    return f"{organization_id}/{ts:%Y/%m}/{attachment_id.hex}"


def build_safe_download_headers(
    *,
    display_filename: str,
    content_type: str,
    size_bytes: int,
) -> dict[str, str]:
    """Return hardened headers forcing attachment download without MIME sniffing."""
    safe_name = display_filename.replace('"', "_")
    return {
        "Content-Type": content_type,
        "Content-Disposition": f'attachment; filename="{safe_name}"',
        "Content-Length": str(size_bytes),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }
