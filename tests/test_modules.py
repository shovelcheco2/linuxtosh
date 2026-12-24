import ast
import json
import os
import re
import shutil
from xml.etree import ElementTree
import subprocess
import tempfile
from contextlib import contextmanager

import pytest
from gi.repository import GdkPixbuf, GLib

import linuxtosh.modules
from linuxtosh.cli import main
from linuxtosh.core.cursors import NAME as CURSORS
from linuxtosh.core.engine import describe
from linuxtosh.core.icons import WINDOW_BUTTONS
from linuxtosh.core.folders import icon_name
from linuxtosh.core.targets import File, IconTheme, JsonKey, Setting, ShellExtension, TargetError
from linuxtosh.modules import (DOCK, FIREFOX_CSS, FOLDERS, INTERFACE, JUST_PERFECTION, MODULES, WINDOWS, _options, available, bar, browsers, dock,
                               dock_size, firefox, gecko_profiles, folder_choice, font, glass_choice, icons,
                               magnify_choice, pointer, speed_choice, style_choice, window_radius, windows, lock)


@pytest.fixture(autouse=True)
def fake_icons(monkeypatch):
    def install(theme):
        main, light, dark = theme._folders()
        for folder in (main, light, dark):
            os.makedirs(os.path.join(folder, "places", "scalable"))
        os.makedirs(os.path.join(main, "apps", "scalable"))
        for folder in (main, light, dark):
            write(os.path.join(folder, "index.theme"), "[Icon Theme]\nDirectories=actions/symbolic\n")
        for folder in (main, dark):
            for button in WINDOW_BUTTONS:
                write(os.path.join(folder, "actions", "symbolic", f"window-{button}-symbolic.svg"),
                      '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><path d="M4 4h8v8H4z"/></svg>')
            os.symlink("window-close-symbolic.svg", os.path.join(folder, "actions", "symbolic", "close-symbolic.svg"))
        for name, color in (("molde", "#006efd"), ("original", "#7cc1ea")):
            os.makedirs(os.path.join(main, ".pastas", name))
            with open(os.path.join(main, ".pastas", name, "folder.svg"), "w") as file:
                file.write(f"<svg fill='{color}'></svg>")

    monkeypatch.setattr(IconTheme, "_install", install)
    monkeypatch.setattr("linuxtosh.core.icons._refresh_cache", lambda _folder: None)


@pytest.fixture(autouse=True)
def fake_cursors(monkeypatch):
    @contextmanager
    def download(root):
        os.makedirs(root, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as source:
            os.makedirs(os.path.join(source, "cursors", "dist", "cursors"))
            with open(os.path.join(source, "cursors", "dist", "cursors", "left_ptr"), "w"):
                pass
            yield source

    monkeypatch.setattr("linuxtosh.core.cursors.download", download)


@pytest.fixture
def gtk_css():
    path = os.path.join(os.environ["XDG_CONFIG_HOME"], "gtk-4.0", "gtk.css")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    yield path
    os.unlink(path)
    os.rmdir(os.path.dirname(path))


@pytest.fixture
def vscode_folder():
    folder = os.path.join(os.environ["XDG_CONFIG_HOME"], "Code")
    os.makedirs(folder)
    yield folder
    shutil.rmtree(folder)


@pytest.fixture
def firefox_profile():
    root = os.path.join(os.environ["HOME"], "snap", "firefox", "common", ".mozilla", "firefox")
    profile = os.path.join(root, "teste.default")
    os.makedirs(profile)
    with open(os.path.join(root, "profiles.ini"), "w") as file:
        file.write("[Profile1]\nName=apagado\nIsRelative=1\nPath=apagado\n\n"
                   "[Profile0]\nName=100%\nIsRelative=1\nPath=teste.default\n")
    yield profile
    shutil.rmtree(os.path.join(os.environ["HOME"], "snap"))


def make_browser(folder, *profiles, preferences="{}"):
    write(os.path.join(folder, "Local State"), "{}")
    for profile in profiles or ["Default"]:
        write(os.path.join(folder, profile, "Preferences"), preferences)
    return folder


def theme_key(folder, profile="Default"):
    return JsonKey(os.path.join(folder, profile, "Preferences"), ("extensions", "theme", "system_theme"), folder)


@pytest.fixture
def browser():
    yield make_browser(os.path.join(os.environ["XDG_CONFIG_HOME"], "BraveSoftware", "Brave-Browser"))
    shutil.rmtree(os.path.join(os.environ["XDG_CONFIG_HOME"], "BraveSoftware"))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(text)


def read(path):
    with open(path) as file:
        return file.read()


@pytest.mark.parametrize("module", MODULES)
def test_apply_twice_and_restore(engine, module, firefox_profile, browser, vscode_folder):
    if module == "dock" and DOCK not in subprocess.check_output(["gsettings", "list-schemas"], text=True):
        pytest.skip("sem o dock do Ubuntu")
    before = subprocess.check_output(["dconf", "dump", "/"])
    assert engine.apply(module, MODULES[module]())
    assert engine.apply(module, MODULES[module]()) == []
    assert engine.restore().complete
    assert subprocess.check_output(["dconf", "dump", "/"]) == before


def test_font_keeps_size_and_weight():
    name, title = Setting(INTERFACE, "font-name"), Setting(WINDOWS, "titlebar-font")
    name.write("'Ubuntu Sans 13'")
    title.write("'Ubuntu Sans Bold 9'")
    try:
        changes = font()
    finally:
        name.write(None)
        title.write(None)
    assert "Inter Variable" in changes[name] and changes[name].endswith(" 13'")
    assert "Bold" in changes[title] and changes[title].endswith(" 9'")


def test_registry_does_not_store_the_font(engine):
    engine.apply("fonte", MODULES["fonte"]())
    assert any(isinstance(target, File) for target in engine.registry.load())
    with open(engine.registry.path) as file:
        assert len(file.read()) < 10_000
    engine.restore()


def test_windows_keep_user_css(engine, gtk_css):
    original = b"label { color: red; }\n"
    with open(gtk_css, "wb") as file:
        file.write(original)
    os.chmod(gtk_css, 0o600)
    engine.apply("janelas", windows())
    with open(gtk_css, "rb") as file:
        assert file.read() == b'@import url("linuxtosh.css");\n' + original
    assert engine.apply("janelas", windows()) == []
    assert engine.restore().complete
    with open(gtk_css, "rb") as file:
        assert file.read() == original
    assert os.stat(gtk_css).st_mode & 0o777 == 0o600
    assert os.listdir(os.path.dirname(gtk_css)) == ["gtk.css"]


def test_windows_theme_gtk3_and_keep_its_css(engine, gtk_css):
    folder = os.path.join(os.environ["XDG_CONFIG_HOME"], "gtk-3.0")
    path = os.path.join(folder, "gtk.css")
    write(path, "label { color: red; }\n")
    write(gtk_css, "")
    try:
        engine.apply("janelas", windows(26))
        assert read(path) == '@import url("linuxtosh.css");\nlabel { color: red; }\n'
        theme = read(os.path.join(folder, "linuxtosh.css"))
        assert "border-radius: 26px 26px 0 0;" in theme and "@RAIO@" not in theme
        assert engine.restore().complete
        assert read(path) == "label { color: red; }\n"
        assert os.listdir(folder) == ["gtk.css"]
    finally:
        shutil.rmtree(folder)


def test_windows_refuse_linked_css(gtk_css):
    os.symlink("/outro/tema/gtk.css", gtk_css)
    with pytest.raises(TargetError):
        windows()


def test_flatpaks_read_the_theme_and_keep_other_rules(engine, monkeypatch):
    monkeypatch.setattr(GLib, "find_program_in_path", lambda _name: "/usr/bin/flatpak")
    path = os.path.join(os.environ["XDG_DATA_HOME"], "flatpak", "overrides", "global")
    original = "[Context]\nfilesystems=~/Fotos;\nsockets=!x11;\n"
    write(path, original)
    try:
        engine.apply("janelas", windows())
        assert "filesystems=~/Fotos;xdg-config/gtk-4.0:ro;xdg-config/gtk-3.0:ro;" in read(path) and "sockets=!x11;" in read(path)
        assert engine.apply("janelas", windows()) == []
        assert engine.restore().complete
        assert read(path) == original
        write(path, "[Context]\nfilesystems=!xdg-config/gtk-4.0;xdg-config/gtk-3.0;\n")
        assert File(path).read() == windows()[File(path)]
    finally:
        shutil.rmtree(os.path.join(os.environ["XDG_DATA_HOME"], "flatpak"))


def test_firefox_without_profile_changes_nothing(engine, capsys):
    assert not available("firefox") and available("janelas")
    assert main(["linuxtosh", "aplicar", "firefox"]) == 1
    assert "perfil do Firefox" in capsys.readouterr().err
    assert engine.registry.load() == {}
    assert not os.path.exists(os.path.join(os.environ["HOME"], "snap"))


def test_firefox_leaves_clean_profile_clean(engine, firefox_profile):
    assert list(gecko_profiles()) == [firefox_profile] and available("firefox")
    engine.apply("firefox", firefox(10))
    assert sorted(os.listdir(os.path.join(firefox_profile, "chrome"))) == ["linuxtosh.css", "userChrome.css"]
    assert "--window-radius: 10px" in read(os.path.join(firefox_profile, "chrome", "linuxtosh.css"))
    assert read(os.path.join(firefox_profile, "user.js")) == f'user_pref("{FIREFOX_CSS}", true);\n'
    assert engine.restore().complete
    assert os.listdir(firefox_profile) == []


def test_firefox_size_does_not_follow_the_text(engine, firefox_profile):
    size = Setting(INTERFACE, "text-scaling-factor")
    before = size.read()
    size.write("0.5")
    try:
        engine.apply("firefox", firefox())
        assert "--compensation: 2.0000;" in read(os.path.join(firefox_profile, "chrome", "linuxtosh.css"))
        assert engine.preview("firefox", firefox()) == []
    finally:
        size.write(before)


@pytest.mark.parametrize("app, folder", [
    ("Thunderbird", ".config/thunderbird"), ("Thunderbird", "snap/thunderbird/common/.thunderbird"),
    ("Zen", ".var/app/app.zen_browser.zen/.zen"), ("LibreWolf", ".config/librewolf/librewolf"),
    ("LibreWolf", ".var/app/io.gitlab.librewolf-community/.librewolf"), ("Floorp", ".floorp"),
    ("Waterfox", ".var/app/net.waterfox.waterfox/.waterfox")])
def test_firefox_reaches_the_apps_built_on_it(engine, app, folder):
    # XDG_CONFIG_HOME dos testes fica fora do $HOME.
    home, config = os.environ["HOME"], os.environ["XDG_CONFIG_HOME"]
    root = os.path.join(config, folder[8:]) if folder.startswith(".config/") else os.path.join(home, folder)
    profile = os.path.join(root, "teste.default")
    os.makedirs(profile)
    write(os.path.join(root, "profiles.ini"), "[Profile0]\nName=x\nIsRelative=1\nPath=teste.default\n")
    try:
        assert gecko_profiles() == {profile: app}
        engine.apply("firefox", firefox())
        assert sorted(os.listdir(os.path.join(profile, "chrome"))) == ["linuxtosh.css", "userChrome.css"]
        assert engine.restore().complete
        assert os.listdir(profile) == []
    finally:
        shutil.rmtree(root)


def test_firefox_keeps_user_files(engine, firefox_profile):
    chrome, choices = (os.path.join(firefox_profile, name) for name in ("chrome/userChrome.css", "user.js"))
    write(chrome, "#nav-bar { color: red; }")
    write(choices, 'user_pref("a.b", 1);')
    write(os.path.join(firefox_profile, "prefs.js"), f'user_pref("{FIREFOX_CSS}", true);\n')
    engine.apply("firefox", firefox())
    assert read(chrome) == '@import url("linuxtosh.css");\n#nav-bar { color: red; }'
    assert read(choices) == f'user_pref("a.b", 1);\nuser_pref("{FIREFOX_CSS}", true);\n'
    assert engine.apply("firefox", firefox()) == []
    assert engine.restore().complete
    assert read(chrome) == "#nav-bar { color: red; }" and read(choices) == 'user_pref("a.b", 1);'


@pytest.mark.parametrize("choice", ["",
                                    f'// user_pref("{FIREFOX_CSS}", true);\n',
                                    f'user_pref("{FIREFOX_CSS}", false);\n'])
def test_firefox_does_not_wake_disabled_css(firefox_profile, choice):
    write(os.path.join(firefox_profile, "chrome", "userChrome.css"), "#nav-bar { color: red; }")
    write(os.path.join(firefox_profile, "user.js"), choice)
    with pytest.raises(TargetError, match="desligado"):
        firefox()


def test_firefox_refuses_linked_css(firefox_profile):
    os.mkdir(os.path.join(firefox_profile, "chrome"))
    os.symlink("/outro/tema.css", os.path.join(firefox_profile, "chrome", "userChrome.css"))
    with pytest.raises(TargetError):
        firefox()


def test_windows_remember_radius(engine, gtk_css):
    engine.apply("janelas", windows(10))
    assert window_radius() == 10
    assert engine.apply("janelas", windows()) == []
    engine.apply("janelas", windows(26))
    assert window_radius() == 26
    assert engine.restore().complete
    assert window_radius() == 16
    open(gtk_css, "w").close()


def test_extension_keeps_the_others(engine):
    enabled, disabled = (Setting("org.gnome.shell", f"{name}-extensions") for name in ("enabled", "disabled"))
    enabled.write("['antes@x']")
    disabled.write("['nova@x', 'fora@x']")
    target = ShellExtension("nova@x")
    engine.apply("barra", {target: "ligada"})
    assert target.read() == "ligada"
    assert enabled.strings() == ["antes@x", "nova@x"] and disabled.strings() == ["fora@x"]
    enabled.write("['antes@x', 'nova@x', 'depois@x']")
    assert engine.restore().complete
    assert enabled.strings() == ["antes@x", "depois@x"]
    enabled.write(None)
    disabled.write(None)


@pytest.fixture
def just_perfection():
    folder = os.path.join(os.environ["XDG_DATA_HOME"], "gnome-shell", "extensions", JUST_PERFECTION)
    os.makedirs(os.path.join(folder, "schemas"))
    schema = "org.gnome.shell.extensions.just-perfection"
    write(os.path.join(folder, "schemas", f"{schema}.gschema.xml"),
          f'<schemalist><schema id="{schema}" path="/org/gnome/shell/extensions/just-perfection/">'
          '<key type="b" name="activities-button"><default>true</default></key>'
          '<key type="i" name="clock-menu-position"><default>0</default></key></schema></schemalist>')
    subprocess.run(["glib-compile-schemas", os.path.join(folder, "schemas")], check=True)
    clock, spaces = (Setting(schema, key, extension=JUST_PERFECTION)
                     for key in ("clock-menu-position", "activities-button"))
    yield folder, clock, spaces
    if os.path.exists(folder):
        clock.write(None)
        spaces.write(None)
        shutil.rmtree(folder)


def test_bar_fits_just_perfection_and_gives_it_back(engine, just_perfection):
    _, clock, spaces = just_perfection
    engine.apply("barra", bar())
    assert (clock.read(), spaces.read()) == ("1", "false")
    assert engine.apply("barra", bar()) == []
    assert engine.restore().complete
    assert (clock.read(), spaces.read()) == (None, None)


def test_bar_respects_choices_made_in_just_perfection(engine, just_perfection):
    _, clock, spaces = just_perfection
    clock.write("2")
    engine.apply("barra", bar())
    assert (clock.read(), spaces.read()) == ("2", "false")
    assert engine.restore().complete
    assert (clock.read(), spaces.read()) == ("2", None)


def test_bar_survives_just_perfection_being_removed(engine, just_perfection):
    folder, clock, spaces = just_perfection
    engine.apply("barra", bar())
    clock.write(None)
    spaces.write(None)
    shutil.rmtree(folder)
    assert engine.apply("barra", bar()) == []
    assert engine.restore().complete


def test_folder_color_changes_and_is_remembered(engine):
    folder = os.path.join(os.environ["XDG_DATA_HOME"], "icons")
    drawing = os.path.join(folder, "Linuxtosh-dark", "places", "scalable", "folder.svg")
    for choice in ("rosa", "verde", "claro"):
        engine.apply("icones", icons(choice))
        assert folder_choice() == choice
        assert engine.apply("icones", icons()) == []
        with open(drawing) as file:
            assert (FOLDERS[choice] if choice != "claro" else "#7cc1ea") in file.read()
    assert engine.restore().complete
    assert not [name for name in os.listdir(folder) if name.startswith("Linuxtosh")]


def test_foreign_icon_theme_is_not_touched(engine):
    folder = os.path.join(os.environ["XDG_DATA_HOME"], "icons", "Linuxtosh")
    os.makedirs(folder)
    with pytest.raises(TargetError):
        engine.apply("icones", icons("azul"))
    os.rmdir(folder)


def test_files_icon_follows_folder_color_and_old_install_is_repainted(engine):
    root = os.path.join(os.environ["XDG_DATA_HOME"], "icons", "Linuxtosh")
    tile, marker = os.path.join(root, "apps", "scalable", "file-manager.svg"), os.path.join(root, ".linuxtosh")
    engine.apply("icones", icons("rosa"))
    ElementTree.parse(tile)
    with open(marker) as file:
        old = re.sub(r"\.\d+ ", " ", file.read())
    with open(marker, "w") as file:
        file.write(old)
    os.remove(tile)
    engine.apply("icones", icons())
    with open(tile) as file:
        assert FOLDERS["rosa"] in file.read()


def test_qt_gets_colored_buttons_and_gtk_keeps_the_glyph(engine):
    themes = os.path.join(os.environ["XDG_DATA_HOME"], "icons")
    for theme in ("Linuxtosh", "Linuxtosh-light", "Linuxtosh-dark"):
        shutil.rmtree(os.path.join(themes, theme), ignore_errors=True)
    engine.apply("icones", icons())
    engine.apply("icones", icons("rosa"))
    for theme in ("Linuxtosh", "Linuxtosh-light", "Linuxtosh-dark"):
        root = os.path.join(themes, theme)
        index = read(os.path.join(root, "index.theme"))
        assert index.count("[janela/16@2x]") == 1
        for button, color in WINDOW_BUTTONS.items():
            name = f"window-{button}-symbolic"
            assert f"rgb({color})" in read(os.path.join(root, "janela", "16@1x", name + ".svg"))
            assert not os.path.exists(os.path.join(root, "actions", "symbolic", name + ".svg"))
            for directory, size in (("16@1x", 16), ("16@2x", 32), ("64@1x", 64)):
                png = GdkPixbuf.Pixbuf.new_from_file(os.path.join(root, "janela", directory, name + ".symbolic.png"))
                assert png.get_width() == size
                assert max(png.get_pixels()[0::4]) == 0 and max(png.get_pixels()[3::4]) > 0
    for theme in ("Linuxtosh", "Linuxtosh-dark"):
        assert "<path" in read(os.path.join(themes, theme, "actions", "symbolic", "close-symbolic.svg"))
    assert engine.restore(overwrite=lambda _target: True).complete
    assert not os.path.exists(os.path.join(themes, "Linuxtosh-dark"))


def test_magnify_is_remembered_and_broken_file_is_ignored(engine):
    options = _options("dock.json")
    for choice in ("grande", "desligado"):
        engine.apply("dock", {options: dock(choice)[options]})
        assert magnify_choice() == choice
        assert engine.apply("dock", {options: dock()[options]}) == []
    with open(options.path, "w") as file:
        file.write("[")
    assert magnify_choice() == "minimo"
    assert engine.restore(overwrite=lambda _target: True).complete
    assert not os.path.exists(options.path)


def test_glass_is_remembered_and_reaches_the_dock(engine):
    options, opacity = _options("vidro.json"), Setting(DOCK, "background-opacity")
    assert glass_choice() == "quase"
    assert dock()[opacity] == "0.85"
    for choice, value in (("solido", "1.0"), ("translucido", "0.75")):
        engine.apply("barra", {options: bar(choice)[options]})
        assert glass_choice() == choice
        assert bar()[options] == bar(choice)[options]
        assert dock()[opacity] == value
    with open(options.path, "w") as file:
        file.write('{"vidro": "fosco"}')
    assert glass_choice() == "quase"
    assert engine.restore(overwrite=lambda _target: True).complete
    assert not os.path.exists(options.path)


@pytest.mark.parametrize("folder, module", [("extensao", bar), ("bloqueio", lock)])
def test_every_extension_script_is_installed(folder, module):
    source = os.path.join(os.path.dirname(linuxtosh.modules.__file__), "data", folder)
    installed = {os.path.basename(target.path) for target in module() if isinstance(target, File)}
    assert set(os.listdir(source)) <= installed


def test_lock_extension_only_runs_while_locked():
    path = os.path.join(os.path.dirname(linuxtosh.modules.__file__), "data", "bloqueio", "metadata.json")
    with open(path, encoding="utf-8") as file:
        metadata = json.load(file)
    assert metadata["session-modes"] == ["unlock-dialog"]
    assert ShellExtension(metadata["uuid"]) in lock()


def test_dock_size_is_kept_when_only_the_magnify_changes():
    if DOCK not in subprocess.check_output(["gsettings", "list-schemas"], text=True):
        pytest.skip("sem o dock do Ubuntu")
    assert main(["linuxtosh", "aplicar", "dock", "--tamanho", "32", "--velocidade", "lenta"]) == 0
    assert main(["linuxtosh", "aplicar", "dock", "--aumento", "grande"]) == 0
    assert (dock_size({"dock"}), magnify_choice(), speed_choice()) == (32, "grande", "lenta")


def test_custom_folders_have_every_icon_and_leave_with_the_module(engine):
    places = os.path.join(os.environ["XDG_DATA_HOME"], "icons", "Linuxtosh-dark", "places", "scalable")
    menu = os.path.join(os.environ["XDG_DATA_HOME"], "nautilus-python", "extensions", "linuxtosh_pastas.py")
    if os.path.exists(menu):
        os.remove(menu)
    engine.apply("icones", icons("rosa"))
    with open(menu, encoding="utf-8") as file:
        lists = {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(file.read()).body
                 if isinstance(node, ast.Assign) and node.targets[0].id in ("COLORS", "SYMBOLS")}
    for color in lists["COLORS"]:
        for symbol in lists["SYMBOLS"]:
            ElementTree.parse(os.path.join(places, icon_name(color, symbol) + ".svg"))
    with open(os.path.join(places, icon_name("geral", "nenhum") + ".svg")) as file:
        assert FOLDERS["rosa"] in file.read()
    assert engine.restore().complete
    assert not os.path.exists(menu)


def test_icon_style_is_kept_when_only_the_folders_change(engine):
    engine.apply("icones", icons(style="tingido"))
    engine.apply("icones", icons("verde"))
    assert (folder_choice(), style_choice()) == ("verde", "tingido")


def test_pointer_comes_from_the_origin_and_leaves_no_trace(engine):
    before = Setting(INTERFACE, "cursor-theme").read()
    folder = os.path.join(os.environ["XDG_DATA_HOME"], "icons", CURSORS)
    assert all(describe(step.target, step.desired) for step in engine.preview("seta", pointer()))
    engine.apply("seta", pointer())
    assert os.path.exists(os.path.join(folder, "cursors", "left_ptr"))
    assert Setting(INTERFACE, "cursor-theme").read() == f"'{CURSORS}'"
    assert not engine.preview("seta", pointer())
    assert engine.restore().complete
    assert not os.path.exists(folder)
    assert Setting(INTERFACE, "cursor-theme").read() == before


def test_browsers_are_found_in_every_package(browser, tmp_path):
    home, data = os.environ["HOME"], os.environ["XDG_DATA_HOME"]
    flatpak = make_browser(os.path.join(home, ".var/app/com.google.Chrome/config/google-chrome"),
                           "Default", "Profile 1", "System Profile", "Guest Profile")
    snap = make_browser(os.path.join(home, "snap/chromium/common/chromium"))
    launcher = make_browser(str(tmp_path / "app web"))
    loose = make_browser(os.path.join(data, "apps", "mensagens"))
    make_browser(os.path.join(os.environ["XDG_CONFIG_HOME"], "vivaldi"))
    write(os.path.join(data, "applications", "app.desktop"), f'[Desktop Entry]\nExec=chrome "--user-data-dir={launcher}/"\n')
    write(os.path.join(data, "applications", "ruim.desktop"), '[Desktop Entry]\nExec=chrome "\n')
    try:
        changes = browsers()
        assert {target for target in changes if isinstance(target, JsonKey)} == {
            theme_key(browser), theme_key(flatpak), theme_key(flatpak, "Profile 1"), theme_key(snap),
            theme_key(launcher), theme_key(loose)}
        assert [target.path for target in changes if isinstance(target, File)] == [
            os.path.join(home, "snap/chromium/current/.config", folder, name)
            for folder in ("gtk-4.0", "gtk-3.0") for name in ("linuxtosh.css", "gtk.css")]
    finally:
        for folder in (os.path.join(home, ".var"), os.path.join(home, "snap"), os.path.join(data, "apps"),
                       os.path.join(data, "applications"), os.path.join(os.environ["XDG_CONFIG_HOME"], "vivaldi")):
            shutil.rmtree(folder)


def test_browsers_with_own_theme_are_left_alone(browser):
    make_browser(browser, "Profile 1", preferences='{"extensions": {"theme": {"id": "abc"}}}')
    assert list(browsers()) == [theme_key(browser)]
    make_browser(browser, preferences='{"extensions": {"theme": {"id": "user_color_theme_id"}}}')
    with pytest.raises(TargetError, match="tema próprio"):
        browsers()


def test_browser_removed_after_apply_leaves_the_registry(engine, browser):
    make_browser(browser, "Default", "Profile 1")
    engine.apply("navegadores", browsers())
    shutil.rmtree(os.path.join(browser, "Profile 1"))
    assert engine.apply("navegadores", browsers()) == []
    assert list(engine.registry.load()) == [theme_key(browser)]
    assert engine.restore().complete


def test_open_browsers_are_named(engine, browser, capsys):
    os.symlink("computador-2", os.path.join(browser, "SingletonLock"))
    with open(os.path.join(browser, "aberto"), "w"):
        assert main(["linuxtosh", "aplicar", "navegadores"]) == 1
    assert "Feche antes e tente de novo: Brave." in capsys.readouterr().err
