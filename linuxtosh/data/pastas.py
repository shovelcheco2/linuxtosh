import os
import stat

from gi.repository import Adw, Gio, GLib, GObject, Gtk, Nautilus

COLORS = "@CORES@"
SYMBOLS = "@SIMBOLOS@"
ATTRIBUTE = "metadata::custom-icon-name"
PREFIX = "folder-linuxtosh-"
DEFAULT = ("geral", "nenhum")
SYMBOL_NAMES = {"coracao": "Coração", "codigo": "Código", "video": "Vídeo", "musica": "Música", "saude": "Saúde",
                "grafico": "Gráfico"}


def _current(folder: Gio.File) -> tuple[str, str]:
    try:
        name = folder.query_info(ATTRIBUTE, Gio.FileQueryInfoFlags.NONE, None).get_attribute_as_string(ATTRIBUTE) or ""
    except GLib.Error:
        return DEFAULT
    color, _, symbol = name.removeprefix(PREFIX).partition("-")
    return (color, symbol) if name.startswith(PREFIX) and color in COLORS and symbol in SYMBOLS else DEFAULT


def _save(folder: Gio.File, choice: tuple[str, str]) -> None:
    if choice == DEFAULT:
        folder.set_attribute(ATTRIBUTE, Gio.FileAttributeType.INVALID, None, Gio.FileQueryInfoFlags.NONE, None)
    else:
        folder.set_attribute_string(ATTRIBUTE, PREFIX + "-".join(choice), Gio.FileQueryInfoFlags.NONE, None)
    # O Arquivos não percebe a troca sozinho; regravar a mesma permissão avisa sem mudar a data da pasta.
    path = folder.get_path()
    os.chmod(path, stat.S_IMODE(os.stat(path).st_mode))


class FolderDialog(Adw.Dialog):
    def __init__(self, folders: list[Gio.File]) -> None:
        super().__init__(title="Personalizar pasta", content_width=420)
        self.folders = folders
        self.color, self.symbol = _current(folders[0])
        self.preview = Gtk.Image(pixel_size=112)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=6, margin_bottom=24,
                      margin_start=24, margin_end=24)
        box.append(self.preview)
        name = folders[0].get_basename() if len(folders) == 1 else f"{len(folders)} pastas"
        box.append(Gtk.Label(label=name, css_classes=["title-3"], ellipsize=3))
        self.color_buttons = self._choices(box, "Cor", COLORS, self._on_color, 10)
        self.symbol_buttons = self._choices(box, "Símbolo", SYMBOLS, self._on_symbol, 9)
        self.reset = Gtk.Button(label="Voltar ao padrão", halign=Gtk.Align.CENTER, margin_top=6)
        self.reset.connect("clicked", self._on_reset)
        box.append(self.reset)
        self.toasts = Adw.ToastOverlay(child=box)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self._show()

    def _choices(self, box: Gtk.Box, title: str, names: list[str], callback,
                 columns: int) -> dict[str, Gtk.ToggleButton]:
        box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
        grid = Gtk.Grid(column_homogeneous=True, row_spacing=4, column_spacing=2)
        buttons: dict[str, Gtk.ToggleButton] = {}
        for index, name in enumerate(names):
            icon = f"{PREFIX}{name}-nenhum" if names is COLORS else f"{PREFIX}geral-{name}"
            label = SYMBOL_NAMES.get(name, name.capitalize())
            button = Gtk.ToggleButton(child=Gtk.Image(icon_name=icon, pixel_size=32), tooltip_text=label,
                                      group=next(iter(buttons.values()), None), css_classes=["flat"])
            button.update_property([Gtk.AccessibleProperty.LABEL], [label])
            button.connect("clicked", callback, name)
            buttons[name] = button
            grid.attach(button, index % columns, index // columns, 1, 1)
        box.append(grid)
        return buttons

    def _show(self) -> None:
        self.preview.set_from_icon_name(f"{PREFIX}{self.color}-{self.symbol}")
        self.color_buttons[self.color].set_active(True)
        self.symbol_buttons[self.symbol].set_active(True)
        self.reset.set_sensitive((self.color, self.symbol) != DEFAULT)

    def _on_color(self, _button: Gtk.Button, name: str) -> None:
        self._choose(name, self.symbol)

    def _on_symbol(self, _button: Gtk.Button, name: str) -> None:
        self._choose(self.color, name)

    def _on_reset(self, _button: Gtk.Button) -> None:
        self._choose(*DEFAULT)

    def _choose(self, color: str, symbol: str) -> None:
        self.color, self.symbol = color, symbol
        self._show()
        try:
            for folder in self.folders:
                _save(folder, (color, symbol))
        except (GLib.Error, OSError):
            self.toasts.add_toast(Adw.Toast(title="Não foi possível mudar esta pasta"))


class FolderMenu(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files: list[Nautilus.FileInfo]) -> list[Nautilus.MenuItem]:
        folders = [file.get_location() for file in files]
        if not files or not all(file.is_directory() and folder.get_path() for file, folder in zip(files, folders)):
            return []
        item = Nautilus.MenuItem(name="Linuxtosh::Pasta", label="Personalizar pasta…")
        item.connect("activate", lambda _item: FolderDialog(folders).present(
            Gio.Application.get_default().get_active_window()))
        return [item]
