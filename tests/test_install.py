"""Installer scripts, icon, and the no-console GUI entry point."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

from seriousbooks_toolkit import app_icon, gui_launch

ROOT = Path(__file__).resolve().parent.parent
WIN = ROOT / "install" / "windows"
UNIX = ROOT / "install" / "mac-linux"


def _entries(group: str):
    eps = metadata.entry_points()
    if hasattr(eps, "select"):
        return list(eps.select(group=group))
    return list(eps.get(group, []))  # type: ignore[arg-type]


def test_gui_launch_module_and_entry_point():
    assert callable(gui_launch.main)
    names = {e.name: e for e in _entries("gui_scripts")}
    assert "seriousbooks-gui" in names
    loaded = names["seriousbooks-gui"].load()
    assert loaded is gui_launch.main or loaded.__module__.endswith("gui_launch")


def test_console_scripts_still_present():
    names = {e.name for e in _entries("console_scripts")}
    assert "seriousbooks" in names
    assert "seriousbooks-toolkit" in names


def test_write_icon_multi_size_ico(tmp_path):
    dest = tmp_path / "seriousbooks.ico"
    png = tmp_path / "seriousbooks.png"
    app_icon.write_icon(dest, png)
    data = dest.read_bytes()
    reserved, typ, count = struct.unpack_from("<HHH", data)
    assert reserved == 0 and typ == 1
    assert count == len(app_icon.SIZES)
    assert png.is_file() and png.stat().st_size > 100
    from PIL import Image
    im = Image.open(dest)
    assert im.format == "ICO"
    assert im.size[0] >= 16


def test_shipped_windows_ico_is_valid():
    data = (WIN / "seriousbooks.ico").read_bytes()
    reserved, typ, count = struct.unpack_from("<HHH", data)
    assert reserved == 0 and typ == 1 and count >= 4
    from PIL import Image
    assert Image.open(WIN / "seriousbooks.ico").format == "ICO"


def test_windows_installer_files():
    bat = (WIN / "Install-SeriousBooks.bat").read_bytes()
    ps1 = (WIN / "install.ps1").read_bytes()
    assert bat.startswith(b"@echo off")
    assert b"\r\n" in bat and b"\r\n" in ps1
    bat_t = bat.decode("utf-8")
    ps1_t = ps1.decode("utf-8")
    assert "-ExecutionPolicy Bypass" in bat_t
    assert "install.ps1" in bat_t
    assert "raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/install.ps1" in bat_t
    assert "master.zip" in ps1_t
    assert "Python.Python.3.12" in ps1_t
    assert "PrependPath=1" in ps1_t
    assert "master init" in ps1_t
    assert "SeriousBooks Toolkit" in ps1_t
    assert "Update SeriousBooks Toolkit" in ps1_t
    assert "Uninstall SeriousBooks Toolkit" in ps1_t
    assert "Press Enter" in ps1_t or "pause" in ps1_t
    # Uninstall must keep books and the master folder.
    assert "will NOT be deleted" in ps1_t
    assert "_master" in ps1_t
    assert "Type YES" in ps1_t
    # Do not tell users to change the system execution policy.
    assert "Set-ExecutionPolicy" not in ps1_t
    assert "Set-ExecutionPolicy" not in bat_t


def test_unix_installer_file():
    sh = UNIX / "install.sh"
    text = sh.read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
    assert "master.zip" in text
    assert "master init" in text
    assert "seriousbooks-gui" in text
    assert ".desktop" in text
    assert "SeriousBooks Toolkit.app" in text


def test_powershell_parses_if_available():
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    # The box may have a local tarball copy used during development.
    extra = Path("/tmp/pwsh/pwsh")
    if extra.is_file() and os.access(extra, os.X_OK):
        pwsh = pwsh or str(extra)
    if not pwsh:
        pytest.skip("PowerShell is not installed")
    ps1 = str(WIN / "install.ps1").replace("'", "''")
    script = (
        f"$path = '{ps1}'; "
        "$tokens = $null; $errors = $null; "
        "[void][System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors); "
        "if ($errors -and $errors.Count) { $errors | ForEach-Object { Write-Output $_.ToString() }; exit 1 }"
    )
    r = subprocess.run(
        [pwsh, "-NoProfile", "-Command", script],
        check=False, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_shellcheck_install_sh_if_available():
    exe = shutil.which("shellcheck")
    if not exe:
        pytest.skip("shellcheck is not installed")
    r = subprocess.run([exe, "-x", str(UNIX / "install.sh")], check=False, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr



def test_installers_stop_running_gui_before_pip():
    """Update must close a running toolkit before pip, or Windows hits WinError 32."""
    ps1 = (WIN / "install.ps1").read_text(encoding="utf-8")
    sh = (UNIX / "install.sh").read_text(encoding="utf-8")
    msg = "Closing SeriousBooks Toolkit so it can update..."
    assert msg in ps1
    assert msg in sh
    assert "Stop-ToolkitProcesses" in ps1
    assert "Stop-Process" in ps1
    assert ps1.index("Stop-ToolkitProcesses -HomeDir") < ps1.index("Install-Toolkit -VenvPython")
    assert "pkill" in sh
    assert sh.index(msg) < sh.index("pip install --upgrade")
    assert "Close the app, then run Update again." in ps1
    assert "close it and run the installer again" in sh


def test_gui_launch_help_does_not_start_server(capsys):
    with pytest.raises(SystemExit) as ei:
        gui_launch.main(["--help"])
    assert ei.value.code == 0
    out = capsys.readouterr().out
    assert "gui" in out.lower() or "port" in out.lower() or "browser" in out.lower()


MAC = ROOT / "install" / "mac"


def test_mac_command_installer():
    cmd = MAC / "Install-SeriousBooks.command"
    text = cmd.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/bash")
    assert "install.sh" in text and "raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/mac-linux/install.sh" in text
    assert "Applications/SeriousBooks Toolkit.app" in text
    if os.name != "nt":
        assert os.access(cmd, os.X_OK), "the .command must be executable so it can be double-clicked"
    import zipfile
    with zipfile.ZipFile(MAC / "Install-SeriousBooks.zip") as z:
        info = z.getinfo("Install-SeriousBooks.command")
        lf = lambda b: b.replace(b"\r\n", b"\n")  # noqa: E731  (a Windows checkout may add CRs)
        assert lf(z.read(info)) == lf(cmd.read_bytes()), "run python install/mac/make_zip.py after editing the .command"
        assert (info.external_attr >> 16) & 0o111, "the zipped .command must keep its execute bit"
    assert "Update SeriousBooks Toolkit.command" in (UNIX / "install.sh").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="needs bash")
def test_mac_command_runs_the_installer_next_to_it(tmp_path):
    shutil.copy(MAC / "Install-SeriousBooks.command", tmp_path / "Install-SeriousBooks.command")
    (tmp_path / "install.sh").write_text("#!/bin/bash\necho STUB-INSTALLER-RAN\n", encoding="utf-8")
    r = subprocess.run(["bash", str(tmp_path / "Install-SeriousBooks.command")], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, env={**os.environ, "HOME": str(tmp_path), "TERM": "dumb"}, timeout=30)
    assert r.returncode == 0 and "STUB-INSTALLER-RAN" in r.stdout


def test_shellcheck_mac_command_if_available():
    exe = shutil.which("shellcheck")
    if not exe:
        pytest.skip("shellcheck is not installed")
    r = subprocess.run([exe, str(MAC / "Install-SeriousBooks.command")], check=False, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
