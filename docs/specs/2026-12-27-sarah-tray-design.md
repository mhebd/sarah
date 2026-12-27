# Tray icon and hidden microphone icon: design

Approved by the owner on 2026-12-27. Builds on the [settings design](2026-12-27-sarah-settings-design.md), where a top-bar icon was a non-goal; the owner now asks for one.

## Intent
While SARAH listens, the desktop shows its microphone icon all the time, which can be distracting. It should still be visible that SARAH is on, like other background apps.

## Behaviour
- **Tray icon** while SARAH listens, gone when she is off. Menu: "SARAH is listening", "SARAH Settings…", "Turn SARAH off" (until the next login or until switched on again).
- **Setting "Hide the microphone icon"**, `hide_mic_icon`, off by default. When on, the system icon is hidden for SARAH's microphone use only; other apps, including ones SARAH opens, still show it.
- The system icon is hidden only while SARAH's tray icon is showing. If the tray icon cannot show or disappears, SARAH listens with the system icon visible.

## How
| For | Chosen | Rejected, and why |
|---|---|---|
| Hiding | SARAH labels her microphone stream `org.gnome.VolumeControl`, which GNOME Shell's indicator skips | A shell extension that removes the icon: hides it for every app |
| Tray | A small child process (GTK 3, Ayatana AppIndicator) that lives as long as SARAH listens | An always-present icon with an off state: not chosen by the owner. Inside SARAH's process: GTK 3 and the window's GTK 4 cannot share one |

## Consequence the owner accepted
With the setting on, the desktop no longer shows that SARAH has the microphone; her tray icon is the only sign. The label relies on a GNOME Shell detail; if it changes, the system icon simply appears again.
