# Battery warning and computer status: design

Asked for by the owner on 2026-12-30.

## Battery warning
- SARAH says by herself, with a sound and a popup: "The battery is at 20 percent. Plug in the charger", and again at 10 percent. The number is the real one at that moment.
- Only while the battery is being used up. Each level once: if it falls past both between two looks (after sleep), only the lower one is said. Both are ready again once the charger is in, or the battery is back above 25 percent.
- If SARAH starts while the battery is already low, she says so once.
- Looked at once a minute, only between commands, from UPower's summary of all batteries, as the "battery" command. No battery, no UPower or a slow answer: nothing is said, and SARAH does not wait for more than half a second.
- GNOME shows its own notice too; it is left alone.
- Its own switch: `battery_warning`, "Low battery warning", on by default. It does not depend on the "battery" command's switch.

## Computer status
Under the `answers` switch, whose label becomes "Time, battery, timers, sums and computer status".

| Said | Answer |
|---|---|
| "how much space is left", "how much disk space / storage is left / free / used", "disk space", "storage" | "18 gigabytes of 250 are free on the disk" |
| "how much memory is used / free / left", "how much RAM ...", "memory usage" | "6.2 gigabytes of 15.5 of memory are used, 9.3 are free" |
| "computer status", "PC status", "system status", "how is my computer / PC (doing)" | the disk, the memory and the battery, if there is one, in one reply |

- Disk: the one that holds the home folder; what the user may still fill; gigabytes of 1000^3 bytes, as in Files. Whole numbers from 10 up, one decimal below. Under 10 percent free the reply ends with "It is nearly full".
- Memory: used is the total less what the kernel calls available, so that caches do not count; units of 1024^3 bytes, as memory is sold; one decimal.
- Read with Python from the kernel; no program is started. What cannot be read: "I couldn't read the disk", "I couldn't read the memory".
- In a routine the answer is said at the end, like other answers.

## Not included
Processor load, temperature, other disks, warnings about a full disk.
