import subprocess
from types import SimpleNamespace

import pytest

from sarah.outcome import Outcome
from sarah.sound import change

SINK = "@DEFAULT_AUDIO_SINK@"
FAILED = Outcome(False, "I couldn't change the volume")


class Wpctl:
    def __init__(self, volume="0.70", code=0):
        self.volume, self.code, self.calls = volume, code, []

    def __call__(self, argv, **kwargs):
        assert kwargs["timeout"] and not kwargs.get("shell")
        self.calls.append(argv)
        out = f"Volume: {self.volume}\n" if argv[1] == "get-volume" else ""
        return SimpleNamespace(returncode=self.code, stdout=out)

    @property
    def changes(self):
        return [argv[1:] for argv in self.calls if argv[1] != "get-volume"]


@pytest.mark.parametrize(
    "option, before, after",
    [("up", "0.70", 80), ("down", "0.70", 60), ("up", "0.95", 100), ("up", "1.00", 100),
     ("down", "0.05", 0), ("up", "0.00", 10), ("down", "1.40", 130), ("down", "1.05", 95), ("up", "0,70", 80),
     ("down", "0.70 [MUTED]", 60)],
)
def test_steps_of_ten_within_0_and_100(option, before, after):
    wpctl = Wpctl(before)

    assert change(option, None, run=wpctl) == Outcome(True, f"Volume {after} percent")
    assert wpctl.changes[-1] == ["set-volume", SINK, f"{after}%"]
    assert all(argv[0] == "wpctl" for argv in wpctl.calls)


def test_up_also_unmutes_but_down_does_not():
    up, down = Wpctl("0.50 [MUTED]"), Wpctl("0.50 [MUTED]")

    change("up", None, run=up)
    change("down", None, run=down)

    assert ["set-mute", SINK, "0"] in up.changes
    assert all(argv[0] != "set-mute" for argv in down.changes)


@pytest.mark.parametrize("amount, set_to", [(50, 50), (0, 0), (250, 100), (-3, 0)])
def test_a_number_sets_the_volume_and_unmutes(amount, set_to):
    wpctl = Wpctl()

    assert change("", amount, run=wpctl) == Outcome(True, f"Volume {set_to} percent")
    assert wpctl.changes == [["set-mute", SINK, "0"], ["set-volume", SINK, f"{set_to}%"]]


@pytest.mark.parametrize("option, flag, reply", [("mute", "1", "Muted"), ("unmute", "0", "Unmuted")])
def test_mute_and_unmute(option, flag, reply):
    wpctl = Wpctl()

    assert change(option, None, run=wpctl) == Outcome(True, reply)
    assert wpctl.calls == [["wpctl", "set-mute", SINK, flag]]


@pytest.mark.parametrize("option, amount", [("louder", None), ("", None), ("", "50"), ("", True)])
def test_anything_else_runs_nothing(option, amount):
    wpctl = Wpctl()

    assert change(option, amount, run=wpctl) == FAILED
    assert wpctl.calls == []


@pytest.mark.parametrize("option", ["up", "mute"])
def test_wpctl_that_fails_is_a_reply(option):
    assert change(option, None, run=Wpctl(code=1)) == FAILED


@pytest.mark.parametrize("error", [OSError("no wpctl"), subprocess.TimeoutExpired("wpctl", 5)])
def test_wpctl_that_cannot_run_is_a_reply(error):
    def run(argv, **kwargs):
        raise error

    assert change("up", None, run=run) == FAILED


def test_an_answer_that_cannot_be_read_changes_nothing():
    wpctl = Wpctl("loud")

    assert change("up", None, run=wpctl) == FAILED
    assert wpctl.changes == []


@pytest.mark.parametrize("before, said", [("1.40", 140), ("1.50 [MUTED]", 150), ("1.01", 101)])
def test_up_never_makes_a_volume_over_100_quieter(before, said):
    wpctl = Wpctl(before)

    assert change("up", None, run=wpctl) == Outcome(True, f"Volume {said} percent")
    assert wpctl.changes == [["set-mute", SINK, "0"]]  # unmuted, and left as loud as it was
