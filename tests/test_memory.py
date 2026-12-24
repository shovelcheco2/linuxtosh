import json
import os
import subprocess

import pytest
from gi.repository import GLib

from linuxtosh.cli import main
from linuxtosh.core import memory
from linuxtosh.core.engine import Engine
from linuxtosh.core.targets import File, Setting, TargetError
from linuxtosh.modules import DOCK, INTERFACE, accent, buttons, dock, dock_size, restore, restored_modules, window_radius

CHOICES = {"janelas": ["--canto", "26"], "cor": ["--destaque", "roxo"],
           "dock": ["--tamanho", "36", "--aumento", "grande", "--velocidade", "lenta"], "fonte": [], "botoes": []}


@pytest.fixture(autouse=True)
def clean_dock(engine):
    if DOCK not in subprocess.check_output(["gsettings", "list-schemas"], text=True):
        pytest.skip("sem o dock do Ubuntu")
    yield
    for used in (engine, Engine()):
        used.restore(overwrite=lambda _target: True)


def applied_state():
    return {target: (entry.module, target.read()) for target, entry in Engine().registry.load().items()}


def test_reapply_brings_back_exactly_what_was_in_use():
    for module, options in CHOICES.items():
        assert main(["linuxtosh", "aplicar", module, *options]) == 0
    # O tamanho mudado por fora também é o que está em uso.
    Setting(DOCK, "dash-max-icon-size").write("40")
    before = applied_state()

    assert main(["linuxtosh", "restaurar", "--forcar"]) == 0
    assert applied_state() == {}
    assert main(["linuxtosh", "reaplicar"]) == 0

    assert applied_state() == before
    assert (window_radius(), dock_size({"dock"})) == (26, 40)
    assert restored_modules(Engine()) == []


def test_options_survive_a_single_module_being_turned_off(engine):
    engine.apply("cor", accent("roxo"))
    engine.apply("botoes", buttons())
    restore(engine, "cor")
    assert memory.load().choices["destaque"] == "roxo"
    assert restored_modules(engine) == []


def test_interrupted_restore_does_not_forget_what_was_already_undone(engine):
    engine.apply("botoes", buttons())
    engine.apply("cor", accent("roxo"))
    engine.apply("dock", dock(size=36))
    Setting(DOCK, "dock-position").write("'LEFT'")
    assert not restore(engine).complete
    assert restore(engine, overwrite=lambda _target: True).complete
    assert restored_modules(engine) == ["botoes", "dock", "cor"]
    assert (memory.load().choices["destaque"], memory.load().choices["tamanho"]) == ("roxo", 36)


def test_size_equal_to_the_original_is_still_a_choice(engine):
    size = Setting(DOCK, "dash-max-icon-size")
    size.write("30")
    engine.apply("dock", dock(size=30))
    assert size not in engine.registry.load()
    restore(engine)
    assert dock_size(set()) == 30
    size.write(None)


def test_new_restore_replaces_the_previous_set(engine):
    engine.apply("botoes", buttons())
    engine.apply("cor", accent())
    restore(engine)
    engine.apply("cor", accent("verde"))
    restore(engine)
    assert restored_modules(engine) == ["cor"]


def test_nothing_is_undone_when_choices_cannot_be_saved(engine, monkeypatch):
    engine.apply("cor", accent("roxo"))

    def fail(_target, _state):
        raise TargetError("disco cheio")

    with monkeypatch.context() as patch:
        patch.setattr(File, "write", fail)
        with pytest.raises(TargetError):
            restore(engine)
    assert Setting(INTERFACE, "accent-color").read() == "'purple'"


def test_invalid_memory_falls_back_to_defaults(engine):
    memory.save(memory.Memory({"canto": 99, "tamanho": "x"}, ["cor", "inexistente"]))
    assert (window_radius(), dock_size(set())) == (16, 44)
    assert restored_modules(engine) == ["cor"]
    with open(os.path.join(GLib.get_user_state_dir(), "linuxtosh", "escolhas.json"), "w") as file:
        json.dump([], file)
    assert restored_modules(engine) == []
