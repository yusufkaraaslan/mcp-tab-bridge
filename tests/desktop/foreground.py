"""A separate GTK app on the private Wayland display. Logs synthetic test input only."""

import json
import os
import pathlib

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

lab = pathlib.Path(os.environ["LAB"])
assert os.environ["WAYLAND_DISPLAY"].startswith("wayland-zen-test-")
win = Gtk.Window(title="Lab foreground")
box = Gtk.Entry()
win.set_child(box)
log = lab / "foreground.json"
events = []


def record(*_):
    events.append([win.is_active(), box.get_text()])
    log.write_text(json.dumps(events))


win.connect("notify::is-active", record)
box.connect("changed", record)
win.maximize()
win.present()
box.grab_focus()
GLib.MainLoop().run()
