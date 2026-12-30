"""Play, pause and skip in the music and video players, over MPRIS.

Only whether a player is playing and whether it can skip are read, never what is playing.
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
NO_SKIP = Outcome(False, "This player can't skip")
CAN = {"next": "CanGoNext", "previous": "CanGoPrevious"}
PAUSED: list[str] = []  # the players SARAH paused last, so that "resume" starts those


def _property(call, name: str, prop: str):
    return call(name, PATH, "org.freedesktop.DBus.Properties", "Get", "(ss)", (PLAYER, prop), timeout_ms=TIMEOUT_MS)[0]


def _players(call) -> list[tuple[str, str]]:
    """The players and their playback status; one that does not answer is left out."""
    names = call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0]
    players = []
    for name in sorted(n for n in names if n.startswith(PREFIX)):
        try:
            status = _property(call, name, "PlaybackStatus")
        except Exception:
            continue
        players.append((name, status))
    return players


def _can_skip(call, name: str, option: str) -> bool:
    try:
        return _property(call, name, CAN[option]) is not False
    except Exception:  # a player that does not say is taken to be able to
        return True


def control(option: str, call=dbus_call) -> Outcome:
    """`option` is play, pause, next or previous."""
    try:
        method, reply = ACTIONS[option]
        players = _players(call)
        playing = [name for name, status in players if status == "Playing"]
        paused = [name for name, status in players if status == "Paused"]
        ours = [name for name in paused if name in PAUSED]
        if option == "pause":
            chosen = playing
        elif playing:
            chosen = playing[:1]
        elif option == "play" and ours:
            chosen = ours
        else:
            chosen = (ours or paused)[:1]
        if not chosen:
            return NOTHING
        if option in CAN and not _can_skip(call, chosen[0], option):
            return NO_SKIP
        done = []
        for name in chosen:
            try:
                call(name, PATH, PLAYER, method, timeout_ms=TIMEOUT_MS)
                done.append(name)
            except Exception:
                pass
        if option == "pause" and done:
            PAUSED[:] = done
        return Outcome(True, reply) if done else FAILED
    except Exception:  # an unknown option, or no session bus
        return FAILED
