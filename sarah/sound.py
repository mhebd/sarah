"""Volume and mute of the default output, with PipeWire's `wpctl`."""

import re
import subprocess

from sarah.outcome import Outcome

SINK = "@DEFAULT_AUDIO_SINK@"
STEP = 10
TIMEOUT_S = 5


def change(option: str, amount: int | None = None, run=subprocess.run) -> Outcome:
    """`option` is up, down, mute or unmute. An `amount` in percent sets the volume instead."""

    def wpctl(*args: str) -> str:
        result = run(["wpctl", *args], capture_output=True, text=True, timeout=TIMEOUT_S)
        if result.returncode != 0:
            raise OSError(f"wpctl {args[0]} failed")
        return result.stdout

    try:
        if amount is None and option in ("mute", "unmute"):
            wpctl("set-mute", SINK, "1" if option == "mute" else "0")
            return Outcome(True, "Muted" if option == "mute" else "Unmuted")
        if amount is None:
            step = {"up": STEP, "down": -STEP}[option]
            # the decimal mark follows the locale
            now = re.search(r"Volume: (\d+(?:[.,]\d+)?)", wpctl("get-volume", SINK))
            present = round(float(now[1].replace(",", ".")) * 100)  # GNOME can allow up to 150
            # "up" stops at 100, but must not bring down a volume that is already higher
            level = max(present, min(100, present + step)) if option == "up" else max(0, present + step)
        elif type(amount) is int:
            level = max(0, min(100, amount))
        else:
            raise ValueError("not a number")
        if amount is not None or option == "up":
            wpctl("set-mute", SINK, "0")
        if not (amount is None and option == "up" and level > 100):  # over 100 already: leave it
            wpctl("set-volume", SINK, f"{level}%")
        return Outcome(True, f"Volume {level} percent")
    except Exception:  # no wpctl, no output device, an answer that cannot be read
        return Outcome(False, "I couldn't change the volume")
