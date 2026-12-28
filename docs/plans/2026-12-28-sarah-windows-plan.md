# Workspaces and displays: plan

**Spec:** [../specs/2026-12-28-sarah-windows-design.md](../specs/2026-12-28-sarah-windows-design.md). Test-first; `.venv/bin/python -m pytest -q`.

1. **Commands** (`sarah/intent.py`): `Parsed(kind, name, workspace, display)`; `move|send|put`; a trailing "on/to ... workspace/display" is split off the app name, only when a preposition starts it.
2. **Logic** (`sarah/windows.py`): `Placer.snapshot() -> set[int]`, `place_new(app_id, before, workspace, display) -> str | None`, `move(app_id, workspace, display) -> str | None` (the returned text is the problem to tell); `Shell` calls the extension. `Assistant` gets `windows=`.
3. **Extension** (`extension/`): `List() -> JSON`, `Move(id, workspace, monitor, follow) -> bool` at `/io/github/mhebd/SarahWindows`. Try it in `gnome-shell --headless` with two virtual monitors and throwaway settings folders.
4. **Setup** (`sarah/extension.py`, `install-service`), the task switch, the package (version 0.2.0), documents.

## Review Focus
1. Words like "on" or "workspace" inside an app's own name must not be cut off.
2. A slow app: its new window is waited for; SARAH never moves another app's window.
3. The extension absent or failing: apps still open, and SARAH says why they were not moved.
4. A JavaScript error must not take the desktop down.
5. Nothing heard is logged; window titles are never read.
