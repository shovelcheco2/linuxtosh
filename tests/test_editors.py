import json
import os
import shutil

import pytest

from linuxtosh.app import label
from linuxtosh.core.engine import ApplyError
from linuxtosh.core.targets import CommentedJsonKey, from_dict
from linuxtosh.modules import VSCODE_FRAME, available, editors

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


def test_editors_change_and_later_choices_survive(engine, config):
    settings = os.path.join(config, "Code", "User", "settings.json")
    obsidian = os.path.join(config, "obsidian", "obsidian.json")
    write(obsidian, '{"vaults":{"x":{"path":"/cofre"}}}')
    engine.apply("editores", editors())
    assert json.loads(read(settings)) == VSCODE_FRAME
    assert json.loads(read(obsidian)) == {"vaults": {"x": {"path": "/cofre"}}, "frame": "native"}
    assert not engine.preview("editores", editors())
    write(settings, read(settings).replace("{", '{\n    "editor.fontSize": 15, // meu', 1))
    assert engine.restore().complete
    assert read(settings) == '{\n    "editor.fontSize": 15, // meu\n}\n'
    assert read(obsidian) == '{"vaults":{"x":{"path":"/cofre"}}}'


def test_open_obsidian_leaves_vscode_as_it_was(engine, config):
    write(os.path.join(config, "obsidian", "obsidian.json"), "{}")
    settings = os.path.join(config, "Code", "User", "settings.json")
    write(settings, '{"window.menuBarVisibility": "toggle"}')
    os.symlink(f"{os.uname().nodename}-{os.getpid()}", os.path.join(config, "obsidian", "SingletonLock"))
    with pytest.raises(ApplyError, match="aberto"):
        engine.apply("editores", editors())
    assert read(settings) == '{"window.menuBarVisibility": "toggle"}'


def test_editors_need_an_installed_program(config):
    assert available("editores")
    assert all(from_dict(target.to_dict()) == target and label(target).startswith("~") for target in editors())
    shutil.rmtree(os.path.join(config, "Code"))
    assert not available("editores")
    with pytest.raises(Exception, match="Obsidian"):
        editors()
    os.makedirs(os.path.join(config, "Code"))
