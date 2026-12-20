from gi.repository import Gio, GLib
import pathlib
import os
import subprocess
import time


def capture(name):
    lab = pathlib.Path(os.environ["LAB"])
    address = (lab / "bus").read_text().strip().split("=", 1)[1]
    assert (
        address != os.environ["DBUS_SESSION_BUS_ADDRESS"]
        and "wayland-zen-test-" in (lab / "mutter.log").read_text()
    )
    con = Gio.DBusConnection.new_for_address_sync(
        address,
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None,
        None,
    )
    dest = "org.gnome.Mutter.ScreenCast"

    def call(path, suffix, method, args=None):
        return con.call_sync(
            dest,
            path,
            dest + suffix,
            method,
            args,
            None,
            Gio.DBusCallFlags.NONE,
            3000,
            None,
        ).unpack()

    (path,) = call(
        "/org/gnome/Mutter/ScreenCast",
        "",
        "CreateSession",
        GLib.Variant("(a{sv})", ({},)),
    )
    (stream,) = call(
        path, ".Session", "RecordMonitor", GLib.Variant("(sa{sv})", ("", {}))
    )
    ids = []
    con.signal_subscribe(
        dest,
        dest + ".Stream",
        "PipeWireStreamAdded",
        stream,
        None,
        0,
        lambda c, s, p, i, n, v: ids.append(v.unpack()[0]),
    )
    call(path, ".Session", "Start")
    for _ in range(60):
        GLib.MainContext.default().iteration(False)
        if ids:
            break
        time.sleep(0.05)
    if not ids:
        raise Exception("No stream")
    subprocess.run(
        [
            "gst-launch-1.0",
            "-q",
            "pipewiresrc",
            "path=" + str(ids[0]),
            "num-buffers=1",
            "!",
            "videoconvert",
            "!",
            "videoscale",
            "!",
            "video/x-raw,width=1200,height=750",
            "!",
            "pngenc",
            "!",
            "filesink",
            "location=" + name,
        ],
        timeout=6,
        check=True,
    )
    call(path, ".Session", "Stop")
