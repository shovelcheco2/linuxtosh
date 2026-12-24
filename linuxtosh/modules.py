import base64
import json
import os
import re
from collections.abc import Callable

import gi

gi.require_version("Pango", "1.0")

from gi.repository import Gio, GLib, Pango  # noqa: E402

from linuxtosh.core.cursors import NAME as CURSORS, VERSION as CURSORS_VERSION
from linuxtosh.core.engine import State
from linuxtosh.core.folders import FOLDERS, SYMBOLS
from linuxtosh.core.icons import NAME as ICONS, VERSION as ICONS_VERSION
from linuxtosh.core.targets import CursorTheme, File, IconTheme, Setting, ShellExtension, Target, TargetError

INTERFACE = "org.gnome.desktop.interface"
WINDOWS = "org.gnome.desktop.wm.preferences"
DOCK = "org.gnome.shell.extensions.dash-to-dock"

FONT_FAMILY = "Inter Variable"
FONT_FILES = ("InterVariable.ttf", "InterVariable-Italic.ttf")
DATA = os.path.join(os.path.dirname(__file__), "data")
FONT_SOURCE = os.path.join(DATA, "fontes")

EXTENSION = "linuxtosh@shovelcheco2.github.io"
THEME_IMPORT = b'@import url("linuxtosh.css");\n'

# Golden Gate, Tahoe e as versões do Big Sur ao Sequoia.
RADII = (20, 26, 10)
RADIUS = re.compile(rb"(--window-radius: )(\d+)(px)")

# As cores de destaque do macOS, com o nome no GNOME e no tema Yaru.
ACCENTS = {
    "azul": ("blue", "Yaru-blue"), "roxo": ("purple", "Yaru-purple"), "rosa": ("pink", "Yaru-magenta"),
    "vermelho": ("red", "Yaru-red"), "laranja": ("orange", "Yaru"), "amarelo": ("yellow", "Yaru-yellow"),
    "verde": ("green", "Yaru-olive"), "grafite": ("slate", "Yaru-sage"),
}

DOCK_SIZE = 44
# Os mesmos limites das Configurações do Ubuntu.
DOCK_SIZES = range(16, 65)
# Em por cento do tamanho do ícone sob o ponteiro.
MAGNIFY = {"desligado": 0, "minimo": 10, "leve": 20, "medio": 35, "grande": 50}
ICON_STYLES = ("padrao", "tingido")
# Em milissegundos.
SPEEDS = {"lenta": 300, "normal": 120, "rapida": 60}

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


def _options(name: str) -> File:
    return File(os.path.join(GLib.get_user_config_dir(), "linuxtosh", name))


def _option(name: str, option: str) -> str | int | None:
    try:
        with open(_options(name).path, encoding="utf-8") as file:
            return json.load(file)[option]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _dock_choice(option: str, choices: dict[str, int], default: str) -> str:
    current = _option("dock.json", option)
    return next((name for name, value in choices.items() if value == current), default)


def magnify_choice() -> str:
    return _dock_choice("aumento", MAGNIFY, "minimo")


def speed_choice() -> str:
    return _dock_choice("duracao", SPEEDS, "normal")


def dock_size() -> int:
    return int(Setting(DOCK, "dash-max-icon-size").read() or DOCK_SIZE)


def dock(magnify: str | None = None, size: int = DOCK_SIZE, speed: str | None = None) -> Changes:
    options = json.dumps({"aumento": MAGNIFY[magnify or magnify_choice()],
                          "duracao": SPEEDS[speed or speed_choice()]}) + "\n"
    return {
        _options("dock.json"): File.content(options.encode()),
        Setting(DOCK, "dock-position"): "'BOTTOM'",
        Setting(DOCK, "extend-height"): "false",
        Setting(DOCK, "show-apps-at-top"): "true",
        Setting(DOCK, "show-trash"): "true",
        Setting(DOCK, "running-indicator-style"): "'DOT'",
        Setting(DOCK, "custom-theme-shrink"): "true",
        Setting(DOCK, "dash-max-icon-size"): str(size),
        Setting(DOCK, "transparency-mode"): "'FIXED'",
        Setting(DOCK, "background-opacity"): "0.85",
        Setting(DOCK, "click-action"): "'minimize'",
    }


def _theme_file() -> File:
    return File(os.path.join(GLib.get_user_config_dir(), "gtk-4.0", "linuxtosh.css"))


def window_radius() -> int:
    """O canto do tema aplicado ou, sem ele, o padrão."""
    state = _theme_file().read() or {}
    found = RADIUS.search(base64.b64decode(state.get("conteudo", "")))
    radius = int(found[2]) if found else 0
    return radius if radius in RADII else RADII[0]


def windows(radius: int | None = None) -> Changes:
    theme = _theme_file()
    entry = File(os.path.join(os.path.dirname(theme.path), "gtk.css"))
    current = entry.read() or File.content(b"")
    if "link" in current:
        raise TargetError(f"{entry}: é um link, provavelmente de outro tema. Remova-o antes de aplicar as janelas")
    css = base64.b64decode(current["conteudo"])
    if not css.startswith(THEME_IMPORT):
        # O CSS só aceita @import antes de qualquer regra.
        css = THEME_IMPORT + css
    with open(os.path.join(DATA, "janelas.css"), "rb") as file:
        rules = RADIUS.sub(rb"\g<1>%d\g<3>" % (radius or window_radius()), file.read())
    return {theme: File.content(rules), entry: File.content(css, current["modo"])}


def bar() -> Changes:
    source = os.path.join(DATA, "extensao")
    folder = os.path.join(GLib.get_user_data_dir(), "gnome-shell", "extensions", EXTENSION)
    changes: Changes = {}
    for name in ("extension.js", "aumento.js", "central.js", "icones.js", "linuxtosh-symbolic.svg", "metadata.json", "stylesheet.css"):
        with open(os.path.join(source, name), "rb") as file:
            changes[File(os.path.join(folder, name))] = File.content(file.read())
    changes[ShellExtension(EXTENSION)] = "ligada"
    return changes


def _dark() -> bool:
    return Gio.Settings.new(INTERFACE).get_string("color-scheme") == "prefer-dark"


def accent_choice() -> str:
    current = Gio.Settings.new(INTERFACE).get_string("accent-color")
    return next((name for name, (value, _) in ACCENTS.items() if value == current), "azul")


def accent(choice: str = "azul") -> Changes:
    value, theme = ACCENTS[choice]
    changes: Changes = {Setting(INTERFACE, "accent-color"): f"'{value}'"}
    current = Gio.Settings.new(INTERFACE).get_string("gtk-theme")
    # Só os apps GTK 3 leem este; num tema escolhido pelo usuário não se mexe.
    if current.startswith("Yaru") and os.path.isdir(f"/usr/share/themes/{theme}"):
        changes[Setting(INTERFACE, "gtk-theme")] = f"'{theme}{'-dark' if _dark() else ''}'"
    return changes


def _icon_theme() -> IconTheme:
    return IconTheme(os.path.join(GLib.get_user_data_dir(), "icons"))


def folder_choice() -> str:
    state = _icon_theme().read()
    color = state.split()[1] if state else ""
    return next((name for name, value in FOLDERS.items() if value == color), "claro")


def _folder_menu() -> tuple[File, State]:
    with open(os.path.join(DATA, "pastas.py"), encoding="utf-8") as file:
        code = file.read()
    code = code.replace('"@CORES@"', repr(["geral", *FOLDERS])).replace('"@SIMBOLOS@"', repr(["nenhum", *SYMBOLS]))
    path = os.path.join(GLib.get_user_data_dir(), "nautilus-python", "extensions", "linuxtosh_pastas.py")
    return File(path), File.content(code.encode())


def style_choice() -> str:
    current = _option("icones.json", "estilo")
    return current if current in ICON_STYLES else "padrao"


def icons(folders: str | None = None, style: str | None = None) -> Changes:
    menu, code = _folder_menu()
    options = json.dumps({"estilo": style or style_choice()}) + "\n"
    return {
        menu: code,
        _options("icones.json"): File.content(options.encode()),
        _icon_theme(): f"{ICONS_VERSION} {FOLDERS[folders or folder_choice()]}",
        Setting(INTERFACE, "icon-theme"): f"'{ICONS}{'-dark' if _dark() else '-light'}'",
    }


def pointer() -> Changes:
    return {
        CursorTheme(os.path.join(GLib.get_user_data_dir(), "icons")): CURSORS_VERSION,
        Setting(INTERFACE, "cursor-theme"): f"'{CURSORS}'",
    }


MODULES: dict[str, Callable[[], Changes]] = {
    "botoes": buttons, "fonte": font, "dock": dock, "janelas": windows, "barra": bar,
    "cor": accent, "icones": icons, "seta": pointer,
}

# Canto das janelas de cada estilo; o resto é igual nos três e fica em PRESET.
PRESETS = {"Golden Gate": 20, "Tahoe": 26, "Clássico": 10}
PRESET = {"destaque": "azul", "pastas": "claro", "estilo": "padrao"}

NOTICES = {
    "fonte": "Apps abertos mostram a fonte nova ao serem reabertos; a barra superior, no próximo login.",
    "janelas": "Apps abertos mudam ao serem reabertos. Só apps GTK 4 usam este tema.",
    "barra": "A barra aparece depois de sair da sessão e entrar de novo.",
    "dock": "O aumento dos ícones ao passar o mouse só funciona com a barra superior ligada.",
    "icones": "O estilo tingido só funciona com a barra superior ligada. "
              "Na primeira vez, baixa cerca de 10 MB do projeto MacTahoe, no GitHub. "
              "Para personalizar pastas pelo botão direito, feche e abra o Arquivos.",
    "seta": "Baixa cerca de 10 MB do projeto MacTahoe, no GitHub. "
            "A seta nova aparece quando o ponteiro passa de uma janela para outra.",
}
