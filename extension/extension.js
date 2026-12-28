// Moves windows for SARAH: Wayland lets no ordinary program do it.
// Which window to move is decided in sarah/windows.py; this only lists and moves.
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

    // App IDs and positions only: window titles are never read.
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
            })),
        });
    }

    // workspace and monitor count from 0; -1 leaves it as it is
    Move(id, workspace, monitor, follow) {
        const window = this._windows().find(w => w.get_id() === Number(id));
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
}
