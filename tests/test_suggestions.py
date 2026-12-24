import os

import pytest

from linuxtosh.modules import DOCK_SIZES, GLASS, MAGNIFY, PRESETS
from linuxtosh.suggestions import Machine, read_machine, suggest

GOOD = Machine(memory=32, screen_height=1080)


def write(root, path, text):
    path = os.path.join(root, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(text)


def test_good_machine_gets_the_whole_style():
    ideas = suggest(GOOD)
    assert ideas.preset == "Golden Gate"
    assert (ideas.glass, ideas.magnify, ideas.dock_size) == (None, None, None)
    assert [title for title, _reason in ideas.reasons] == ["Estilo Golden Gate"]


@pytest.mark.parametrize("machine, glass, magnify, size", [
    (Machine(memory=32, screen_height=1080, weak_graphics=True), "solido", "desligado", None),
    (Machine(memory=8, screen_height=1080), "solido", "desligado", None),
    (Machine(memory=16, screen_height=1080, battery=True), None, "desligado", None),
    (Machine(memory=32, screen_height=768), None, None, 36),
    (Machine(memory=4, screen_height=768, weak_graphics=True, battery=True), "solido", "desligado", 36),
    (Machine(), None, None, None),
])
def test_each_limit_changes_only_what_it_explains(machine, glass, magnify, size):
    ideas = suggest(machine)
    assert (ideas.glass, ideas.magnify, ideas.dock_size) == (glass, magnify, size)
    assert len(ideas.reasons) == 1 + sum(value is not None for value in (glass, magnify, size))
    assert all(title and reason for title, reason in ideas.reasons)


def test_missing_firefox_is_explained():
    assert suggest(Machine(memory=32, firefox=False)).reasons[-1][0] == "Firefox de fora"
    assert suggest(Machine(memory=32, browsers=False)).reasons[-1][0] == "Navegadores de fora"


def test_suggestions_are_valid_choices():
    ideas = suggest(Machine(memory=4, screen_height=768, battery=True))
    assert ideas.preset in PRESETS and ideas.glass in GLASS
    assert ideas.magnify in MAGNIFY and ideas.dock_size in DOCK_SIZES


def test_machine_is_read_from_the_system_files(tmp_path):
    sys, proc = str(tmp_path / "sys"), str(tmp_path / "proc")
    assert read_machine(None, True, sys, proc) == Machine()
    write(proc, "meminfo", "MemTotal:        7340032 kB\nMemFree: 1 kB\n")
    write(sys, "class/drm/card0/device/uevent", "DRIVER=nouveau\n")
    write(sys, "class/power_supply/hidpp_battery_0/type", "Battery\n")
    write(sys, "class/power_supply/hidpp_battery_0/scope", "Device\n")
    write(sys, "class/power_supply/AC/type", "Mains\n")
    assert read_machine(768, False, sys, proc) == Machine(8, 768, True, False, False)
    write(sys, "class/power_supply/BAT0/type", "Battery\n")
    write(sys, "class/drm/card1/device/uevent", "DRIVER=amdgpu\n")
    assert read_machine(768, False, sys, proc) == Machine(8, 768, False, True, False)
