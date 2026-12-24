import os
from collections.abc import Callable

import gi

gi.require_version("Pango", "1.0")

from gi.repository import Gio, GLib, Pango  # noqa: E402

from linuxtosh.core.engine import State
from linuxtosh.core.targets import File, Setting, Target

INTERFACE = "org.gnome.desktop.interface"
WINDOWS = "org.gnome.desktop.wm.preferences"
DOCK = "org.gnome.shell.extensions.dash-to-dock"

FONT_FAMILY = "Inter Variable"
FONT_FILES = ("InterVariable.ttf", "InterVariable-Italic.ttf")
FONT_SOURCE = os.path.join(os.path.dirname(__file__), "data", "fontes")

Changes = dict[Target, State]


def buttons() -> Changes:
    return {Setting(WINDOWS, "button-layout"): "'close,minimize,maximize:'"}


def _with_family(schema: str, key: str) -> str:
    font = Pango.FontDescription.from_string(Gio.Settings.new(schema).get_string(key))
    font.set_family(FONT_FAMILY)
    return GLib.Variant("s", font.to_string()).print_(True)


def font() -> Changes:
    folder = os.path.join(GLib.get_user_data_dir(), "fonts", "linuxtosh")
    changes: Changes = {}
    for name in FONT_FILES:
        with open(os.path.join(FONT_SOURCE, name), "rb") as file:
            changes[File(os.path.join(folder, name))] = File.content(file.read())
    for schema, key in ((INTERFACE, "font-name"), (INTERFACE, "document-font-name"), (WINDOWS, "titlebar-font")):
        changes[Setting(schema, key)] = _with_family(schema, key)
    return changes


def dock() -> Changes:
    return {
        Setting(DOCK, "dock-position"): "'BOTTOM'",
        Setting(DOCK, "extend-height"): "false",
        Setting(DOCK, "show-apps-at-top"): "true",
        Setting(DOCK, "show-trash"): "true",
        Setting(DOCK, "running-indicator-style"): "'DOT'",
        Setting(DOCK, "custom-theme-shrink"): "true",
    }


MODULES: dict[str, Callable[[], Changes]] = {"botoes": buttons, "fonte": font, "dock": dock}

NOTICES = {"fonte": "Apps abertos mostram a fonte nova ao serem reabertos; a barra superior, no próximo login."}
