# Closing, minimizing and maximizing: design

Approved on 2026-12-29. Extends the [workspaces design](2026-12-28-sarah-windows-design.md).

## Intent
Close, minimize, maximize and bring back the windows of open apps by voice.

## Behaviour
| Said | SARAH |
|---|---|
| "minimize Chrome" | minimizes the window you used last |
| "maximize this window" | maximizes the window you are using |
| "restore Chrome" | brings a minimized window back and takes you to it; otherwise returns a maximized one to its earlier size |
| "close Chrome" (or "quit") | closes the window you used last |
| "close all Chrome windows" | closes every window of that app |

- Closing is the same as clicking X: the app may ask about unsaved work. SARAH never forces an app to end. An app that asks nothing closes at once, and one that lives on in the tray keeps running.
- A window still open 3 s after "close": she says so, as the app may be asking something.
- To close, the app's name must be heard exactly, or a part or nickname of it; near misses such as "Terminal tab" close nothing. "All windows but Terminal" is not a command.
- "Restore it" as the next window command, within a minute of minimizing, brings that window back, whatever is in front by then.
- App not open: she says so. "Close all windows" without an app is not a command.
- A workspace or display in these commands ("close Chrome on second workspace") is not understood, rather than ignored: the wrong window could be closed.
- Two tasks with their own switches, both on by default: "Close apps", and "Minimize and maximize" (which includes restore).

## Approaches
| Way | Trade-off |
|---|---|
| **Chosen:** one more method in SARAH's own GNOME extension, `Act(window, action)`, with the choice of window in Python | needs one more log out and in |
| Simulating Alt+F4 and similar keys | reaches only the window in front, and fragile on Wayland |
| Ending the app's process | loses unsaved work |

## Running from the project folder
The owner is developing SARAH and runs her from the project folder. `install-service` run from a source folder now always copies that folder's extension to the user's own extensions, which GNOME prefers over a packaged one. Run from the package, it removes that copy.
