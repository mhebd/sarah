"""The systemd user service that starts SARAH at login, and SARAH's menu entry."""

import fcntl
import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sarah.apps import SETTINGS_APP

RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache")
LOCK_PATH = RUNTIME_DIR / "sarah.lock"  # held by whoever is using the microphone
READY_PATH = RUNTIME_DIR / "sarah.ready"  # holds the PID once SARAH is listening

UNIT = """\
[Unit]
Description=SARAH voice assistant
After=graphical-session.target
PartOf=graphical-session.target
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
ExecStart="{python}" -m sarah
WorkingDirectory={project}
KillMode=process
Restart=on-failure
RestartSec=5

[Install]
WantedBy=graphical-session.target
"""


def render_unit(project_dir: Path, python: Path) -> str:
    def escape(path: Path) -> str:
        return str(path).replace("%", "%%")

    return UNIT.format(python=escape(python).replace("$", "$$"), project=escape(project_dir))


def _project() -> tuple[Path, Path]:
    project = Path(__file__).resolve().parent.parent
    # not resolved: following the venv's python link would lose its packages
    return project, project / ".venv/bin/python"


def _unit_path() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "systemd/user/sarah.service"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def install() -> Path:
    """Write the unit file. Enabling it is left to `systemctl`."""
    return _write(_unit_path(), render_unit(*_project()))


MENU_ENTRY = """\
[Desktop Entry]
Type=Application
Name={name}
Comment=Settings for the SARAH voice assistant
Exec="{python}" -m sarah settings
Path={project}
Icon={icon}
Terminal=false
Categories=Settings;
StartupWMClass=org.sarah.Settings
"""


def render_menu_entry(project_dir: Path, python: Path) -> str:
    quoted = str(python)
    for char in '\\"`$':  # reserved inside a quoted argument; the backslash first
        quoted = quoted.replace(char, "\\" + char)
    # then every backslash is doubled again, as in any desktop-entry value
    quoted = quoted.replace("\\", "\\\\").replace("%", "%%")
    directory = str(project_dir).replace("\\", "\\\\")
    icon = f"{directory}/sarah/icons/sarah-tray-symbolic.svg"  # the same as in the tray
    return MENU_ENTRY.format(name=SETTINGS_APP.name, python=quoted, project=directory, icon=icon)


def install_menu_entry() -> Path:
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return _write(data / "applications" / SETTINGS_APP.id, render_menu_entry(*_project()))


class ServiceError(Exception):
    """systemctl could not do what was asked."""


@dataclass(frozen=True)
class Status:
    installed: bool
    running: bool
    at_login: bool
    failed: bool
    ready: bool  # listening, not still loading


def _systemctl(run, *args: str) -> subprocess.CompletedProcess:
    try:
        return run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ServiceError(str(error)) from error


def _must(run, *args: str) -> str:
    result = _systemctl(run, *args)
    if result.returncode:
        raise ServiceError(result.stderr.strip() or f"systemctl {args[0]} failed")
    return result.stdout


def status(run=subprocess.run, ready_path: Path = READY_PATH) -> Status:
    out = _must(run, "show", "sarah", "--property=LoadState,ActiveState,UnitFileState,MainPID")
    values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    state, pid = values.get("ActiveState"), values.get("MainPID", "0")
    running = state in ("active", "activating", "reloading")
    try:
        ready = running and pid != "0" and ready_path.read_text() == pid
    except OSError:
        ready = False
    return Status(
        installed=values.get("LoadState") != "not-found",
        running=running,
        at_login=values.get("UnitFileState") == "enabled",
        failed=state == "failed",
        ready=ready,
    )


def _ensure_installed(run) -> None:
    if not _unit_path().exists():
        install()
        _must(run, "daemon-reload")


def _clear_start_limit(run) -> None:
    # systemd refuses a sixth start within five minutes; a deliberate one must not count
    _systemctl(run, "reset-failed", "sarah")


def restart(run=subprocess.run) -> None:
    _clear_start_limit(run)
    # try-restart: if SARAH was switched off meanwhile, she stays off
    _must(run, "try-restart", "sarah")


def set_listening(on: bool, run=subprocess.run) -> None:
    if on:
        _ensure_installed(run)
        _clear_start_limit(run)
    _must(run, "start" if on else "stop", "sarah")


def set_at_login(on: bool, run=subprocess.run) -> None:
    if on:
        _ensure_installed(run)
    _must(run, "enable" if on else "disable", "sarah")


@contextmanager
def listening_lock(path: Path) -> Iterator[bool]:
    """False if someone else is already listening."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


@contextmanager
def ready_marker(path: Path = READY_PATH) -> Iterator[None]:
    """Says that SARAH is listening, for the settings window."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
