"""Single-instance process lock and OS shutdown/stop signaling helpers."""

from __future__ import annotations

import ctypes
import hashlib
import importlib
import os
import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)


class DuplicateInstanceError(RuntimeError):
    """Raised when another diagnostic agent instance already owns the state directory."""


def _state_scope_hash(state_dir: Path) -> str:
    normalized = str(state_dir.resolve())
    if os.name == "nt":
        normalized = normalized.lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def windows_mutex_name(state_dir: Path) -> str:
    """Return a non-admin session-local named Mutex identifier scoped to state_dir."""
    return f"Local\\NextTraceAgentMutex_{_state_scope_hash(state_dir)}"


def windows_stop_event_name(state_dir: Path) -> str:
    """Return a non-admin session-local named Event identifier for graceful stops."""
    return f"Local\\NextTraceAgentStop_{_state_scope_hash(state_dir)}"


class AgentInstanceCoordinator:
    """Coordinate single-instance locking, interruptible waits, and OS shutdown signals."""

    def __init__(self, state_dir: Path) -> None:
        self._state_dir = state_dir.resolve()
        self._pid_file = self._state_dir / "agent.pid"
        self._posix_lock_file = self._state_dir / "agent.lock"
        self._posix_lock_fh: Any | None = None
        self._mutex_handle: int | None = None
        self._stop_event_handle: int | None = None
        self._ctrl_handler_ref: Any | None = None
        self._local_stop = threading.Event()
        self._acquired = False
        self._kernel32: Any | None = None

    @property
    def stop_requested(self) -> bool:
        return self._local_stop.is_set()

    def request_stop(self) -> None:
        self._local_stop.set()
        if os.name == "nt" and self._kernel32 is not None and self._stop_event_handle is not None:
            self._kernel32.SetEvent(self._stop_event_handle)

    def acquire(self) -> None:
        if self._acquired:
            return
        restrict_directory_permissions(self._state_dir)
        if os.name == "nt":
            self._acquire_windows()
        else:
            self._acquire_posix()
        self._pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
        restrict_file_permissions(self._pid_file)
        self._acquired = True

    def _acquire_windows(self) -> None:
        from ctypes import wintypes

        win_dll_cls = getattr(ctypes, "WinDLL", None)
        if win_dll_cls is None:
            raise RuntimeError("ctypes.WinDLL is unavailable on Windows.")

        kernel32 = win_dll_cls("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateEventW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        kernel32.CreateEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.SetEvent.restype = wintypes.BOOL
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        set_last_err = getattr(ctypes, "set_last_error", None)
        get_last_err = getattr(ctypes, "get_last_error", None)
        error_already_exists = 183
        if callable(set_last_err):
            set_last_err(0)
        mutex_handle = kernel32.CreateMutexW(None, True, windows_mutex_name(self._state_dir))
        last_err = int(get_last_err()) if callable(get_last_err) else 0
        if not mutex_handle:
            raise OSError(f"CreateMutexW failed with Win32 error {last_err}")
        if last_err == error_already_exists:
            kernel32.CloseHandle(mutex_handle)
            raise DuplicateInstanceError(
                "Another NextTrace diagnostic agent instance is already running."
            )

        if callable(set_last_err):
            set_last_err(0)
        stop_handle = kernel32.CreateEventW(
            None, True, False, windows_stop_event_name(self._state_dir)
        )
        if not stop_handle:
            stop_err = int(get_last_err()) if callable(get_last_err) else 0
            kernel32.CloseHandle(mutex_handle)
            raise OSError(f"CreateEventW failed with Win32 error {stop_err}")

        self._kernel32 = kernel32
        self._mutex_handle = int(mutex_handle)
        self._stop_event_handle = int(stop_handle)

    def _acquire_posix(self) -> None:
        fcntl_mod = importlib.import_module("fcntl")
        fh = self._posix_lock_file.open("a+", encoding="utf-8")
        try:
            fcntl_mod.flock(fh.fileno(), fcntl_mod.LOCK_EX | fcntl_mod.LOCK_NB)
        except BlockingIOError as exc:
            fh.close()
            raise DuplicateInstanceError(
                "Another NextTrace diagnostic agent instance is already running."
            ) from exc
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        restrict_file_permissions(self._posix_lock_file)
        self._posix_lock_fh = fh

    def install_signal_handlers(self, on_stop: Callable[[], None] | None = None) -> None:
        """Install cross-platform signals plus Win32 console/logoff/shutdown ctrl handler."""

        def _handle_stop(*_args: object) -> None:
            self.request_stop()
            if on_stop is not None:
                on_stop()

        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                signal.signal(sig, _handle_stop)

        if os.name == "nt":
            win_functype = getattr(ctypes, "WINFUNCTYPE", None)
            if win_functype is not None and self._kernel32 is not None:
                from ctypes import wintypes

                handler_type = win_functype(wintypes.BOOL, wintypes.DWORD)

                def _console_ctrl(ctrl_type: int) -> bool:
                    # 0=CTRL_C, 1=CTRL_BREAK, 2=CTRL_CLOSE, 5=CTRL_LOGOFF, 6=CTRL_SHUTDOWN
                    if ctrl_type in {0, 1, 2, 5, 6}:
                        _handle_stop()
                        return True
                    return False

                ctrl_ref = handler_type(_console_ctrl)
                self._kernel32.SetConsoleCtrlHandler.argtypes = [handler_type, wintypes.BOOL]
                self._kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL
                if self._kernel32.SetConsoleCtrlHandler(ctrl_ref, True):
                    self._ctrl_handler_ref = ctrl_ref

    def wait_for_stop(self, timeout_seconds: float) -> bool:
        """Sleep up to timeout_seconds, returning True immediately when stop is signaled."""
        if self._local_stop.is_set():
            return True
        clamped = max(0.0, timeout_seconds)
        if os.name == "nt" and self._kernel32 is not None and self._stop_event_handle is not None:
            wait_ms = int(clamped * 1000)
            result = self._kernel32.WaitForSingleObject(self._stop_event_handle, wait_ms)
            if result == 0:  # WAIT_OBJECT_0
                self._local_stop.set()
                return True
            return self._local_stop.is_set()
        return self._local_stop.wait(timeout=clamped)

    def release(self) -> None:
        if os.name == "nt" and self._kernel32 is not None:
            if self._ctrl_handler_ref is not None:
                self._kernel32.SetConsoleCtrlHandler(self._ctrl_handler_ref, False)
                self._ctrl_handler_ref = None
            if self._stop_event_handle is not None:
                self._kernel32.CloseHandle(self._stop_event_handle)
                self._stop_event_handle = None
            if self._mutex_handle is not None:
                self._kernel32.ReleaseMutex(self._mutex_handle)
                self._kernel32.CloseHandle(self._mutex_handle)
                self._mutex_handle = None
        if self._posix_lock_fh is not None:
            try:
                fcntl_mod = importlib.import_module("fcntl")
                fcntl_mod.flock(self._posix_lock_fh.fileno(), fcntl_mod.LOCK_UN)
            finally:
                self._posix_lock_fh.close()
                self._posix_lock_fh = None
        if self._acquired and self._pid_file.exists():
            self._pid_file.unlink(missing_ok=True)
        self._acquired = False


def is_instance_running(state_dir: Path) -> bool:
    """Return True if an agent instance currently holds the state_dir lock (non-racing probe)."""
    resolved = state_dir.resolve()
    if os.name == "nt":
        from ctypes import wintypes

        win_dll_cls = getattr(ctypes, "WinDLL", None)
        if win_dll_cls is None:
            return False
        kernel32 = win_dll_cls("kernel32", use_last_error=True)
        kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.OpenMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        synchronize = 0x00100000
        handle = kernel32.OpenMutexW(synchronize, False, windows_mutex_name(resolved))
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True

    lock_file = resolved / "agent.lock"
    if not lock_file.exists():
        return False
    fcntl_mod = importlib.import_module("fcntl")
    fh = lock_file.open("a+", encoding="utf-8")
    try:
        fcntl_mod.flock(fh.fileno(), fcntl_mod.LOCK_EX | fcntl_mod.LOCK_NB)
    except BlockingIOError:
        return True
    else:
        fcntl_mod.flock(fh.fileno(), fcntl_mod.LOCK_UN)
        return False
    finally:
        fh.close()


def read_running_pid(state_dir: Path) -> int | None:
    """Return recorded agent PID if present and valid."""
    pid_path = state_dir.resolve() / "agent.pid"
    if not pid_path.is_file():
        return None
    try:
        raw = pid_path.read_text(encoding="utf-8").strip()
        return int(raw) if raw else None
    except (OSError, ValueError):
        return None


def signal_running_agent_stop(state_dir: Path, *, wait_seconds: float = 10.0) -> bool:
    """Signal a running agent instance for state_dir to stop gracefully.

    Returns True when a running instance was signaled (or observed stopped), False when none found.
    """
    resolved = state_dir.resolve()
    if os.name == "nt":
        from ctypes import wintypes

        win_dll_cls = getattr(ctypes, "WinDLL", None)
        if win_dll_cls is None:
            return False
        kernel32 = win_dll_cls("kernel32", use_last_error=True)
        kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.OpenEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.SetEvent.restype = wintypes.BOOL
        kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.OpenMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        event_modify_state = 0x0002
        synchronize = 0x00100000
        handle = kernel32.OpenEventW(event_modify_state, False, windows_stop_event_name(resolved))
        if not handle:
            return False
        try:
            kernel32.SetEvent(handle)
        finally:
            kernel32.CloseHandle(handle)

        deadline = time.monotonic() + max(0.5, wait_seconds)
        while time.monotonic() < deadline:
            m_handle = kernel32.OpenMutexW(synchronize, False, windows_mutex_name(resolved))
            if not m_handle:
                return True
            kernel32.CloseHandle(m_handle)
            time.sleep(0.1)
        return True

    pid = read_running_pid(resolved)
    if pid is None or pid == os.getpid():
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        (resolved / "agent.pid").unlink(missing_ok=True)
        return False

    deadline = time.monotonic() + max(0.5, wait_seconds)
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return True
