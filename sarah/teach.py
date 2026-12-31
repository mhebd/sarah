"""The "Teach" button on a "Heard: ..." popup.

`notify-send` stays until its popup is closed or the button pressed, so it is waited for beside
the listening, never in it. What was heard is in the arguments of the programs started here and
nowhere else: nothing is written or logged.
"""

import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from sarah.intent import MAX_TEACH

PROJECT = Path(__file__).resolve().parent.parent
LIMIT_S = 600
ANSWER_S = 60.0  # a question with a Yes button waits this long, and is good for as long: see assistant.py
# systemd stops only SARAH's main process: the kernel ends the waiting popup with her
WITH_SARAH = ["setpriv", "--pdeathsig=INT", "--"]
QUIET = {"stdin": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


def settings_argv(heard: str) -> list[str]:
    """SARAH Settings, by the same Python and from the same folder as SARAH herself."""
    return [sys.executable, "-m", "sarah", "settings", f"--teach={heard[:MAX_TEACH]}"]


def _end(process) -> None:
    """End a waiting `notify-send`. Interrupted, it takes its popup away, so no dead button stays."""
    process.send_signal(signal.SIGINT)  # nothing happens if it has ended
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()


class TeachButton:
    """At most one popup with a live button."""

    def __init__(self, spawn=None, limit_s: float = LIMIT_S):
        # looked up now, not when this module is read, so that the tests' guard is obeyed
        self._spawn, self._limit = spawn or subprocess.Popen, limit_s
        self._waiting = None
        self._asks = False  # whether the waiting popup has a Yes button

    def show(
        self, popup: list[str], heard: str, without: Callable[[], None], yes: Callable[[], None] | None = None,
    ) -> None:
        """Start `popup`, a `notify-send` with the button. `without` shows it plain if that fails.

        With `yes`, a second button: it is called from the waiting thread when pressed.
        """
        self.close()
        try:
            # from the calling thread: the popup ends with the thread that started it
            process = self._spawn([*WITH_SARAH, *popup], stdout=subprocess.PIPE, text=True, **QUIET)
        except (OSError, ValueError):
            without()
            return
        self._waiting, self._asks = process, yes is not None
        threading.Thread(target=self._wait, args=(process, heard, without, yes), name="teach", daemon=True).start()

    def close(self) -> None:
        """End the waiting popup, if there is one."""
        process, self._waiting, self._asks = self._waiting, None, False
        if process is not None:
            _end(process)

    def close_question(self) -> None:
        """End the waiting popup if it is a question, whose answer is now out of date. A plain one stays."""
        if self._asks:
            self.close()

    def _wait(self, process, heard: str, without: Callable[[], None], yes: Callable[[], None] | None) -> None:
        try:
            answer, _ = process.communicate(timeout=self._limit if yes is None else ANSWER_S)
        except subprocess.TimeoutExpired:
            _end(process)
            process.communicate()
            return
        except (OSError, ValueError):  # a reply that cannot be read must not stop SARAH
            process.kill()
            return
        if process.returncode > 0:
            without()  # an older notify-send has no buttons
        elif answer.strip() == "yes" and yes is not None:
            yes()
        elif answer.strip() == "teach":
            self._open(heard)

    def _open(self, heard: str) -> None:
        try:
            # its own session, so that Ctrl+C on SARAH leaves the window open
            window = self._spawn(
                settings_argv(heard), cwd=PROJECT, stdout=subprocess.DEVNULL, start_new_session=True, **QUIET
            )
        except (OSError, ValueError):
            return
        window.wait()  # or it would stay behind as a zombie
