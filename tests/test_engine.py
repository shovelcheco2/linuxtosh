import os
import subprocess

import pytest

from linuxtosh import cli
from linuxtosh.core.engine import ApplyError, Engine, fingerprint
from linuxtosh.core.registry import RegistryError
from linuxtosh.core.targets import File, Setting, TargetError

INTERFACE = "org.gnome.desktop.interface"
CLOCK = Setting(INTERFACE, "clock-show-seconds")
FONT = Setting(INTERFACE, "font-name")
SCHEME = Setting(INTERFACE, "color-scheme")


def dump() -> str:
    return subprocess.run(["dconf", "dump", "/"], capture_output=True, text=True, check=True).stdout


@pytest.fixture(autouse=True)
def clean_settings():
    yield
    for setting in (CLOCK, FONT, SCHEME):
        setting.write(None)


def test_restore_leaves_settings_and_files_identical(engine, tmp_path):
    FONT.write("'Cantarell 12'")
    existing = tmp_path / "gtk.css"
    existing.write_bytes(b"original\xff")
    existing.chmod(0o600)
    before = dump()
    new = tmp_path / "a" / "b" / "novo.css"

    engine.apply("janelas", {
        FONT: "'Inter 11'", CLOCK: "true",
        File(str(existing)): File.content(b"tema"), File(str(new)): File.content(b"novo"),
    })
    assert (FONT.read(), CLOCK.read()) == ("'Inter 11'", "true")
    assert existing.read_bytes() == b"tema" and new.read_bytes() == b"novo"

    assert engine.restore().complete
    assert dump() == before
    assert existing.read_bytes() == b"original\xff" and existing.stat().st_mode & 0o777 == 0o600
    assert not (tmp_path / "a").exists()
    assert engine.registry.load() == {}


def test_value_set_by_user_survives_even_when_equal_to_default(engine):
    CLOCK.write("false")
    engine.apply("m", {CLOCK: "true"})
    engine.restore()
    assert CLOCK.read() == "false"


def test_symlink_is_replaced_and_restored_without_touching_its_target(engine, tmp_path):
    theme = tmp_path / "tema.css"
    theme.write_text("de outro tema")
    link = tmp_path / "gtk.css"
    link.symlink_to("tema.css")
    engine.apply("m", {File(str(link)): File.content(b"nosso")})
    assert not link.is_symlink() and theme.read_text() == "de outro tema"
    engine.restore()
    assert os.readlink(link) == "tema.css"


def test_preview_changes_nothing(engine, tmp_path):
    before = dump()
    steps = engine.preview("m", {CLOCK: "true", File(str(tmp_path / "x")): File.content(b"x")})
    assert [step.desired for step in steps] == ["true", File.content(b"x")]
    assert dump() == before and list(tmp_path.iterdir()) == []


def test_later_user_change_is_kept_unless_confirmed(engine):
    engine.apply("m", {FONT: "'Inter 11'", CLOCK: "true"})
    FONT.write("'Serif 10'")
    report = engine.restore()
    assert report.kept == [FONT] and report.restored == [CLOCK]
    assert FONT.read() == "'Serif 10'"
    assert engine.restore(overwrite=lambda target: True).complete
    assert FONT.read() is None


def test_reapplying_keeps_first_original(engine):
    engine.apply("m", {FONT: "'Inter 11'"})
    engine.apply("m", {FONT: "'Inter 12'"})
    engine.restore()
    assert FONT.read() is None


def test_reapplying_over_user_change_makes_it_the_original(engine):
    engine.apply("m", {FONT: "'Inter 11'"})
    FONT.write("'Serif 10'")
    assert engine.preview("m", {FONT: "'Inter 12'"})[0].changed_by_user
    engine.apply("m", {FONT: "'Inter 12'"})
    engine.restore()
    assert FONT.read() == "'Serif 10'"


def test_item_dropped_by_module_returns_to_original(engine, tmp_path):
    file = tmp_path / "pasta" / "x.css"
    engine.apply("m", {FONT: "'Inter 11'", CLOCK: "true", File(str(file)): File.content(b"x")})
    engine.apply("m", {CLOCK: "true"})
    assert FONT.read() is None and not file.parent.exists()
    assert list(engine.registry.load()) == [CLOCK]


def test_failure_undoes_only_that_module(engine, tmp_path):
    engine.apply("outro", {CLOCK: "true"})
    blocked = tmp_path / "bloqueada"
    blocked.mkdir()
    blocked.chmod(0o500)
    file = tmp_path / "nova" / "a.css"
    with pytest.raises(ApplyError):
        engine.apply("m", {FONT: "'Inter 11'", File(str(file)): File.content(b"a"),
                           File(str(blocked / "b.css")): File.content(b"b")})
    assert FONT.read() is None and not file.parent.exists()
    assert CLOCK.read() == "true" and list(engine.registry.load()) == [CLOCK]


@pytest.mark.parametrize("reached", [1, 2])
def test_interrupted_apply_can_be_restored(engine, monkeypatch, reached):
    engine.apply("m", {FONT: "'Inter 11'", CLOCK: "true"})
    write, calls = Setting.write, []

    def crash(self, state):
        calls.append(self)
        if len(calls) == reached:
            raise KeyboardInterrupt
        write(self, state)

    monkeypatch.setattr(Setting, "write", crash)
    with pytest.raises(KeyboardInterrupt):
        engine.apply("m", {FONT: "'Inter 12'", CLOCK: "false"})
    monkeypatch.undo()
    assert Engine(engine.registry).restore().complete
    assert FONT.read() is None and CLOCK.read() is None


def test_two_modules_cannot_own_the_same_item(engine):
    engine.apply("a", {CLOCK: "true"})
    with pytest.raises(ApplyError):
        engine.apply("b", {CLOCK: "false"})


def test_restore_single_module(engine):
    engine.apply("a", {CLOCK: "true"})
    engine.apply("b", {FONT: "'Inter 11'"})
    engine.restore("a")
    assert CLOCK.read() is None and FONT.read() == "'Inter 11'"


def test_unknown_key_does_not_block_other_items(engine):
    engine.apply("m", {CLOCK: "true"})
    entries = engine.registry.load()
    ghost = Setting("org.exemplo.Sumiu", "x")
    entry = entries[CLOCK]
    entries[ghost] = type(entry)("m", ghost, None, [fingerprint("1")])
    engine.registry.save(entries)
    report = engine.restore()
    assert report.restored == [CLOCK] and [target for target, _ in report.failed] == [ghost]


@pytest.mark.parametrize("target, state", [
    (SCHEME, "'roxo'"), (CLOCK, "3"), (Setting(INTERFACE, "nao-existe"), "1"), (Setting("nao.existe", "x"), "1"),
])
def test_invalid_setting_is_refused_before_any_change(engine, target, state):
    before = dump()
    with pytest.raises(TargetError):
        engine.apply("m", {FONT: "'Inter 11'", target: state})
    assert dump() == before


def test_damaged_registry_is_reported_and_preserved(engine):
    engine.apply("m", {CLOCK: "true"})
    with open(engine.registry.path, "w") as file:
        file.write("{")
    with pytest.raises(RegistryError):
        engine.restore()
    assert open(engine.registry.path).read() == "{"


def test_second_instance_is_refused(engine):
    with engine.registry.lock(), pytest.raises(RegistryError):
        engine.apply("m", {CLOCK: "true"})


def test_command_line_restores_without_terminal(capsys):
    Engine().apply("m", {CLOCK: "true", FONT: "'Inter 11'"})
    FONT.write("'Serif 10'")
    assert cli.main(["linuxtosh", "estado"]) == 0
    assert "clock-show-seconds" in capsys.readouterr().out
    assert cli.main(["linuxtosh", "restaurar"]) == 1
    assert FONT.read() == "'Serif 10'" and CLOCK.read() is None
    assert cli.main(["linuxtosh", "restaurar", "--forcar"]) == 0
    assert FONT.read() is None
