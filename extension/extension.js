// Moves, closes, resizes and switches windows for SARAH: Wayland lets no ordinary program do it.
// Which window, and what size, is decided in sarah/windows.py; this only lists them and does as told.
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PATH = '/io/github/mhebd/SarahWindows';
const INTERFACE = `
<node>
  <interface name="io.github.mhebd.SarahWindows">
    <method name="List">
      <arg type="s" direction="out"/>
    </method>
    <method name="Move">
      <arg type="t" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="b" direction="in"/>
      <arg type="b" direction="out"/>
    </method>
    <method name="Act">
      <arg type="t" direction="in"/>
      <arg type="s" direction="in"/>
      <arg type="b" direction="out"/>
    </method>
    <method name="Place">
      <arg type="t" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="i" direction="in"/>
      <arg type="b" direction="in"/>
      <arg type="b" direction="out"/>
    </method>
    <method name="Go">
      <arg type="i" direction="in"/>
      <arg type="b" direction="out"/>
    </method>
  </interface>
</node>`;

export default class SarahWindows extends Extension {
    enable() {
        // where tiled windows came from; kept over a lock of the screen, which disables extensions
        this._tiled ??= new Map();
        this._dbus = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._dbus.export(Gio.DBus.session, PATH);
    }

    disable() {
        this._dbus?.unexport();
        this._dbus = null;
    }

    _windows() {
        return global.get_window_actors()
            .map(actor => actor.meta_window)
            .filter(w => w && w.get_window_type() === Meta.WindowType.NORMAL && !w.is_skip_taskbar());
    }

    // App IDs, positions, sizes and states only: window titles are never read.
    List() {
        const tracker = Shell.WindowTracker.get_default();
        const windows = this._windows();
        // a dialog in front counts as the window it belongs to
        let focus = global.display.focus_window;
        while (focus && !windows.includes(focus))
            focus = focus.get_transient_for();
        const workspaces = global.workspace_manager;
        const active = workspaces.get_active_workspace();
        const box = r => [r.x, r.y, r.width, r.height];
        return JSON.stringify({
            active: active.index(),
            workspaces: workspaces.get_n_workspaces(),
            monitors: global.display.get_n_monitors(),
            primary: global.display.get_primary_monitor(),
            only_primary: Meta.prefs_get_workspaces_only_on_primary(),
            windows: windows.map(w => ({
                id: w.get_id(),
                app: tracker.get_window_app(w)?.get_id() ?? '',
                workspace: w.get_workspace().index(),
                monitor: w.get_monitor(),
                focused: w === focus,
                used: w.get_user_time(),
                ready: w.get_frame_rect().width > 0,  // drawn
                minimized: w.minimized,
                maximized: w.is_fullscreen() || w.get_maximized() === Meta.MaximizeFlags.BOTH,
                // as tall or as wide as the screen only, as a window snapped to a side is
                tiled: !w.is_fullscreen() && w.get_maximized() !== 0
                    && w.get_maximized() !== Meta.MaximizeFlags.BOTH,
                here: w.located_on_workspace(active),
                frame: box(w.get_frame_rect()),
                area: box(w.get_work_area_current_monitor()),
            })),
        });
    }

    _find(id) {
        return this._windows().find(w => w.get_id() === Number(id));
    }

    // workspace and monitor count from 0; -1 leaves it as it is
    Move(id, workspace, monitor, follow) {
        const window = this._find(id);
        if (!window)
            return false;
        if (monitor >= 0 && monitor < global.display.get_n_monitors())
            window.move_to_monitor(monitor);
        if (workspace >= 0) {
            const last = global.workspace_manager.get_n_workspaces() - 1;
            window.change_workspace_by_index(Math.min(workspace, last), false);
        }
        if (follow)
            window.activate(global.display.get_current_time_roundtrip());
        return true;
    }

    // false if there is no such window, or it does not allow the action
    Act(id, action) {
        const window = this._find(id);
        if (!window)
            return false;
        const now = global.display.get_current_time_roundtrip();
        switch (action) {
        case 'close':
            if (!window.can_close())
                return false;
            window.delete(now);  // as clicking X: the app may ask about unsaved work
            return true;
        case 'minimize':
            if (!window.can_minimize())
                return false;
            window.minimize();
            return true;
        case 'maximize':
            if (!window.can_maximize())
                return false;
            if (window.minimized)
                window.activate(now);
            window.maximize(Meta.MaximizeFlags.BOTH);
            return true;
        case 'restore':
            if (window.minimized)
                window.activate(now);  // also goes to its workspace
            else if (window.is_fullscreen())
                window.unmake_fullscreen();
            else
                window.unmaximize(Meta.MaximizeFlags.BOTH);
            return true;
        case 'shrink':
            this._shrink(window);
            return true;
        case 'switch':
            window.activate(now);  // also goes to its workspace, and brings it back
            return true;
        default:
            return false;
        }
    }

    // back to the size from before it was maximized, full screen or tiled
    _shrink(window) {
        const tile = this._tiled.get(window.get_id());
        const frame = window.get_frame_rect();
        // only if it is still where Place put it: GNOME remembers the rest itself
        const ours = tile && window.get_maximized() === Meta.MaximizeFlags.VERTICAL
            && (window.is_fullscreen() || (frame.x === tile.x && frame.width === tile.width));
        if (window.is_fullscreen())
            window.unmake_fullscreen();
        window.unmaximize(Meta.MaximizeFlags.BOTH);
        if (ours)
            window.move_resize_frame(false, ...tile.before);
    }

    // false if there is no such window, or it cannot be resized
    Place(id, x, y, width, height, tile) {
        const window = this._find(id);
        if (!window || !window.allows_resize())
            return false;
        if (tile) {
            const {x: left, y: top, width: wide, height: tall} = window.get_frame_rect();
            this._tiled.set(window.get_id(), {before: [left, top, wide, tall], x, width});
            window.maximize(Meta.MaximizeFlags.VERTICAL);  // the app then fills its half exactly
        }
        window.move_resize_frame(false, x, y, width, height);
        return true;
    }

    // workspaces count from 0
    Go(index) {
        const workspace = global.workspace_manager.get_workspace_by_index(index);
        if (!workspace)
            return false;
        workspace.activate(global.display.get_current_time_roundtrip());
        return true;
    }
}
