import io
import os
import sys
import time

from sarah.tray import Tray


class Child:
    """A stand-in tray process: the test writes what it would report."""

    def __init__(self, argv, **kwargs):
        self.argv, self.kwargs, self.waited = argv, kwargs, False
        read, write = os.pipe()
        self.stdout, self.report = os.fdopen(read), os.fdopen(write, "w")
        self.stdin = io.StringIO()

    def say(self, line):
        self.report.write(line + "\n")
        self.report.flush()

    def wait(self, timeout=None):
        self.waited = True


def until(condition):
    deadline = time.time() + 2
    while not condition() and time.time() < deadline:
        time.sleep(0.005)
    return condition()


def started():
    children = []
    tray = Tray(spawn=lambda *a, **k: children.append(Child(*a, **k)) or children[0])
    tray.start()
    return tray, children[0]


def test_starts_the_tray_program_from_the_project_folder():
    tray, child = started()
    assert child.argv == [sys.executable, "-m", "sarah", "tray"]
    assert os.path.isfile(os.path.join(child.kwargs["cwd"], "config.toml"))
    assert "shell" not in child.kwargs
    assert (tray.shown, tray.off) == (False, False)


def test_follows_whether_the_icon_is_showing():
    tray, child = started()
    child.say("shown")
    assert tray.wait_shown(2) and tray.shown
    child.say("hidden")
    assert until(lambda: not tray.shown)


def test_turn_off_from_the_menu():
    tray, child = started()
    child.say("off")
    assert until(lambda: tray.off)


def test_a_tray_that_dies_is_no_longer_showing():
    tray, child = started()
    child.say("shown")
    assert tray.wait_shown(2)
    child.report.close()
    assert until(lambda: not tray.shown)


def test_close_ends_the_tray_program():
    tray, child = started()
    tray.close()
    assert child.stdin.closed and child.waited


def test_a_tray_that_cannot_start_is_not_fatal():
    def spawn(*args, **kwargs):
        raise OSError("no python")

    tray = Tray(spawn=spawn)
    tray.start()
    assert not tray.wait_shown(0) and not tray.shown
    tray.close()
