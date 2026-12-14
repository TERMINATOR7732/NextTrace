# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building nexttrace-agent.exe on Windows."""

from pathlib import Path

project_root = Path(SPECPATH)
src_dir = project_root / "src"
win_pkg_dir = project_root / "packaging" / "windows"
icon_file = win_pkg_dir / "nexttrace-agent.ico"
version_file = win_pkg_dir / "file_version_info.txt"

a = Analysis(
    [str(src_dir / "nexttrace_agent" / "cli.py")],
    pathex=[str(src_dir)],
    binaries=[],
    datas=[(str(win_pkg_dir / "PACKAGING_NOTICE.txt"), "packaging/windows")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="nexttrace-agent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=str(icon_file) if icon_file.is_file() else None,
    version=str(version_file) if version_file.is_file() else None,
)
