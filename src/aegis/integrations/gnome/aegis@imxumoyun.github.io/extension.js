// Aegis for GNOME Shell (45+).
//
// GNOME on Wayland lets no ordinary program list windows, press keys or move the mouse. This extension runs inside
// GNOME Shell and offers exactly what the Aegis voice assistant needs over D-Bus, on the shell's own connection:
//
//   bus name org.gnome.Shell, object /io/github/imxumoyun/Aegis, interface io.github.imxumoyun.Aegis
//
// Every method takes a token first. The token is random, made when the extension starts, and written to
// ~/.local/state/aegis/gnome-token (mode 600), so only programs of this user that can read that file (Aegis) can
// use it; sandboxed apps cannot.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {PACKAGE_VERSION} from 'resource:///org/gnome/shell/misc/config.js';

const SHELL_MAJOR = parseInt(PACKAGE_VERSION);

const API = 1;
const IFACE = `
<node>
  <interface name="io.github.imxumoyun.Aegis">
    <method name="Version"><arg type="s" direction="in"/><arg type="u" direction="out"/></method>
    <method name="ListWindows"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
    <method name="WindowAction">
      <arg type="s" direction="in"/><arg type="t" name="id" direction="in"/><arg type="s" name="action" direction="in"/>
      <arg type="b" direction="out"/>
    </method>
    <method name="ActivateApp">
      <arg type="s" direction="in"/><arg type="s" name="desktop_id" direction="in"/><arg type="b" direction="out"/>
    </method>
    <method name="PressKeys">
      <arg type="s" direction="in"/><arg type="au" name="keyvals" direction="in"/>
    </method>
    <method name="TypeText"><arg type="s" direction="in"/><arg type="s" name="text" direction="in"/></method>
    <method name="Click">
      <arg type="s" direction="in"/><arg type="d" name="x" direction="in"/><arg type="d" name="y" direction="in"/>
      <arg type="u" name="button" direction="in"/><arg type="u" name="count" direction="in"/>
    </method>
    <method name="Scroll">
      <arg type="s" direction="in"/><arg type="d" name="x" direction="in"/><arg type="d" name="y" direction="in"/>
      <arg type="i" name="steps" direction="in"/>
    </method>
    <method name="ScreenSize"><arg type="s" direction="in"/><arg type="ai" direction="out"/></method>
    <method name="Screenshot">
      <arg type="s" direction="in"/><arg type="s" name="path" direction="in"/><arg type="b" direction="out"/>
    </method>
  </interface>
</node>`;

const now = () => GLib.get_monotonic_time();

function sleep(ms) {
    return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
        resolve();
        return GLib.SOURCE_REMOVE;
    }));
}

class Api {
    constructor(token) {
        this._token = token;
        const seat = Clutter.get_default_backend().get_default_seat();
        this._kbd = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this._ptr = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    }

    _check(token) {
        if (token !== this._token)
            throw new GLib.Error(Gio.DBusError, Gio.DBusError.ACCESS_DENIED, 'bad token');
    }

    _windows() {
        return global.display.list_all_windows().filter(w =>
            !w.skip_taskbar && [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG].includes(w.get_window_type()));
    }

    _window(id) {
        const w = this._windows().find(x => x.get_id() === id);
        if (!w)
            throw new GLib.Error(Gio.DBusError, Gio.DBusError.INVALID_ARGS, 'no such window');
        return w;
    }

    Version(token) {
        this._check(token);
        return API;
    }

    ListWindows(token) {
        this._check(token);
        const tracker = Shell.WindowTracker.get_default();
        return JSON.stringify(this._windows().map(w => {
            const app = tracker.get_window_app(w);
            return {
                id: w.get_id(), title: w.get_title() || '', wm_class: w.get_wm_class() || '',
                app_id: app?.get_id() || '', app: app?.get_name() || '', pid: w.get_pid(),
                focused: w.has_focus(), minimized: w.minimized, fullscreen: w.is_fullscreen(),
                workspace: w.get_workspace()?.index() ?? -1,
            };
        }));
    }

    WindowAction(token, id, action) {
        this._check(token);
        const w = this._window(id);
        // A real timestamp: with 0 (no input event is being handled during a D-Bus call) GNOME may refuse focus
        const t = global.display.get_current_time_roundtrip();
        switch (action) {
        case 'activate': Main.activateWindow(w, t); break;
        case 'close': w.delete(t); break;
        case 'minimize': w.minimize(); break;
        case 'maximize':
            if (SHELL_MAJOR >= 49)
                w.maximize();
            else
                w.maximize(Meta.MaximizeFlags.BOTH);
            break;
        case 'restore':
            if (w.is_fullscreen())
                w.unmake_fullscreen();
            if (SHELL_MAJOR >= 49)
                w.unmaximize();
            else
                w.unmaximize(Meta.MaximizeFlags.BOTH);
            if (w.minimized)
                w.unminimize();
            break;
        case 'fullscreen':
            if (w.is_fullscreen())
                w.unmake_fullscreen();
            else
                w.make_fullscreen();
            break;
        default:
            throw new GLib.Error(Gio.DBusError, Gio.DBusError.INVALID_ARGS, `unknown action ${action}`);
        }
        return true;
    }

    ActivateApp(token, desktopId) {
        this._check(token);
        const app = Shell.AppSystem.get_default().lookup_app(desktopId);
        if (!app)
            return false;
        app.activate();
        return true;
    }

    async PressKeysAsync([token, keyvals], invocation) {
        try {
            this._check(token);
            for (const k of keyvals)
                this._kbd.notify_keyval(now(), k, Clutter.KeyState.PRESSED);
            await sleep(20);
            for (const k of [...keyvals].reverse())
                this._kbd.notify_keyval(now(), k, Clutter.KeyState.RELEASED);
            invocation.return_value(null);
        } catch (e) {
            invocation.return_gerror(e instanceof GLib.Error ? e : new GLib.Error(Gio.IOErrorEnum, 0, `${e}`));
        }
    }

    async TypeTextAsync([token, text], invocation) {
        try {
            this._check(token);
            // Characters a US-like layout has are typed key by key; the rest (Uzbek ʻ ʼ, Cyrillic, emoji...)
            // are pasted, since a keyval with no key in the current layout cannot be typed.
            const pieces = text.match(/[\x20-\x7e\n\t]+|[^\x20-\x7e\n\t]+/gu) || [];
            for (const piece of pieces) {
                if (/^[\x20-\x7e\n\t]+$/.test(piece)) {
                    for (const ch of piece) {
                        const kv = ch === '\n' ? 0xff0d : ch === '\t' ? 0xff09 : ch.codePointAt(0);
                        this._kbd.notify_keyval(now(), kv, Clutter.KeyState.PRESSED);
                        this._kbd.notify_keyval(now(), kv, Clutter.KeyState.RELEASED);
                        await sleep(8);
                    }
                } else {
                    St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, piece);
                    await sleep(250); // let the focused app hear of the new clipboard before Ctrl+V
                    this._kbd.notify_keyval(now(), 0xffe3, Clutter.KeyState.PRESSED); // Control_L
                    this._kbd.notify_keyval(now(), 0x76, Clutter.KeyState.PRESSED); // v
                    this._kbd.notify_keyval(now(), 0x76, Clutter.KeyState.RELEASED);
                    this._kbd.notify_keyval(now(), 0xffe3, Clutter.KeyState.RELEASED);
                    await sleep(250); // and let it fetch the text before typing goes on
                }
            }
            invocation.return_value(null);
        } catch (e) {
            invocation.return_gerror(e instanceof GLib.Error ? e : new GLib.Error(Gio.IOErrorEnum, 0, `${e}`));
        }
    }

    async ClickAsync([token, x, y, button, count], invocation) {
        try {
            this._check(token);
            this._ptr.notify_absolute_motion(now(), x, y);
            await sleep(30);
            for (let i = 0; i < Math.max(1, count); i++) {
                this._ptr.notify_button(now(), button, Clutter.ButtonState.PRESSED);
                await sleep(15);
                this._ptr.notify_button(now(), button, Clutter.ButtonState.RELEASED);
                await sleep(60);
            }
            invocation.return_value(null);
        } catch (e) {
            invocation.return_gerror(e instanceof GLib.Error ? e : new GLib.Error(Gio.IOErrorEnum, 0, `${e}`));
        }
    }

    async ScrollAsync([token, x, y, steps], invocation) {
        try {
            this._check(token);
            this._ptr.notify_absolute_motion(now(), x, y);
            await sleep(30);
            const dir = steps < 0 ? Clutter.ScrollDirection.UP : Clutter.ScrollDirection.DOWN;
            for (let i = 0; i < Math.abs(steps); i++) {
                this._ptr.notify_discrete_scroll(now(), dir, Clutter.ScrollSource.WHEEL);
                await sleep(25);
            }
            invocation.return_value(null);
        } catch (e) {
            invocation.return_gerror(e instanceof GLib.Error ? e : new GLib.Error(Gio.IOErrorEnum, 0, `${e}`));
        }
    }

    ScreenSize(token) {
        this._check(token);
        return [global.stage.width, global.stage.height];
    }

    ScreenshotAsync([token, path], invocation) {
        try {
            this._check(token);
            const stream = Gio.File.new_for_path(path).replace(null, false, Gio.FileCreateFlags.PRIVATE, null);
            new Shell.Screenshot().screenshot(false, stream, (shooter, res) => {
                try {
                    shooter.screenshot_finish(res);
                    stream.close(null);
                    invocation.return_value(new GLib.Variant('(b)', [true]));
                } catch (e) {
                    invocation.return_gerror(e);
                }
            });
        } catch (e) {
            invocation.return_gerror(e instanceof GLib.Error ? e : new GLib.Error(Gio.IOErrorEnum, 0, `${e}`));
        }
    }

    destroy() {
        this._kbd = null;
        this._ptr = null;
    }
}

export default class AegisExtension extends Extension {
    enable() {
        const token = GLib.uuid_string_random();
        const dir = GLib.build_filenamev([GLib.get_user_state_dir(), 'aegis']);
        GLib.mkdir_with_parents(dir, 0o700);
        const file = Gio.File.new_for_path(GLib.build_filenamev([dir, 'gnome-token']));
        file.replace_contents(new TextEncoder().encode(token), null, false, Gio.FileCreateFlags.PRIVATE, null);
        this._api = new Api(token);
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this._api);
        this._dbus.export(Gio.DBus.session, '/io/github/imxumoyun/Aegis');
    }

    disable() {
        this._dbus?.unexport();
        this._dbus = null;
        this._api?.destroy();
        this._api = null;
    }
}
