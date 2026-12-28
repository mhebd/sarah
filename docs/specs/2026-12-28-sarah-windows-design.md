# Workspaces and displays: design

Approved on 2026-12-28. Extends the [MVP design](2026-12-27-sarah-mvp-design.md), where switching and placing windows were non-goals.

## Intent
Say where an app should open, and move apps that are already open, between workspaces and between the primary and secondary display.

## Behaviour
| Said | SARAH |
|---|---|
| "open terminal on second workspace" | opens it, moves its window there and takes you to it |
| "open Chrome on secondary display" | the same, on that display |
| "open terminal on workspace three, primary display" | both |
| "move Chrome to second workspace" | moves the window you used last; you stay where you are |
| "move this window to primary display" | moves the window you are using |

- An app that makes no new window when opened has its existing window moved.
- Moving an app that is not open: she says so and does not open it.
- No second display: she says so. An open request still opens the app, and a workspace asked for is still used.
- With GNOME's "workspaces only on the primary display", a workspace asked for on another display is refused with a reason.
- A window is moved once it has been drawn, and the move is checked, as GNOME can forget one made too early.
- A workspace beyond the last one: the last one is used (with GNOME's automatic workspaces, that is the empty one).
- "Move windows" is a task with its own switch, on by default.

## How
| For | Chosen | Rejected, and why |
|---|---|---|
| Moving windows | A small GNOME Shell extension of SARAH's own, offering two D-Bus methods: list windows and move one | A ready-made window extension: gives any program far more control. Key simulation: fragile. `wmctrl`: does not work on Wayland |
| Logic | In Python (which window, waiting for a new one); the extension only lists and moves | Logic in the extension: hard to test |

The window list holds app IDs and positions, never titles or contents.

## Limits
GNOME on Wayland. The extension is checked on GNOME Shell 46 only. It loads after logging out and in once. Display settings (which screen is primary) are not changed.
