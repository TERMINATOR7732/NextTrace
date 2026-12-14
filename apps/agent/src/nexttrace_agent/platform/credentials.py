"""Protected local credential storage (Windows DPAPI + restricted POSIX fallback)."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import Protocol

from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)


class CredentialProtectionError(RuntimeError):
    """Raised when local credential protection or unprotection fails."""


class CredentialProtector(Protocol):
    """Abstraction for platform credential encryption/decryption."""

    def protect(self, plaintext: bytes) -> bytes: ...

    def unprotect(self, protected: bytes) -> bytes: ...


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


class WindowsDpapiProtector:
    """Protect credentials for the current Windows user via CryptProtectData."""

    _CRYPTPROTECT_UI_FORBIDDEN = 0x01

    def protect(self, plaintext: bytes) -> bytes:
        if os.name != "nt":
            raise CredentialProtectionError("Windows DPAPI is only available on Windows.")
        if not plaintext:
            raise CredentialProtectionError("Cannot protect an empty credential.")

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            raise CredentialProtectionError("Windows DPAPI is not available on this platform.")
        crypt32 = windll.crypt32
        kernel32 = windll.kernel32

        in_buffer = ctypes.create_string_buffer(plaintext)
        in_blob = _DATA_BLOB(
            len(plaintext),
            ctypes.cast(in_buffer, ctypes.POINTER(ctypes.c_byte)),
        )
        out_blob = _DATA_BLOB()

        ok = crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "NextTrace Agent Device Token",
            None,
            None,
            None,
            self._CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            raise CredentialProtectionError("Windows DPAPI CryptProtectData failed.")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)

    def unprotect(self, protected: bytes) -> bytes:
        if os.name != "nt":
            raise CredentialProtectionError("Windows DPAPI is only available on Windows.")
        if not protected:
            raise CredentialProtectionError("Protected credential payload is empty.")

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            raise CredentialProtectionError("Windows DPAPI is not available on this platform.")
        crypt32 = windll.crypt32
        kernel32 = windll.kernel32

        in_buffer = ctypes.create_string_buffer(protected)
        in_blob = _DATA_BLOB(
            len(protected),
            ctypes.cast(in_buffer, ctypes.POINTER(ctypes.c_byte)),
        )
        out_blob = _DATA_BLOB()

        ok = crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            self._CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            raise CredentialProtectionError("Windows DPAPI CryptUnprotectData failed.")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)


class PosixRestrictedFileProtector:
    """Fallback protector for non-Windows hosts relying on owner-only 0600 file permissions."""

    _PREFIX = b"NT_POSIX_V1:"

    def protect(self, plaintext: bytes) -> bytes:
        if not plaintext:
            raise CredentialProtectionError("Cannot protect an empty credential.")
        return self._PREFIX + plaintext

    def unprotect(self, protected: bytes) -> bytes:
        if not protected.startswith(self._PREFIX):
            raise CredentialProtectionError("Invalid POSIX credential format.")
        return protected[len(self._PREFIX) :]


def default_credential_protector() -> CredentialProtector:
    """Select Windows DPAPI on Windows and restricted-permission storage on POSIX."""
    if os.name == "nt":
        return WindowsDpapiProtector()
    return PosixRestrictedFileProtector()


class CredentialStore:
    """Stores and loads the agent device bearer token using platform protection."""

    def __init__(self, path: Path, protector: CredentialProtector | None = None) -> None:
        self._path = path
        self._protector = protector or default_credential_protector()

    def save_token(self, token: str) -> None:
        normalized = token.strip()
        if not normalized:
            raise CredentialProtectionError("Device token cannot be empty.")
        restrict_directory_permissions(self._path.parent)
        protected = self._protector.protect(normalized.encode("utf-8"))
        tmp_path = self._path.with_suffix(".tmp")
        tmp_path.write_bytes(protected)
        restrict_file_permissions(tmp_path)
        tmp_path.replace(self._path)
        restrict_file_permissions(self._path)

    def load_token(self) -> str | None:
        if not self._path.exists():
            return None
        protected = self._path.read_bytes()
        plaintext = self._protector.unprotect(protected)
        token = plaintext.decode("utf-8").strip()
        if not token:
            raise CredentialProtectionError("Unprotected device token is empty.")
        return token

    def delete_token(self) -> None:
        if self._path.exists():
            self._path.unlink()
