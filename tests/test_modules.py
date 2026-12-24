import subprocess

import pytest

from linuxtosh.core.targets import File, Setting
from linuxtosh.modules import DOCK, INTERFACE, MODULES, WINDOWS, font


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
