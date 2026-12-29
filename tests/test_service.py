import os
import subprocess
from pathlib import Path

import pytest

import sarah.__main__ as cli
from sarah.service import (
    ServiceError,
    Status,
    install,
    install_menu_entry,
    listening_lock,
    ready_marker,
    render_menu_entry,
    render_unit,
    restart,
    set_at_login,
    set_listening,
    status,
)

PROJECT = Path("/home/u/My App & Hub")
PYTHON = PROJECT / ".venv/bin/python"


def unit_lines():
    return render_unit(PROJECT, PYTHON).splitlines()


def test_unit_handles_a_path_with_spaces():
    lines = unit_lines()
    assert 'ExecStart="/home/u/My App & Hub/.venv/bin/python" -m sarah' in lines
    assert "WorkingDirectory=/home/u/My App & Hub" in lines  # systemd wants no quotes here


def test_unit_settings():
    lines = unit_lines()
    for line in (
        "KillMode=process",  # apps SARAH opened survive a restart
        "Restart=on-failure",
        "RestartSec=5",
        "StartLimitIntervalSec=300",  # give up rather than pop up for ever
        "StartLimitBurst=5",
        "After=graphical-session.target",
        "PartOf=graphical-session.target",
        "WantedBy=graphical-session.target",
    ):
        assert line in lines, line


def test_unit_sets_no_environment_that_opened_apps_would_inherit():
    assert not any(line.startswith("Environment") for line in unit_lines())


def test_percent_signs_are_escaped():
    unit = render_unit(Path("/srv/100%"), Path("/srv/100%/python"))
    assert 'ExecStart="/srv/100%%/python" -m sarah' in unit
    assert "WorkingDirectory=/srv/100%%" in unit


def test_install_writes_the_unit(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = install()
    assert path == tmp_path / "systemd/user/sarah.service"
    assert "-m sarah" in path.read_text()


class Systemctl:
    """A fake `subprocess.run`: records the systemctl arguments."""

    def __init__(self, show="", failing=()):
        self.calls, self._show, self._failing = [], show, failing

    def __call__(self, argv, **kwargs):
        assert argv[:2] == ["systemctl", "--user"] and "shell" not in kwargs
        self.calls.append(argv[2:])
        code = 1 if argv[2] in self._failing else 0
        return subprocess.CompletedProcess(argv, code, self._show, "Unit is masked.\n" if code else "")


def show(load="loaded", active="active", file_state="enabled", pid="42"):
    return f"LoadState={load}\nActiveState={active}\nUnitFileState={file_state}\nMainPID={pid}\n"


@pytest.mark.parametrize(
    "output,expected",
    [
        (show(), Status(True, True, True, False, False)),
        (show(active="inactive", file_state="disabled", pid="0"), Status(True, False, False, False, False)),
        (show(active="failed", pid="0"), Status(True, False, True, True, False)),
        (show(active="activating", pid="0"), Status(True, True, True, False, False)),
        (show(load="not-found", active="inactive", file_state="", pid="0"), Status(False, False, False, False, False)),
    ],
)
def test_status_reads_one_systemctl_show(tmp_path, output, expected):
    run = Systemctl(output)
    assert status(run, tmp_path / "ready") == expected
    assert [call[0] for call in run.calls] == ["show"]


def test_ready_only_when_the_marker_holds_the_main_pid(tmp_path):
    marker = tmp_path / "sarah.ready"
    with ready_marker(marker):
        assert marker.read_text() == str(os.getpid())
        assert status(Systemctl(show(pid=str(os.getpid()))), marker).ready
        assert not status(Systemctl(show(pid="1")), marker).ready
    assert not marker.exists()
    assert not status(Systemctl(show(pid=str(os.getpid()))), marker).ready


def test_restart_clears_the_start_limit_first():
    run = Systemctl(failing=("reset-failed",))  # its failure does not matter
    restart(run)
    # try-restart: if SARAH was switched off meanwhile, she stays off
    assert run.calls == [["reset-failed", "sarah"], ["try-restart", "sarah"]]


@pytest.mark.parametrize(
    "action,unit_calls",
    [
        (lambda run: set_listening(True, run), [["daemon-reload"], ["reset-failed", "sarah"], ["start", "sarah"]]),
        (lambda run: set_at_login(True, run), [["daemon-reload"], ["enable", "sarah"]]),
    ],
)
def test_turning_on_writes_the_unit_when_missing(monkeypatch, tmp_path, action, unit_calls):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    run = Systemctl()
    action(run)
    assert run.calls == unit_calls
    assert (tmp_path / "systemd/user/sarah.service").exists()
    run.calls.clear()
    action(run)
    assert run.calls == unit_calls[1:]  # already written


def test_turning_off():
    run = Systemctl()
    set_listening(False, run)
    set_at_login(False, run)
    assert run.calls == [["stop", "sarah"], ["disable", "sarah"]]


def test_systemctl_failure_raises_with_its_message():
    with pytest.raises(ServiceError, match="masked"):
        set_listening(False, Systemctl(failing=("stop",)))


def test_missing_systemctl_is_a_service_error():
    def run(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    with pytest.raises(ServiceError):
        status(run)


def test_only_one_holder_of_the_listening_lock(tmp_path):
    with listening_lock(tmp_path / "l") as first:
        with listening_lock(tmp_path / "l") as second:
            assert (first, second) == (True, False)
    with listening_lock(tmp_path / "l") as again:
        assert again


def test_menu_entry_uses_the_tray_icon():
    from sarah.tray_icon import ICONS

    project = Path(__file__).resolve().parent.parent
    line = next(l for l in render_menu_entry(project, PYTHON).splitlines() if l.startswith("Icon="))
    icon = Path(line.removeprefix("Icon="))
    assert icon.parent == ICONS and icon.is_file()


def test_menu_entry_quotes_a_path_with_spaces():
    lines = render_menu_entry(PROJECT, PYTHON).splitlines()
    assert 'Exec="/home/u/My App & Hub/.venv/bin/python" -m sarah settings' in lines
    assert "Path=/home/u/My App & Hub" in lines and "Name=SARAH Settings" in lines


def test_menu_entry_escapes_reserved_characters():
    entry = render_menu_entry(Path("/s/a$b"), Path("/s/a$b/100%/python"))
    assert 'Exec="/s/a\\\\$b/100%%/python" -m sarah settings' in entry


def test_install_service_also_writes_the_menu_entry(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert cli.main(["install-service"]) == 0
    entry = tmp_path / "data/applications/org.sarah.Settings.desktop"
    assert "-m sarah settings" in entry.read_text()
    out = capsys.readouterr().out
    assert str(entry) in out and "windows cannot be moved" in out  # the fake desktop has no GNOME Shell
    assert (tmp_path / "data/gnome-shell/extensions/sarah-windows@mhebd.github.io/extension.js").is_file()
