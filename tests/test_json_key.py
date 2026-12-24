import json
import os
import socket

import pytest

from linuxtosh.core.engine import ApplyError
from linuxtosh.core.targets import JsonKey


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "Preferences"
    path.write_text('{"nome": "José", "tema": {"id": "x"}}', encoding="utf-8")
    path.chmod(0o600)
    return JsonKey(str(path), ("tema", "sistema"), str(tmp_path))


def test_only_the_key_changes_and_later_changes_survive_restore(engine, key):
    engine.apply("navegadores", {key: "1"})
    data = json.load(open(key.path, encoding="utf-8"))
    assert data == {"nome": "José", "tema": {"id": "x", "sistema": 1}}
    assert os.stat(key.path).st_mode & 0o777 == 0o600
    data["nome"] = "Ana"
    json.dump(data, open(key.path, "w", encoding="utf-8"))
    assert engine.restore().complete
    assert json.load(open(key.path, encoding="utf-8")) == {"nome": "Ana", "tema": {"id": "x"}}


def test_open_program_is_not_touched(engine, key):
    lock = os.path.join(key.profile, "SingletonLock")
    os.symlink(f"{socket.gethostname()}-{os.getpid()}", lock)
    before = open(key.path).read()
    with pytest.raises(ApplyError, match="aberto"):
        engine.apply("navegadores", {key: "1"})
    assert open(key.path).read() == before
    os.unlink(lock)
    os.symlink(f"{socket.gethostname()}-999999999", lock)
    assert engine.apply("navegadores", {key: "1"})


def test_broken_file_is_kept(engine, key):
    with open(key.path, "w") as file:
        file.write("{")
    with pytest.raises(Exception, match="JSON"):
        engine.apply("navegadores", {key: "1"})
    assert open(key.path).read() == "{"
