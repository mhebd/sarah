# Tray icon and hidden microphone icon: plan

**Spec:** [docs/specs/2026-12-27-sarah-tray-design.md](../specs/2026-12-27-sarah-tray-design.md). Test-first; run `.venv/bin/python -m pytest -q`. Stop `sarah.service` while building. Branch `sarah-settings`; nothing pushed.

1. **Setting and label.** `Config.hide_mic_icon: bool = False`; `Microphone(label=...)` sets `PIPEWIRE_PROPS` only while the stream is opened, then restores it; a switch in the settings window.
2. **Tray.** `sarah/tray.py` (`Tray`: starts `python -m sarah tray`, tracks `shown` and `off`), `sarah/tray_icon.py` (the GTK 3 process; exits when its input closes), `sarah/listener.py` (`Listener`: reopens the microphone when the tray appears or goes, stops on "off").
3. **On a real desktop.** The stream's label with the setting on and off; the tray registers; the tray process ends with SARAH. The owner judges the two icons.

Review focus: the label variable must not reach opened apps; no tray means no hiding; no tray process is left behind.
