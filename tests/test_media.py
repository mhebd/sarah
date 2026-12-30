import pytest

from sarah.media import control
from sarah.outcome import Outcome

NOTHING = Outcome(False, "Nothing is playing")
FAILED = Outcome(False, "I couldn't control the player")


class Players:
    """The session bus with some players on it: name to PlaybackStatus."""

    def __init__(self, players=None, broken=(), **named):
        self.players = {f"org.mpris.MediaPlayer2.{n}": s for n, s in (players or named).items()}
        self.broken, self.sent, self.read = broken, [], set()

    def __call__(self, name, path, interface, method, signature="()", args=(), **kwargs):
        if method == "ListNames":
            return (["org.freedesktop.DBus", ":1.5", "org.mpris.Other", *self.players],)
        short = name.rsplit(".", 1)[1]
        assert path == "/org/mpris/MediaPlayer2"
        if method == "Get":
            self.read.add(args[1])
            if short in self.broken:
                raise OSError("no answer")
            return (self.players[name],)
        assert interface == "org.mpris.MediaPlayer2.Player"
        self.sent.append((short, method))
        if method == "Pause" and short in self.broken:
            raise OSError("no answer")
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


def test_only_the_playback_status_is_ever_read():
    bus = Players(a="Playing")

    for option in ("play", "pause", "next", "previous"):
        control(option, call=bus)

    assert bus.read == {"PlaybackStatus"}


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
