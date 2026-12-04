# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building nexttrace-agent.exe on Windows."""

from pathlib import Path

project_root = Path(SPECPATH)
src_dir = project_root / "src"

a = Analysis(
    [str(src_dir / "nexttrace_agent" / "cli.py")],
    pathex=[str(src_dir)],
    binaries=[],
    datas=[],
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
)
