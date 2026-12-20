import os
import pathlib
import time

from gi.repository import Gio, GLib


def prepare():
    lab = pathlib.Path(os.environ["LAB"])
    address = (lab / "bus").read_text().strip().split("=", 1)[1]
    assert (
        address != os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        and "wayland-zen-test-" in (lab / "mutter.log").read_text()
    )
    con = Gio.DBusConnection.new_for_address_sync(
        address,
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None,
        None,
    )
    dest = "org.gnome.Mutter.RemoteDesktop"

    def call(path, interface, method, args=None):
        return con.call_sync(
            dest,
            path,
            interface,
            method,
            args,
            None,
            Gio.DBusCallFlags.NONE,
            3000,
            None,
        ).unpack()

    (path,) = call("/org/gnome/Mutter/RemoteDesktop", dest, "CreateSession")

    def ses(method, args=None):
        return call(path, dest + ".Session", method, args)

    ses("Start")

    def key(code, down):
        ses("NotifyKeyboardKeycode", GLib.Variant("(ub)", (code, down)))
        time.sleep(0.06)

    key(42, True)
    time.sleep(0.2)
    key(42, False)
    import atexit

    atexit.register(ses, "Stop")

    def click(x, y):
        for dx, dy in [(-3000, -3000), (x * 1.6, y * 1.6)]:
            ses("NotifyPointerMotionRelative", GLib.Variant("(dd)", (dx, dy)))
            time.sleep(0.2)
        for state in (True, False):
            ses("NotifyPointerButton", GLib.Variant("(ib)", (272, state)))
            time.sleep(0.12)
        time.sleep(0.4)

    key.click = click
    return key


key = None


def send(*keys):
    global key
    if key is None:
        key = prepare()
    for k in keys:
        key(k, True)
    for k in reversed(keys):
        key(k, False)
    time.sleep(0.15 if keys == (15,) else 0.45)
