# Closing, minimizing and maximizing: plan

**Spec:** [../specs/2026-12-29-sarah-window-actions-design.md](../specs/2026-12-29-sarah-window-actions-design.md). Test-first; `.venv/bin/python -m pytest -q`.

1. **Run from source** (`sarah/extension.py`): the project's own extension wins over a packaged one.
2. **Commands** (`sarah/intent.py`): kinds `close`, `minimize`, `maximize`, `restore`; `Parsed.every` for "all".
3. **Logic** (`sarah/windows.py`): `Window.minimized`, `Window.maximized`; `Shell.act(id, action) -> bool`; `Placer.act(action, app_id, name, every) -> str | None`.
4. **Extension**: `Act(id, action) -> bool`; `List` also says `minimized` and `maximized`.
5. **Switches and replies** (`sarah/tasks.py`, `sarah/assistant.py`), documents.
6. Try it on a headless GNOME Shell with real windows, then an independent review.

## Review Focus
1. Closing the wrong window, or more windows than asked for.
2. Unsaved work: the app's own question must appear, and SARAH must not claim the window closed.
3. The older extension still loaded (before logging out and in): opening and moving keep working.
4. A window that cannot be minimized, maximized or closed.
5. Speech-to-text mistaking one command for another.
