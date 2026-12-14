"""Non-admin Windows HKCU startup registration helpers for user-context agent runner."""

from __future__ import annotations

import importlib
import os
import subprocess
from pathlib import Path

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "NextTraceDiagnosticAgent"


def build_autostart_command(*, executable: Path, state_dir: Path | None = None) -> str:
    """Return deterministic quoted startup command line for the background runner."""
    exe_str = f'"{executable.resolve()}"'
    if state_dir is not None:
        return f'{exe_str} --state-dir "{state_dir.resolve()}" run'
    return f"{exe_str} run"


def is_autostart_enabled(value_name: str = RUN_VALUE_NAME) -> str | None:
    """Return configured HKCU Run command string if present, else None."""
    if os.name != "nt":
        return None
    winreg = importlib.import_module("winreg")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            value, _reg_type = winreg.QueryValueEx(key, value_name)
            return str(value)
    except FileNotFoundError:
        return None


def enable_windows_autostart(
    *,
    executable: Path,
    state_dir: Path | None = None,
    value_name: str = RUN_VALUE_NAME,
) -> str:
    """Register NextTrace agent to start silently in user context upon Windows logon."""
    if os.name != "nt":
        raise RuntimeError("Windows autostart registration is only supported on Windows.")
    winreg = importlib.import_module("winreg")
    command = build_autostart_command(executable=executable, state_dir=state_dir)
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, command)
    return command


def disable_windows_autostart(value_name: str = RUN_VALUE_NAME) -> bool:
    """Remove the per-user HKCU Run startup entry if present."""
    if os.name != "nt":
        return False
    winreg = importlib.import_module("winreg")
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, value_name)
            return True
    except FileNotFoundError:
        return False


def launch_detached_windows_runner(*, executable: Path, state_dir: Path) -> int:
    """Launch a detached hidden user-level background agent process on Windows."""
    if os.name != "nt":
        raise RuntimeError("Detached Windows process launcher requires Windows.")
    create_new_process_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    detached_process = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    resolved_exe = str(executable.resolve())
    resolved_state = str(state_dir.resolve())
    args = [resolved_exe, "--state-dir", resolved_state, "run"]
    if executable.name.lower().startswith("python"):
        args = [
            resolved_exe,
            "-m",
            "nexttrace_agent.cli",
            "--state-dir",
            resolved_state,
            "run",
        ]

    proc = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=detached_process | create_new_process_group | create_no_window,
        close_fds=True,
    )
    return int(proc.pid)
