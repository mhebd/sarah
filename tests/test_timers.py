import json
import stat

import pytest

from sarah import timers
from sarah.outcome import Outcome
from sarah.timers import Timers

NONE = Outcome(False, "There is no timer")


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "run" / "sarah-timers.json"


@pytest.mark.parametrize(
    "seconds, said",
    [(1, "1 second"), (90, "1 minute 30 seconds"), (600, "10 minutes"), (1800, "30 minutes"),
     (3600, "1 hour"), (5400, "1 hour 30 minutes"), (7201, "2 hours 1 second"), (86400, "24 hours")],
)
def test_start_says_how_long(path, clock, seconds, said):
    assert Timers(path, clock).start(seconds) == Outcome(True, f"Timer set for {said}")


@pytest.mark.parametrize("seconds", [0, -5, 86401, None, 1.5, True])
def test_a_time_outside_1_second_to_24_hours_is_refused(path, clock, seconds):
    subject = Timers(path, clock)

    assert subject.start(seconds) == Outcome(False, "A timer can be from 1 second to 24 hours")
    assert subject.left() == NONE


def test_a_timer_is_announced_once_when_it_ends(path, clock):
    subject = Timers(path, clock)
    subject.start(600)

    clock.now += 599
    assert subject.due() == []
    clock.now += 1
    assert subject.due() == ["Your 10 minute timer is done"]
    assert subject.due() == []
    assert Timers(path, clock).due() == []


def test_several_at_once(path, clock):
    subject = Timers(path, clock)
    subject.start(5400)
    subject.start(90)

    assert subject.left() == Outcome(True, "1 minute 30 seconds left")
    clock.now += 6000
    assert subject.due() == ["Your 1 minute 30 second timer is done", "Your 1 hour 30 minute timer is done"]


def test_left_rounds_up(path, clock):
    subject = Timers(path, clock)
    subject.start(300)

    clock.now += 40.5

    assert subject.left() == Outcome(True, "4 minutes 20 seconds left")


def test_no_time_left_for_one_that_has_ended(path, clock):
    subject = Timers(path, clock)
    subject.start(10)
    clock.now += 10

    assert subject.left() == NONE


def test_cancel(path, clock):
    subject = Timers(path, clock)

    assert subject.cancel() == NONE
    subject.start(10)
    assert subject.cancel() == Outcome(True, "The timer is cancelled")
    subject.start(10)
    subject.start(20)
    assert subject.cancel() == Outcome(True, "All timers are cancelled")
    clock.now += 100
    assert subject.due() == []
    assert Timers(path, clock).due() == []


def test_timers_outlive_a_restart_and_one_that_ended_meanwhile_is_announced(path, clock):
    Timers(path, clock).start(60)
    Timers(path, clock).start(600)

    clock.now += 120
    again = Timers(path, clock)

    assert again.due() == ["Your 1 minute timer is done"]
    assert again.left() == Outcome(True, "8 minutes left")


def test_the_file_is_private_and_written_in_one_go(path, clock):
    Timers(path, clock).start(60)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in path.parent.iterdir()] == [path.name]
    assert json.loads(path.read_text()) == {"timers": [{"end": clock.now + 60, "seconds": 60}]}


@pytest.mark.parametrize(
    "content",
    [b"", b"not json", b"\xff\xfe", b"[]", b"null", b'{"timers": 5}', b'{"timers": [1, "x", {}]}',
     b'{"timers": [{"end": "soon", "seconds": 60}]}', b'{"timers": [{"end": 5, "seconds": 0}]}',
     b'{"timers": [{"end": NaN, "seconds": 60}]}', b'{"timers": [{"end": 1e999, "seconds": 60}]}',
     b'{"timers": [{"end": 5, "seconds": true}]}', b"[" * 50000],
)
def test_a_damaged_file_does_not_stop_sarah(path, clock, content):
    path.parent.mkdir()
    path.write_bytes(content)

    subject = Timers(path, clock)

    assert subject.due() == []
    assert subject.left() == NONE
    assert subject.start(60).ok


def test_good_timers_are_kept_beside_damaged_ones(path, clock):
    path.parent.mkdir()
    path.write_text(json.dumps({"timers": [{"end": "x"}, {"end": clock.now + 30, "seconds": 60}]}))

    assert Timers(path, clock).left() == Outcome(True, "30 seconds left")


def test_a_file_that_cannot_be_written_or_read_still_times(tmp_path, clock):
    blocker = tmp_path / "file"
    blocker.write_text("")
    subject = Timers(blocker / "timers.json", clock)

    assert subject.start(60).ok
    clock.now += 60
    assert subject.due() == ["Your 1 minute timer is done"]
    assert subject.due() == []


def test_checking_does_not_touch_the_disk_while_nothing_is_due(path, clock, monkeypatch):
    subject = Timers(path, clock)
    subject.start(60)
    monkeypatch.setattr(timers, "atomic_write", lambda path: pytest.fail("written"))
    path.unlink()

    assert subject.due() == []


def test_kept_in_the_runtime_directory(monkeypatch, tmp_path, clock):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))

    Timers(clock=clock).start(60)

    assert (tmp_path / "sarah-timers.json").is_file()


def test_without_a_runtime_directory_nothing_is_written(monkeypatch, tmp_path, clock):
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    subject = Timers(clock=clock)

    assert subject.start(60).ok
    assert list(tmp_path.iterdir()) == []
