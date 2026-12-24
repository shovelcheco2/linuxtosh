import base64
import configparser
import glob
import json
import os
import re
from collections.abc import Callable, Container

import gi

gi.require_version("Pango", "1.0")

from gi.repository import Gio, GLib, Pango  # noqa: E402

from linuxtosh.core import memory
from linuxtosh.core.browsers import browser_profiles
from linuxtosh.core.cursors import NAME as CURSORS, VERSION as CURSORS_VERSION
from linuxtosh.core.engine import Engine, RestoreReport, State
from linuxtosh.core.folders import FOLDERS, SYMBOLS
from linuxtosh.core.icons import NAME as ICONS, VERSION as ICONS_VERSION
from linuxtosh.core.targets import (CommentedJsonKey, CursorTheme, File, IconTheme, JsonKey, JsonListItem, Setting,
                                    ShellExtension, Target, TargetError)

INTERFACE = "org.gnome.desktop.interface"
WINDOWS = "org.gnome.desktop.wm.preferences"
DOCK = "org.gnome.shell.extensions.dash-to-dock"
JUST_PERFECTION = "just-perfection-desktop@just-perfection"

FONT_FAMILY = "Inter Variable"
FONT_FILES = ("InterVariable.ttf", "InterVariable-Italic.ttf")
DATA = os.path.join(os.path.dirname(__file__), "data")
FONT_SOURCE = os.path.join(DATA, "fontes")

EXTENSION = "linuxtosh@shovelcheco2.github.io"
LOCK_EXTENSION = "linuxtosh-bloqueio@shovelcheco2.github.io"
THEME_IMPORT = b'@import url("linuxtosh.css");\n'
FIREFOX_CSS = "toolkit.legacyUserProfileCustomizations.stylesheets"
FIREFOX_CHOICE = re.compile(rb"^\s*user_pref\(\s*[\"']%b[\"']\s*,\s*(true|false)\s*\)"
                            % re.escape(FIREFOX_CSS.encode()), re.MULTILINE)
# Pasta de perfis no $HOME, pasta dentro de ~/.config (para quem já a usa), ID do flatpak e nome do snap.
GECKOS = {
    "Firefox": (".mozilla/firefox", "mozilla/firefox", "org.mozilla.firefox", "firefox"),
    "Thunderbird": (".thunderbird", "thunderbird", "org.mozilla.Thunderbird", "thunderbird"),
    "Zen": (".zen", "zen", "app.zen_browser.zen", None),
    "LibreWolf": (".librewolf", "librewolf/librewolf", "io.gitlab.librewolf-community", None),
    "Floorp": (".floorp", None, "one.ablaze.floorp", None),
    "Waterfox": (".waterfox", None, "net.waterfox.waterfox", None),
}
FLATPAK_THEMES = ("xdg-config/gtk-4.0", "xdg-config/gtk-3.0")

# Golden Gate, Tahoe e as versões do Big Sur ao Sequoia.
RADII = (16, 26, 10)
VSCODE_FOLDERS = ("Code", "Code - Insiders", "Code - OSS", "VSCodium", "VSCodium - Insiders", "Cursor", "Windsurf")
# Só a moldura do sistema segue o tema. As outras três evitam uma segunda barra e deixam os menus num botão.
VSCODE_FRAME = {"window.titleBarStyle": "native", "window.customTitleBarVisibility": "never",
                "window.menuBarVisibility": "compact", "window.menuStyle": "custom"}
# O GTK 3 não tem variáveis CSS: o arquivo dele marca o lugar do raio.
RADIUS = re.compile(rb"(?<=--window-radius: )\d+(?=px)|@RAIO@")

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
# Opacidade do fundo do dock em cada nível; a das outras peças fica em vidro.js.
GLASS = {"solido": "1.0", "quase": "0.85", "translucido": "0.75"}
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
    # A suavização por subpixel deixa franjas coloridas nas letras sobre o vidro.
    changes[Setting(INTERFACE, "font-antialiasing")] = "'grayscale'"
    return changes


def _options(name: str) -> File:
    return File(os.path.join(GLib.get_user_config_dir(), "linuxtosh", name))


def _option(name: str, option: str) -> str | int | None:
    try:
        with open(_options(name).path, encoding="utf-8") as file:
            return json.load(file)[option]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _remembered(option: str, allowed: Container[str | int], default: str | int) -> str | int:
    """A opção que valia antes da última restauração."""
    choice = memory.load().choices.get(option)
    return choice if choice in allowed else default


def _dock_choice(option: str, choices: dict[str, int], remembered: str, default: str) -> str:
    current = _option("dock.json", option)
    return next((name for name, value in choices.items() if value == current),
                None) or _remembered(remembered, choices, default)


def magnify_choice() -> str:
    return _dock_choice("aumento", MAGNIFY, "aumento", "minimo")


def speed_choice() -> str:
    return _dock_choice("duracao", SPEEDS, "velocidade", "normal")


def glass_choice() -> str:
    current = _option("vidro.json", "vidro")
    return current if current in GLASS else _remembered("vidro", GLASS, "quase")


def dock_size(applied: Container[str]) -> int:
    # Com o módulo desligado, o valor em uso é o do sistema, não uma escolha feita aqui.
    if "dock" not in applied:
        return _remembered("tamanho", DOCK_SIZES, DOCK_SIZE)
    return int(Setting(DOCK, "dash-max-icon-size").read() or DOCK_SIZE)


def dock(magnify: str | None = None, size: int = DOCK_SIZE, speed: str | None = None,
         glass: str | None = None) -> Changes:
    options = json.dumps({"aumento": MAGNIFY[magnify or magnify_choice()],
                          "duracao": SPEEDS[speed or speed_choice()]}) + "\n"
    return {
        _options("dock.json"): File.content(options.encode()),
        Setting(DOCK, "dock-position"): "'BOTTOM'",
        Setting(DOCK, "extend-height"): "false",
        Setting(DOCK, "show-apps-at-top"): "true",
        Setting(DOCK, "show-trash"): "true",
        Setting(DOCK, "running-indicator-style"): "'DEFAULT'",
        Setting(DOCK, "custom-theme-shrink"): "true",
        Setting(DOCK, "dash-max-icon-size"): str(size),
        Setting(DOCK, "transparency-mode"): "'FIXED'",
        Setting(DOCK, "background-opacity"): GLASS[glass or glass_choice()],
        Setting(DOCK, "click-action"): "'minimize'",
    }


def _theme_file() -> File:
    return File(os.path.join(GLib.get_user_config_dir(), "gtk-4.0", "linuxtosh.css"))


def window_radius() -> int:
    """O canto do tema aplicado ou, sem ele, o último usado."""
    state = _theme_file().read() or {}
    found = RADIUS.search(base64.b64decode(state.get("conteudo", "")))
    radius = int(found[0]) if found else 0
    return radius if radius in RADII else _remembered("canto", RADII, RADII[0])


def _themed(folder: str, name: str, source: str, radius: int | None) -> Changes:
    """O tema num arquivo só nosso e, no do usuário, apenas a linha que o importa."""
    entry = File(os.path.join(folder, name))
    current = entry.read() or File.content(b"")
    if "link" in current:
        raise TargetError(f"{entry}: é um link, provavelmente de outro tema. Remova-o antes de aplicar")
    css = base64.b64decode(current["conteudo"])
    if not css.startswith(THEME_IMPORT):
        # O CSS só aceita @import antes de qualquer regra.
        css = THEME_IMPORT + css
    with open(os.path.join(DATA, source), "rb") as file:
        rules = RADIUS.sub(b"%d" % (radius or window_radius()), file.read())
    return {File(os.path.join(folder, "linuxtosh.css")): File.content(rules), entry: File.content(css, current["modo"])}


def _flatpak_theme() -> Changes:
    """Cada flatpak tem a própria pasta de configuração e só enxerga o tema com esta permissão de leitura."""
    if not GLib.find_program_in_path("flatpak"):
        return {}
    target = File(os.path.join(GLib.get_user_data_dir(), "flatpak", "overrides", "global"))
    current = target.read() or File.content(b"")
    if "link" in current:
        return {}
    rules = GLib.KeyFile()
    try:
        rules.load_from_bytes(GLib.Bytes.new(base64.b64decode(current["conteudo"])), GLib.KeyFileFlags.KEEP_COMMENTS)
    except GLib.Error as error:
        raise TargetError(f"{target}: não foi possível ler as permissões dos flatpaks") from error
    try:
        folders = list(rules.get_string_list("Context", "filesystems"))
    except GLib.Error:
        folders = []
    listed = {folder.removeprefix("!").split(":")[0] for folder in folders}
    missing = [f"{theme}:ro" for theme in FLATPAK_THEMES if theme not in listed]
    if not missing:
        return {target: current} if current["conteudo"] else {}
    rules.set_string_list("Context", "filesystems", [*folders, *missing])
    return {target: File.content(rules.to_data()[0].encode(), current["modo"])}


def _gtk_themes(config: str, radius: int | None) -> Changes:
    gtk3 = os.path.join(config, "gtk-3.0")
    changes = {**_themed(os.path.join(config, "gtk-4.0"), "gtk.css", "janelas.css", radius),
               **_themed(gtk3, "gtk.css", "janelas-gtk3.css", radius)}
    # O Electron aplica o tamanho do texto do GNOME à barra inteira e separa os botões por 6 px. O GTK 3 trunca frações.
    scale = float(Setting(INTERFACE, "text-scaling-factor").read() or 1)
    circle = round(12 / scale)
    gap = max(round(20 / scale) - 6 - circle, 0)
    margin = round(20 / scale - circle / 2) - gap // 2
    theme = File(os.path.join(gtk3, "linuxtosh.css"))
    css = base64.b64decode(changes[theme]["conteudo"])
    for mark, size in ((b"@CIRCULO@", circle), (b"@ANTES@", gap // 2), (b"@DEPOIS@", gap - gap // 2), (b"@MARGEM@", margin)):
        css = css.replace(mark, b"%d" % size)
    changes[theme] = File.content(css)
    return changes


def windows(radius: int | None = None) -> Changes:
    return {**_gtk_themes(GLib.get_user_config_dir(), radius), **_flatpak_theme()}


def gecko_profiles() -> dict[str, str]:
    """Os perfis do Firefox e dos apps feitos sobre ele, cada um com o nome do app."""
    home = GLib.get_home_dir()
    profiles: dict[str, str] = {}
    for app, (dotted, config, flatpak, snap) in GECKOS.items():
        sandbox = os.path.join(home, ".var", "app", flatpak)
        folders = [os.path.join(home, dotted), os.path.join(sandbox, dotted)]
        if config:
            folders += [os.path.join(GLib.get_user_config_dir(), config), os.path.join(sandbox, "config", config)]
        if snap:
            folders.insert(0, os.path.join(home, "snap", snap, "common", dotted))
        for folder in folders:
            index = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                index.read(os.path.join(folder, "profiles.ini"), encoding="utf-8")
            except (configparser.Error, OSError, UnicodeDecodeError):
                continue
            for name in index.sections():
                path = index[name].get("Path") if name.startswith("Profile") else None
                # O join mantém o caminho dos perfis fora da pasta padrão, que já vem completo.
                if path and os.path.isdir(path := os.path.normpath(os.path.join(folder, path))):
                    profiles.setdefault(path, app)
    return profiles


def available(module: str) -> bool:
    if module == "editores":
        return bool(_editors())
    if module == "firefox":
        return bool(gecko_profiles())
    return module != "navegadores" or bool(browser_profiles())


def _gecko_profile(profile: str, app: str, radius: int | None) -> Changes:
    changes = _themed(os.path.join(profile, "chrome"), "userChrome.css", "firefox.css", radius)
    # Apps feitos sobre o Firefox aplicam o tamanho do texto do GNOME à janela inteira; os outros apps, só às letras.
    theme = File(os.path.join(profile, "chrome", "linuxtosh.css"))
    scale = float(Setting(INTERFACE, "text-scaling-factor").read() or 1)
    css = base64.b64decode(changes[theme]["conteudo"])
    changes[theme] = File.content(css.replace(b"--compensation: 1;", b"--compensation: %.4f;" % (1 / scale)))
    choices = File(os.path.join(profile, "user.js"))
    current = choices.read() or File.content(b"")
    saved = File(os.path.join(profile, "prefs.js")).read() or File.content(b"")
    if "link" in current or "link" in saved:
        raise TargetError(f"{choices.path if 'link' in current else profile}: as preferências são um link. "
                          f"Remova-o antes de aplicar o {app}")
    script = base64.b64decode(current["conteudo"])
    chosen = FIREFOX_CHOICE.findall(script)
    enabled = (chosen or FIREFOX_CHOICE.findall(base64.b64decode(saved["conteudo"])) or [b"false"])[-1] == b"true"
    entry = os.path.join(profile, "chrome", "userChrome.css")
    own = base64.b64decode(changes[File(entry)]["conteudo"]).removeprefix(THEME_IMPORT).strip()
    # O app copia o user.js para o prefs.js, e a preferência continua ligada depois de restaurar.
    # Sem um userChrome.css do usuário isso não muda nada; com um desligado, passaria a valer para sempre.
    if own and not enabled:
        raise TargetError(f"{entry}: já existe, mas está desligado no {app}. "
                          f"Apague-o ou ligue {FIREFOX_CSS} no about:config antes de aplicar")
    if chosen[-1:] != [b"true"]:
        if script and not script.endswith(b"\n"):
            script += b"\n"
        script += f'user_pref("{FIREFOX_CSS}", true);\n'.encode()
    changes[choices] = File.content(script, current["modo"])
    return changes


def firefox(radius: int | None = None) -> Changes:
    profiles = gecko_profiles()
    if not profiles:
        raise TargetError("Nenhum perfil do Firefox ou do Thunderbird foi encontrado. Abra o app uma vez e tente de novo")
    changes: Changes = {}
    for profile, app in profiles.items():
        changes |= _gecko_profile(profile, app, radius)
    return changes


def _obsidian(folder: str) -> Changes:
    path = os.path.join(folder, "obsidian.json")
    vaults = JsonKey(path, ("vaults",), folder).read()
    if vaults is None:
        return {}
    with open(os.path.join(DATA, "obsidian.css"), "rb") as file:
        css = File.content(file.read())
    changes: Changes = {}
    for vault in json.loads(vaults).values():
        # A pasta de configuração pode ter outro nome; workspace.json é a dela no computador.
        for workspace in sorted(glob.glob(os.path.join(glob.escape(vault["path"]), ".*", "workspace.json"))):
            config = os.path.dirname(workspace)
            changes[File(os.path.join(config, "snippets", "linuxtosh.css"))] = css
            appearance = os.path.join(config, "appearance.json")
            changes[JsonListItem(appearance, ("enabledCssSnippets",), folder, "linuxtosh")] = '"linuxtosh"'
    # Os botões do snippet só existem na moldura oculta, a padrão do Obsidian.
    return changes and {**changes, JsonKey(path, ("frame",), folder): None}


def _editors() -> Changes:
    changes: Changes = {}
    sandboxes = glob.glob(os.path.join(GLib.get_home_dir(), ".var", "app", "*", "config"))
    for root in (GLib.get_user_config_dir(), *sorted(sandboxes)):
        changes |= _obsidian(os.path.join(root, "obsidian"))
        for name in VSCODE_FOLDERS:
            if os.path.isdir(folder := os.path.join(root, name)):
                path = os.path.join(folder, "User", "settings.json")
                changes |= {CommentedJsonKey(path, key): json.dumps(value) for key, value in VSCODE_FRAME.items()}
    return changes


def editors() -> Changes:
    changes = _editors()
    if not changes:
        raise TargetError("Nem o VS Code nem o Obsidian foram encontrados. Abra o programa uma vez e tente de novo")
    return changes


def browsers() -> Changes:
    profiles = browser_profiles()
    if not profiles:
        raise TargetError("nenhum perfil do Brave, Chrome, Chromium ou Edge foi encontrado")
    snaps = os.path.join(GLib.get_home_dir(), "snap") + os.sep
    changes: Changes = {}
    for folder, path in profiles:
        # O navegador desliga o tema GTK quando há outro tema ou cor escolhida, e a escolha do usuário fica.
        if JsonKey(path, ("extensions", "theme", "id")).read() not in (None, '""'):
            continue
        changes[JsonKey(path, ("extensions", "theme", "system_theme"), folder)] = "1"
        if folder.startswith(snaps):
            # Dentro do snap o GTK lê a configuração desta pasta, não a do usuário.
            snap = folder.removeprefix(snaps).split(os.sep)[0]
            changes |= _gtk_themes(os.path.join(snaps, snap, "current", ".config"), None)
    if not changes:
        raise TargetError("todos os perfis usam um tema próprio. Volte ao tema padrão no navegador antes de aplicar")
    return changes


def _extension(uuid: str, source: str, names: tuple[str, ...]) -> Changes:
    folder = os.path.join(GLib.get_user_data_dir(), "gnome-shell", "extensions", uuid)
    changes: Changes = {}
    for name in names:
        with open(os.path.join(DATA, source, name), "rb") as file:
            changes[File(os.path.join(folder, name))] = File.content(file.read())
    return changes


def bar(glass: str | None = None) -> Changes:
    changes = _extension(EXTENSION, "extensao", (
        "extension.js", "aumento.js", "central.js", "desfoque.js", "dock.js", "icones.js", "indicadores.js", "menus.js",
        "programas.js", "avancar-symbolic.svg", "central-symbolic.svg", "linuxtosh-symbolic.svg", "pausar-symbolic.svg",
        "tocar-symbolic.svg", "voltar-symbolic.svg", "metadata.json", "stylesheet.css", "telacheia.js",
        "vidro.js"))
    options = json.dumps({"vidro": glass or glass_choice()}) + "\n"
    changes[_options("vidro.json")] = File.content(options.encode())
    # Em tela cheia a barra some, e sem atalho não haveria como voltar. Quem já tem o seu fica com ele.
    fullscreen = Setting("org.gnome.desktop.wm.keybindings", "toggle-fullscreen")
    current = fullscreen.read()
    changes[fullscreen] = "['<Control><Super>f']" if current in ("@as []", "[]", "['']", None) else current
    # Ligada depois do Linuxtosh, ela põe o relógio no centro e mostra o indicador de áreas, a não ser que o usuário
    # tenha escolhido outra coisa nela.
    for key, value in (("clock-menu-position", "1"), ("activities-button", "false")):
        option = Setting("org.gnome.shell.extensions.just-perfection", key, extension=JUST_PERFECTION)
        if not option.uninstalled():
            changes[option] = option.read() or value
    changes[ShellExtension(EXTENSION)] = "ligada"
    return changes


def lock() -> Changes:
    return {**_extension(LOCK_EXTENSION, "bloqueio", ("extension.js", "metadata.json", "stylesheet.css")),
            ShellExtension(LOCK_EXTENSION): "ligada"}


def _dark() -> bool:
    return Gio.Settings.new(INTERFACE).get_string("color-scheme") == "prefer-dark"


def accent_choice(applied: Container[str]) -> str:
    if "cor" not in applied:
        return _remembered("destaque", ACCENTS, "azul")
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
    return next((name for name, value in FOLDERS.items() if value == color), None) or _remembered("pastas", FOLDERS, "claro")


def _folder_menu() -> tuple[File, State]:
    with open(os.path.join(DATA, "pastas.py"), encoding="utf-8") as file:
        code = file.read()
    code = code.replace('"@CORES@"', repr(["geral", *FOLDERS])).replace('"@SIMBOLOS@"', repr(["nenhum", *SYMBOLS]))
    path = os.path.join(GLib.get_user_data_dir(), "nautilus-python", "extensions", "linuxtosh_pastas.py")
    return File(path), File.content(code.encode())


def style_choice() -> str:
    current = _option("icones.json", "estilo")
    return current if current in ICON_STYLES else _remembered("estilo", ICON_STYLES, "padrao")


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
    "cor": accent, "icones": icons, "seta": pointer, "firefox": firefox, "navegadores": browsers,
    "editores": editors, "bloqueio": lock,
}


def restore(engine: Engine, module: str | None = None,
            overwrite: Callable[[Target], bool] = lambda target: False) -> RestoreReport:
    """Desfaz e guarda o que estava em uso. Se não for possível guardar, nada é desfeito."""
    entries = engine.registry.load()
    if not entries:
        return RestoreReport()
    saved = memory.load()
    applied = {entry.module for entry in entries.values()}
    if module is None:
        kept = saved.modules if saved.partial else []
        saved.modules = [name for name in MODULES if name in applied or name in kept]
    elif not saved.partial:
        saved.modules = [name for name in saved.modules if name != module]
    choices = {"canto": window_radius(), "destaque": accent_choice(applied), "pastas": folder_choice(),
               "estilo": style_choice(), "vidro": glass_choice(), "tamanho": dock_size(applied),
               "aumento": magnify_choice(), "velocidade": speed_choice()}
    if saved.partial:
        # Estes dois leem o sistema: se a tentativa anterior já os desfez, vale o que ela guardou.
        for option, target in (("destaque", Setting(INTERFACE, "accent-color")),
                               ("tamanho", Setting(DOCK, "dash-max-icon-size"))):
            if target not in entries:
                choices[option] = saved.choices.get(option, choices[option])
    saved.choices = choices
    if module is None:
        saved.partial = True
    memory.save(saved)
    report = engine.restore(module, overwrite)
    if saved.partial and not engine.registry.load():
        saved.partial = False
        memory.save(saved)
    return report


def restored_modules(engine: Engine) -> list[str]:
    """Os módulos que a última restauração completa desligou e que ainda não voltaram."""
    applied = {entry.module for entry in engine.registry.load().values()}
    return [name for name in MODULES if name in memory.load().modules and name not in applied]


# Canto das janelas de cada estilo; o resto é igual nos três e fica em PRESET.
PRESETS = {"Golden Gate": 16, "Tahoe": 26, "Clássico": 10}
PRESET = {"destaque": "azul", "pastas": "claro", "estilo": "padrao"}

NOTICES = {
    "fonte": "Apps abertos mostram a fonte nova ao serem reabertos; a barra superior, no próximo login.",
    "janelas": "Apps abertos mudam ao serem reabertos. Apps GTK 3 e GTK 4 usam este tema. "
               "Os flatpaks ganham permissão para ler as pastas do tema.",
    "firefox": "O Firefox, o Thunderbird e os navegadores parecidos mudam ao serem fechados e abertos de novo. "
               "Vale para todos os perfis.",
    "editores": "Feche o Obsidian antes de aplicar ou desfazer: os botões dele vêm de um arquivo gravado em cada cofre, que "
                "só vale no Linux. No VS Code, as cores vêm do módulo Janelas, os menus ficam no botão de três linhas e a "
                "busca do topo some (Ctrl+P continua).",
    "barra": "A barra aparece depois de sair da sessão e entrar de novo. Com ela na tela, o vidro muda na hora.",
    "bloqueio": "Vale depois de sair da sessão e entrar de novo. A tela de login, ao ligar o computador, não muda.",
    "dock": "O aumento dos ícones ao passar o mouse só funciona com a barra superior ligada.",
    "icones": "O estilo tingido só funciona com a barra superior ligada. "
              "Na primeira vez, baixa cerca de 10 MB do projeto MacTahoe, no GitHub. "
              "Para personalizar pastas pelo botão direito, feche e abra o Arquivos.",
    "navegadores": "Só dá para aplicar ou desfazer com os navegadores e os apps web fechados. Os botões vêm do módulo "
                   "Janelas, que precisa estar ligado. Perfis com tema ou cor própria ficam como estão.",
    "seta": "Baixa cerca de 10 MB do projeto MacTahoe, no GitHub. "
            "A seta nova aparece quando o ponteiro passa de uma janela para outra.",
}
