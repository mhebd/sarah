"""How full the disk and the memory are, read from the kernel; no program is started."""

import shutil
from pathlib import Path

from sarah import facts
from sarah.outcome import Outcome

GIGABYTE = 10**9  # of a disk, as Files counts
NEARLY_FULL = 0.1  # of the disk still free
MEMINFO = Path("/proc/meminfo")
NO_DISK = Outcome(False, "I couldn't read the disk")
NO_MEMORY = Outcome(False, "I couldn't read the memory")


def _size(gigabytes: float) -> str:
    """Whole from 10 up, one decimal below."""
    return f"{gigabytes:.1f}" if round(gigabytes, 1) < 10 else f"{gigabytes:.0f}"


def disk_space(usage=shutil.disk_usage, home=Path.home) -> Outcome:
    """The disk that holds the home folder. "Free" is what the user may still fill."""
    try:
        found = usage(home())
        free = _size(found.free / GIGABYTE)
        total = _size(found.total / GIGABYTE)
        full = ". It is nearly full" if found.free / found.total < NEARLY_FULL else ""
    except Exception:  # no such folder, or a disk that reports no size
        return NO_DISK
    return Outcome(True, f"{free} gigabytes of {total} are free on the disk{full}")


def memory_use(read=MEMINFO.read_text) -> Outcome:
    """Used is all but what the kernel calls available, so that caches do not count."""
    try:
        sizes = dict(line.split(":", 1) for line in read().splitlines())
        # in units of 1024, as memory is sold
        total, available = (int(sizes[key].split()[0]) / 1024**2 for key in ("MemTotal", "MemAvailable"))
        if not 0 <= available <= total or not total:
            return NO_MEMORY
    except Exception:  # no /proc, or without these lines
        return NO_MEMORY
    used, whole = round(total - available, 1), round(total, 1)
    free = whole - used  # so that the two add up to the whole
    return Outcome(True, f"{used:.1f} gigabytes of {whole:.1f} of memory are used, {free:.1f} are free")


def computer_status(disk=disk_space, memory=memory_use, battery=facts.battery) -> Outcome:
    """The disk, the memory and the battery if there is one, in one reply."""
    parts = [disk(), memory()]
    power = battery()
    if power != facts.NO_BATTERY:
        parts.append(power)
    return Outcome(all(part.ok for part in parts), ". ".join(part.reply for part in parts))
