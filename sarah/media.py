"""Play, pause and skip in the music and video players, over MPRIS.

Only the playback status is read, never what is playing.
"""

from sarah.outcome import Outcome, dbus_call

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
TIMEOUT_MS = 1000  # one stuck player must not keep SARAH waiting
# option: the MPRIS method and what to say
ACTIONS = {
    "play": ("Play", "Playing"),
    "pause": ("Pause", "Paused"),
    "next": ("Next", "Next track"),
    "previous": ("Previous", "Previous track"),
}
FAILED = Outcome(False, "I couldn't control the player")
NOTHING = Outcome(False, "Nothing is playing")


def _players(call) -> list[tuple[str, str]]:
    """The players and their playback status; one that does not answer is left out."""
    names = call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0]
    players = []
    for name in sorted(n for n in names if n.startswith(PREFIX)):
        try:
            status = call(
                name, PATH, "org.freedesktop.DBus.Properties", "Get", "(ss)", (PLAYER, "PlaybackStatus"),
                timeout_ms=TIMEOUT_MS,
            )[0]
        except Exception:
            continue
        players.append((name, status))
    return players


def control(option: str, call=dbus_call) -> Outcome:
    """`option` is play, pause, next or previous."""
    try:
        method, reply = ACTIONS[option]
        players = _players(call)
        playing = [name for name, status in players if status == "Playing"]
        if option == "pause":
            chosen = playing
        else:
            chosen = (playing or [name for name, status in players if status == "Paused"])[:1]
        if not chosen:
            return NOTHING
        done = 0
        for name in chosen:
            try:
                call(name, PATH, PLAYER, method, timeout_ms=TIMEOUT_MS)
                done += 1
            except Exception:
                pass
        return Outcome(True, reply) if done else FAILED
    except Exception:  # an unknown option, or no session bus
        return FAILED
