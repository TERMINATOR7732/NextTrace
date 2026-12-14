"""Restrictive file and directory ACL helpers for agent configuration and credentials."""

from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path


def _get_windows_current_user_sid() -> str:
    """Return the current process token user SID string (e.g. 'S-1-5-21-...')."""
    if os.name != "nt":
        raise RuntimeError("Windows SID lookup is only supported on Windows.")

    windll = getattr(ctypes, "windll", None)
    if windll is None:
        raise RuntimeError("ctypes.windll is unavailable.")

    from ctypes import wintypes

    kernel32 = windll.kernel32
    advapi32 = windll.advapi32

    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR)]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    token_query = 0x0008
    token_user_class = 1
    token_handle = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), token_query, ctypes.byref(token_handle)
    ):
        raise OSError("Failed to open current process token for SID lookup.")

    try:
        needed = wintypes.DWORD(0)
        advapi32.GetTokenInformation(
            token_handle, token_user_class, None, 0, ctypes.byref(needed)
        )
        if needed.value == 0:
            raise OSError("Failed to query token user buffer size.")
        buf = ctypes.create_string_buffer(needed.value)
        if not advapi32.GetTokenInformation(
            token_handle, token_user_class, buf, needed.value, ctypes.byref(needed)
        ):
            raise OSError("Failed to retrieve Windows user SID from process token.")
        sid_ptr = ctypes.c_void_p.from_buffer(buf).value
        sid_str_ptr = wintypes.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(sid_ptr, ctypes.byref(sid_str_ptr)):
            raise OSError("Failed to convert Windows user SID to string.")
        try:
            sid_text = str(sid_str_ptr.value or "")
        finally:
            if sid_str_ptr:
                kernel32.LocalFree(sid_str_ptr)
        if not sid_text.startswith("S-"):
            raise OSError(f"Unexpected Windows SID format: {sid_text!r}")
        return sid_text
    finally:
        kernel32.CloseHandle(token_handle)


def _system_icacls_path() -> Path:
    system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    candidate = system_root / "System32" / "icacls.exe"
    if not candidate.is_file():
        raise FileNotFoundError(f"Expected icacls.exe not found at {candidate}")
    return candidate


def restrict_directory_permissions(path: Path) -> None:
    """Restrict a directory so only the owning OS user has access."""
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(path, 0o700)
        return

    sid = _get_windows_current_user_sid()
    icacls = _system_icacls_path()
    subprocess.run(
        [
            str(icacls),
            str(path),
            "/inheritance:r",
            "/grant:r",
            f"*{sid}:(OI)(CI)F",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )


def restrict_file_permissions(path: Path) -> None:
    """Restrict a file so only the owning OS user can read/write it."""
    if not path.exists():
        return
    if os.name != "nt":
        os.chmod(path, 0o600)
        return

    sid = _get_windows_current_user_sid()
    icacls = _system_icacls_path()
    subprocess.run(
        [
            str(icacls),
            str(path),
            "/inheritance:r",
            "/grant:r",
            f"*{sid}:F",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
