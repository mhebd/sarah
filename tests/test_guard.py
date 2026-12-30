"""The guard in conftest.py: what a forgotten fake would reach is refused."""

import os
import socket
from pathlib import Path

import pytest

from conftest import RealDesktop
from sarah import battery, desktop, facts, media, notes, radios, reminders, sound
from sarah.feedback import Feedback
from sarah.folders import Folder, open_folder
from sarah.outcome import open_uri
from sarah.timers import default_path


@pytest.mark.parametrize(
    "reach",
    [
        lambda: sound.change("mute"),
        lambda: media.control("pause"),
        lambda: desktop.brightness("up"),
        lambda: desktop.dark_mode(True),
        lambda: desktop.do_not_disturb(True),
        lambda: radios.wifi(True),
        lambda: radios.bluetooth(True),
        lambda: desktop.screenshot(),
        lambda: desktop.lock(),
        lambda: facts.battery(),
        lambda: battery.BatteryWarning().due(),
        lambda: open_folder(Folder("Home", str(Path.home()))),
        lambda: Feedback(True).chime(),
        lambda: Feedback(False).notify("hello"),
        lambda: open_uri("https://example.com"),
        lambda: notes.Notes().open() if (notes.Notes().add("x"), True) else None,
    ],
)
def test_the_real_desktop_is_out_of_reach(reach):
    with pytest.raises(RealDesktop):
        reach()


def test_so_are_the_network_and_the_real_runtime_folder():
    with socket.socket() as connection, pytest.raises(RealDesktop):
        connection.connect(("192.0.2.1", 80))
    assert default_path().parent != Path(f"/run/user/{os.getuid()}")


def test_the_users_own_files_are_out_of_reach(tmp_path_factory):
    for path in (Path.home(), notes.Notes().path, reminders.default_path()):
        assert path.is_relative_to(tmp_path_factory.getbasetemp())
