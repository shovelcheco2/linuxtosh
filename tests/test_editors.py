import json
import os
import shutil

import pytest

from linuxtosh.app import label
from linuxtosh.core.engine import ApplyError
from linuxtosh.core.targets import CommentedJsonKey, Setting, from_dict
from linuxtosh.modules import INTERFACE, VSCODE_FRAME, available, editors, windows

KEY = "window.titleBarStyle"


@pytest.fixture
def config():
    root = os.environ["XDG_CONFIG_HOME"]
    folders = [os.path.join(root, name) for name in ("Code", "obsidian")]
    for folder in folders:
        os.makedirs(folder)
    yield root
    for folder in folders:
        shutil.rmtree(folder)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(text)


def read(path):
    with open(path, encoding="utf-8", newline="") as file:
        return file.read()


@pytest.mark.parametrize("text", [
    '{\n    // fonte "grande", {\n    "editor.fontSize": 14, /* fim */\n    "[python]": {"window.titleBarStyle": "x",},\n}\n',
    '{ // minhas\r\n    "a": "b\\"}//",\r\n}\r\n',
    '{"a": 1}',
    '\ufeff{"a": [1, {"b": null}]}',
    '{\n    "window.titleBarStyle": "custom", // escolhido\n    "a": 1\n}\n',
    '{"a": 1, // nota\n"window.titleBarStyle": "custom"}',
])
def test_text_comes_back_exactly(engine, tmp_path, text):
    key = CommentedJsonKey(str(tmp_path / "settings.json"), KEY)
    write(key.path, text)
    before = key.read()
    engine.apply("editores", {key: '"native"'})
    assert key.read() == '"native"'
    assert engine.restore().complete
    assert key.read() == before
    assert read(key.path) == text


@pytest.mark.parametrize("text", ['{"a": 1', '["a"]', '{"a": 1}}', '{"a": "b}', '{"window.titleBarStyle": {}}', '{} x'])
def test_broken_settings_are_kept(engine, tmp_path, text):
    key = CommentedJsonKey(str(tmp_path / "settings.json"), KEY)
    write(key.path, text)
    with pytest.raises(Exception, match="formato"):
        engine.apply("editores", {key: '"native"'})
    assert read(key.path) == text


@pytest.mark.parametrize("text", ["", "// só um comentário"])
def test_empty_settings_become_an_object(engine, tmp_path, text):
    key = CommentedJsonKey(str(tmp_path / "settings.json"), KEY)
    write(key.path, text)
    engine.apply("editores", {key: '"native"'})
    assert key.read() == '"native"'
    assert engine.restore().complete
    assert key.read() is None


def test_line_comment_before_the_last_key_does_not_swallow_the_brace(tmp_path):
    key = CommentedJsonKey(str(tmp_path / "settings.json"), KEY)
    write(key.path, '{"a": 1, // nota\n"window.titleBarStyle": "native"}')
    key.write(None)
    assert read(key.path) == '{"a": 1, // nota\n}'


@pytest.fixture
def vault(config, tmp_path):
    folder = str(tmp_path / "cofre [1]" / ".notas")
    write(os.path.join(folder, "workspace.json"), "{}")
    write(os.path.join(config, "obsidian", "obsidian.json"), json.dumps(
        {"vaults": {"a": {"path": os.path.dirname(folder)}, "b": {"path": "/apagado"}}, "frame": "custom"}))
    return folder


def test_editors_change_and_later_choices_survive(engine, config, vault):
    settings = os.path.join(config, "Code", "User", "settings.json")
    appearance = os.path.join(vault, "appearance.json")
    snippet = os.path.join(vault, "snippets", "linuxtosh.css")
    write(appearance, '{\n  "enabledCssSnippets": [\n    "meu"\n  ]\n}')
    engine.apply("editores", editors())
    assert json.loads(read(settings)) == VSCODE_FRAME
    assert json.loads(read(appearance)) == {"enabledCssSnippets": ["meu", "linuxtosh"]}
    assert ".mod-linux" in read(snippet)
    assert "frame" not in read(os.path.join(config, "obsidian", "obsidian.json"))
    assert not engine.preview("editores", editors())
    write(settings, read(settings).replace("{", '{\n    "editor.fontSize": 15, // meu', 1))
    write(appearance, '{"cssTheme": "Minimal", "enabledCssSnippets": ["linuxtosh", "outro"]}')
    assert engine.restore().complete
    assert read(settings) == '{\n    "editor.fontSize": 15, // meu\n}\n'
    assert json.loads(read(appearance)) == {"cssTheme": "Minimal", "enabledCssSnippets": ["outro"]}
    assert not os.path.exists(os.path.dirname(snippet))
    assert '"frame":"custom"' in read(os.path.join(config, "obsidian", "obsidian.json"))


def test_vault_text_comes_back_exactly(engine, vault):
    appearance = os.path.join(vault, "appearance.json")
    text = '{\n  "accentColor": "",\n  "enabledCssSnippets": [\n    "ação"\n  ]\n}'
    write(appearance, text)
    engine.apply("editores", editors())
    assert engine.restore().complete
    assert read(appearance) == text


def test_open_obsidian_leaves_everything_as_it_was(engine, config, vault):
    settings = os.path.join(config, "Code", "User", "settings.json")
    write(settings, '{"window.menuBarVisibility": "toggle"}')
    os.symlink(f"{os.uname().nodename}-{os.getpid()}", os.path.join(config, "obsidian", "SingletonLock"))
    with open(os.path.join(config, "obsidian", "obsidian.json")), pytest.raises(ApplyError, match="Feche antes.*Obsidian"):
        engine.apply("editores", editors())
    assert read(settings) == '{"window.menuBarVisibility": "toggle"}'
    assert os.listdir(vault) == ["workspace.json"]


def test_obsidian_without_vaults_is_not_changed(config):
    write(os.path.join(config, "obsidian", "obsidian.json"), "{}")
    assert all(isinstance(target, CommentedJsonKey) for target in editors())


def test_editors_need_an_installed_program(config, vault):
    assert available("editores")
    assert all(from_dict(target.to_dict()) == target and label(target) for target in editors())
    shutil.rmtree(os.path.join(config, "Code"))
    os.remove(os.path.join(config, "obsidian", "obsidian.json"))
    assert not available("editores")
    with pytest.raises(Exception, match="Obsidian"):
        editors()
    os.makedirs(os.path.join(config, "Code"))


@pytest.mark.parametrize("scale, circle", [("1.0", "12.00"), ("0.9", "13.33"), ("1.5", "8.00")])
def test_electron_buttons_ignore_the_text_scale(engine, scale, circle):
    engine.apply("fonte", {Setting(INTERFACE, "text-scaling-factor"): scale})
    engine.apply("janelas", windows())
    css = read(os.path.join(os.environ["XDG_CONFIG_HOME"], "gtk-3.0", "linuxtosh.css"))
    assert f"min-width: {circle}px" in css and "@" not in css.replace("@import", "")
    assert engine.restore().complete
