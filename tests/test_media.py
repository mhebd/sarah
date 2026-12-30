import pytest

from sarah import media
from sarah.media import control
from sarah.outcome import Outcome

NOTHING = Outcome(False, "Nothing is playing")
FAILED = Outcome(False, "I couldn't control the player")


@pytest.fixture(autouse=True)
def nothing_was_paused_before():
    media.PAUSED.clear()


class Players:
    """The session bus with some players on it: name to PlaybackStatus."""

    def __init__(self, players=None, broken=(), cannot=(), silent=(), **named):
        self.players = {f"org.mpris.MediaPlayer2.{n}": s for n, s in (players or named).items()}
        self.broken, self.sent, self.read = broken, [], set()
        self.cannot, self.silent = cannot, silent  # players that cannot skip, or do not say

    def __call__(self, name, path, interface, method, signature="()", args=(), **kwargs):
        if method == "ListNames":
            return (["org.freedesktop.DBus", ":1.5", "org.mpris.Other", *self.players],)
        short = name.rsplit(".", 1)[1]
        assert path == "/org/mpris/MediaPlayer2"
        if method == "Get":
            self.read.add(args[1])
            if short in self.broken:
                raise OSError("no answer")
            if args[1] == "PlaybackStatus":
                return (self.players[name],)
            if short in self.silent:
                raise OSError("no such property")
            return (short not in self.cannot,)
        assert interface == "org.mpris.MediaPlayer2.Player"
        self.sent.append((short, method))
        if method == "Pause" and short in self.broken:
            raise OSError("no answer")
        if method in ("Pause", "Play"):
            self.players[name] = "Paused" if method == "Pause" else "Playing"
        return ()


def test_pause_pauses_every_player_that_is_playing():
    bus = Players(a="Playing", b="Paused", c="Playing", d="Stopped")

    assert control("pause", call=bus) == Outcome(True, "Paused")
    assert bus.sent == [("a", "Pause"), ("c", "Pause")]


@pytest.mark.parametrize(
    "option, method, reply",
    [("play", "Play", "Playing"), ("next", "Next", "Next track"), ("previous", "Previous", "Previous track")],
)
def test_the_others_go_to_the_one_playing_else_a_paused_one(option, method, reply):
    playing = Players(a="Paused", b="Playing")
    paused = Players(a="Stopped", b="Paused", c="Paused")

    assert control(option, call=playing) == Outcome(True, reply)
    assert control(option, call=paused) == Outcome(True, reply)
    assert playing.sent == [("b", method)]
    assert paused.sent == [("b", method)]


@pytest.mark.parametrize("option", ["play", "pause", "next", "previous"])
def test_no_player_or_only_stopped_ones(option):
    stopped = Players(a="Stopped")

    assert control(option, call=Players()) == NOTHING
    assert control(option, call=stopped) == NOTHING
    assert stopped.sent == []


def test_pause_with_only_paused_players():
    assert control("pause", call=Players(a="Paused")) == NOTHING


def test_a_player_that_does_not_answer_is_passed_over():
    bus = Players(a="Playing", b="Playing", broken=("a",))

    assert control("pause", call=bus) == Outcome(True, "Paused")
    assert bus.sent == [("b", "Pause")]


def test_what_is_playing_is_never_read():
    bus = Players(a="Playing")

    for option in ("play", "pause", "next", "previous"):
        control(option, call=bus)

    assert bus.read == {"PlaybackStatus", "CanGoNext", "CanGoPrevious"}


def test_a_command_the_player_refuses():
    class Refuses(Players):
        def __call__(self, name, path, interface, method, *args, **kwargs):
            if method == "Next":
                raise OSError("refused")
            return super().__call__(name, path, interface, method, *args, **kwargs)

    assert control("next", call=Refuses(a="Playing")) == FAILED


def test_no_session_bus():
    def call(*args, **kwargs):
        raise OSError("no bus")

    assert control("play", call=call) == FAILED


def test_an_unknown_option_touches_nothing():
    bus = Players(a="Playing")

    assert control("Quit", call=bus) == FAILED
    assert bus.sent == []


def test_resume_starts_what_sarah_paused_not_another_paused_player():
    bus = Players(browser="Paused", spotify="Playing")

    control("pause", call=bus)
    assert control("play", call=bus) == Outcome(True, "Playing")

    assert bus.sent == [("spotify", "Pause"), ("spotify", "Play")]


def test_resume_starts_every_player_sarah_paused():
    bus = Players(a="Paused", b="Playing", c="Playing")

    control("pause", call=bus)
    control("pause", call=bus)  # nothing left playing: what was paused is still known
    control("play", call=bus)

    assert bus.sent == [("b", "Pause"), ("c", "Pause"), ("b", "Play"), ("c", "Play")]


@pytest.mark.parametrize("option, method", [("next", "Next"), ("previous", "Previous")])
def test_skipping_after_a_pause_takes_one_of_those_sarah_paused(option, method):
    bus = Players(a="Paused", b="Playing", c="Playing")

    control("pause", call=bus)
    control(option, call=bus)

    assert bus.sent[-1] == ("b", method) and len(bus.sent) == 3


def test_only_those_still_there_and_still_paused_are_resumed():
    bus = Players(a="Paused", b="Playing", c="Playing", d="Playing")
    control("pause", call=bus)
    del bus.players["org.mpris.MediaPlayer2.c"]  # closed
    bus.players["org.mpris.MediaPlayer2.d"] = "Stopped"
    bus.sent.clear()

    control("play", call=bus)

    assert bus.sent == [("b", "Play")]


def test_with_none_of_them_left_the_first_paused_one_is_started():
    bus = Players(a="Paused", b="Playing")
    control("pause", call=bus)
    del bus.players["org.mpris.MediaPlayer2.b"]
    bus.sent.clear()

    control("play", call=bus)

    assert bus.sent == [("a", "Play")]


def test_one_that_is_playing_comes_before_what_sarah_paused():
    bus = Players(a="Playing", b="Paused")
    control("pause", call=bus)
    bus.players["org.mpris.MediaPlayer2.b"] = "Playing"
    bus.sent.clear()

    control("play", call=bus)

    assert bus.sent == [("b", "Play")]


@pytest.mark.parametrize("option", ["next", "previous"])
@pytest.mark.parametrize("status", ["Playing", "Paused"])
def test_a_player_that_cannot_skip_is_said_so(option, status):
    bus = Players(a=status, cannot=("a",))

    assert control(option, call=bus) == Outcome(False, "This player can't skip")
    assert bus.sent == []


def test_a_player_that_does_not_say_whether_it_can_skip_is_taken_to():
    bus = Players(a="Playing", silent=("a",))

    assert control("next", call=bus) == Outcome(True, "Next track")
    assert bus.sent == [("a", "Next")]
