import socket
import subprocess
from pathlib import Path

import pytest

import sarah.__main__ as cli

# programs that would change this computer, or be seen or heard on it
REAL_PROGRAMS = {"wpctl", "canberra-gtk-play", "notify-send", "spd-say", "gtk-launch", "gio", "systemctl", "gnome-extensions", "gsettings", "setpriv"}


class RealDesktop(BaseException):
    """Not an Exception, so that no "except Exception" in SARAH can hide it."""


@pytest.fixture(autouse=True)
def nothing_real(monkeypatch, tmp_path, tmp_path_factory):
    """No test may touch the real desktop, the real runtime folder, home folder or the network."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    home = tmp_path_factory.mktemp("home")  # outside tmp_path, which some tests list
    monkeypatch.setenv("HOME", str(home))
    (home / "Documents").mkdir()
    # GLib remembers the real Documents folder, so HOME alone would not move it
    monkeypatch.setattr("sarah.notes.documents_folder", lambda: home / "Documents")

    class Popen(subprocess.Popen):
        def __init__(self, args, *rest, **options):
            program = args.split()[0] if isinstance(args, str) else str(args[0])
            if Path(program).name in REAL_PROGRAMS:
                raise RealDesktop(f"a test tried to run {program}")
            if not isinstance(args, str) and list(args[1:4]) == ["-m", "sarah", "settings"]:
                raise RealDesktop("a test tried to open the settings window")
            super().__init__(args, *rest, **options)

    monkeypatch.setattr(subprocess, "Popen", Popen)

    def connect(self, address, real=socket.socket.connect):
        if self.family != socket.AF_UNIX:
            raise RealDesktop("a test tried to use the network")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    try:
        from gi.repository import Gio
    except ImportError:
        return

    def refuse(*args, **options):
        raise RealDesktop("a test tried to reach the desktop")

    monkeypatch.setattr(Gio, "bus_get_sync", refuse)
    monkeypatch.setattr(Gio.Settings, "new", refuse)
    monkeypatch.setattr(Gio.AppInfo, "launch_default_for_uri", refuse)


@pytest.fixture(autouse=True)
def own_settings_are_never_read(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "USER_CONFIG_PATH", tmp_path / "user" / "config.toml", raising=False)


@pytest.fixture(autouse=True)
def no_real_shell_settings(monkeypatch, tmp_path):
    """No test may change which GNOME extensions are switched on, or depend on an installed SARAH."""
    monkeypatch.setattr("sarah.extension.SYSTEM_DIR", tmp_path / "system-extensions")
    monkeypatch.setattr("sarah.extension._shell_settings", lambda: None)
