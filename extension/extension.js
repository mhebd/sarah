// Moves, closes and resizes windows for SARAH: Wayland lets no ordinary program do it.
// Which window is decided in sarah/windows.py; this only lists them and does as told.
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
  </interface>
</node>`;

export default class SarahWindows extends Extension {
    enable() {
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

    // App IDs, positions and states only: window titles are never read.
    List() {
        const tracker = Shell.WindowTracker.get_default();
        const windows = this._windows();
        // a dialog in front counts as the window it belongs to
        let focus = global.display.focus_window;
        while (focus && !windows.includes(focus))
            focus = focus.get_transient_for();
        return JSON.stringify({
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
        default:
            return false;
        }
    }
}
