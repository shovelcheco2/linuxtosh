import os
import subprocess

import pytest

from linuxtosh.core.targets import File, Setting, ShellExtension, TargetError
from linuxtosh.modules import DOCK, INTERFACE, MODULES, WINDOWS, font, window_radius, windows


@pytest.fixture
def gtk_css():
    path = os.path.join(os.environ["XDG_CONFIG_HOME"], "gtk-4.0", "gtk.css")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    yield path
    os.unlink(path)
    os.rmdir(os.path.dirname(path))


@pytest.mark.parametrize("module", MODULES)
def test_apply_twice_and_restore(engine, module):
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


def test_windows_refuse_linked_css(gtk_css):
    os.symlink("/outro/tema/gtk.css", gtk_css)
    with pytest.raises(TargetError):
        windows()


def test_windows_remember_radius(engine, gtk_css):
    engine.apply("janelas", windows(10))
    assert window_radius() == 10
    assert engine.apply("janelas", windows()) == []
    engine.apply("janelas", windows(26))
    assert window_radius() == 26
    assert engine.restore().complete
    assert window_radius() == 20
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
