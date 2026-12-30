"""How full the disk and memory are."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from sarah import facts, status
from sarah.outcome import Outcome

GB = 10**9
GIB_IN_KB = 1024**2


def usage(total, free):
    return lambda path: SimpleNamespace(total=round(total * GB), used=round((total - free) * GB), free=round(free * GB))


def meminfo(total, available):
    """As /proc/meminfo, with sizes in GiB."""
    return lambda: (
        f"MemTotal:       {round(total * GIB_IN_KB)} kB\n"
        "MemFree:          123456 kB\n"
        f"MemAvailable:   {round(available * GIB_IN_KB)} kB\n"
        "Cached:          4000000 kB\n"
        "HugePages_Total:       0\n"
    )


@pytest.mark.parametrize(
    "total, free, reply",
    [
        (250, 120.4, "120 gigabytes of 250 are free on the disk"),
        (250, 18, "18 gigabytes of 250 are free on the disk. It is nearly full"),
        (100, 10, "10 gigabytes of 100 are free on the disk"),  # 10 percent is not under it
        (100, 9.94, "9.9 gigabytes of 100 are free on the disk. It is nearly full"),
        (100, 9.96, "10 gigabytes of 100 are free on the disk. It is nearly full"),  # not "10.0"
        (64, 7.25, "7.2 gigabytes of 64 are free on the disk"),
        (8, 0, "0.0 gigabytes of 8.0 are free on the disk. It is nearly full"),
    ],
)
def test_disk(total, free, reply):
    assert status.disk_space(usage(total, free)) == Outcome(True, reply)


def test_the_disk_is_the_one_that_holds_the_home_folder():
    asked = []

    def look(path):
        asked.append(path)
        return SimpleNamespace(total=100 * GB, used=50 * GB, free=50 * GB)

    status.disk_space(look, home=lambda: Path("/somewhere"))
    assert asked == [Path("/somewhere")]


@pytest.mark.parametrize("broken", [usage(0, 0), lambda path: None])
def test_a_disk_that_gives_nothing_useful(broken):
    assert status.disk_space(broken) == Outcome(False, "I couldn't read the disk")


def test_a_disk_that_cannot_be_read():
    def fails(path):
        raise OSError("gone")

    assert status.disk_space(fails) == Outcome(False, "I couldn't read the disk")


@pytest.mark.parametrize(
    "total, available, reply",
    [
        (15.5, 9.3, "6.2 gigabytes of 15.5 of memory are used, 9.3 are free"),
        (16, 8, "8.0 gigabytes of 16.0 of memory are used, 8.0 are free"),
        (7.68, 0.52, "7.2 gigabytes of 7.7 of memory are used, 0.5 are free"),
    ],
)
def test_memory(total, available, reply):
    assert status.memory_use(meminfo(total, available)) == Outcome(True, reply)


def test_the_parts_of_memory_add_up_to_the_whole():
    for tenth in range(1, 160):
        words = status.memory_use(meminfo(15.96, tenth / 10.03)).reply.replace(",", "").split()
        used, total, free = float(words[0]), float(words[3]), float(words[-3])
        assert used + free == pytest.approx(total)


@pytest.mark.parametrize(
    "text", ["", "MemTotal: 100 kB\n", "MemTotal: x kB\nMemAvailable: 1 kB\n", "MemTotal: 0 kB\nMemAvailable: 0 kB\n",
             "MemTotal: 100 kB\nMemAvailable: 200 kB\n"],
)
def test_memory_that_cannot_be_made_out(text):
    assert status.memory_use(lambda: text) == Outcome(False, "I couldn't read the memory")


def test_memory_that_cannot_be_read():
    def fails():
        raise OSError("no /proc")

    assert status.memory_use(fails) == Outcome(False, "I couldn't read the memory")


DISK = Outcome(True, "18 gigabytes of 250 are free on the disk. It is nearly full")
MEMORY = Outcome(True, "6.2 gigabytes of 15.5 of memory are used, 9.3 are free")
BATTERY = Outcome(True, "The battery is at 80 percent and charging")


def computer(disk=DISK, memory=MEMORY, battery=BATTERY):
    return status.computer_status(lambda: disk, lambda: memory, lambda: battery)


def test_the_computer_status_is_one_reply():
    assert computer() == Outcome(True, f"{DISK.reply}. {MEMORY.reply}. {BATTERY.reply}")


def test_without_a_battery_it_is_not_mentioned():
    assert computer(battery=facts.NO_BATTERY) == Outcome(True, f"{DISK.reply}. {MEMORY.reply}")


def test_a_part_that_could_not_be_read_is_said():
    unread = Outcome(False, "I couldn't read the disk")
    assert computer(disk=unread, battery=facts.NO_BATTERY) == Outcome(False, f"{unread.reply}. {MEMORY.reply}")
