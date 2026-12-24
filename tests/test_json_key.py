import json
import os
import socket

import pytest

from linuxtosh.core.engine import ApplyError
from linuxtosh.core.targets import JsonKey


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "perfil" / "Preferences"
    path.parent.mkdir()
    path.write_text('{"nome": "José", "tema": {"id": "x"}}', encoding="utf-8")
    path.chmod(0o600)
    return JsonKey(str(path), ("tema", "sistema"), str(path.parent))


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
    # Num flatpak o número da trava não é o do processo visto de fora.
    lock = os.path.join(key.profile, "SingletonLock")
    os.symlink("computador-999999999", lock)
    before = open(key.path).read()
    with open(os.path.join(key.profile, "aberto"), "w"):
        with pytest.raises(ApplyError, match="Feche antes"):
            engine.apply("navegadores", {key: "1"})
        assert open(key.path).read() == before and engine.registry.load() == {}
    # A trava que sobra de uma queda não conta, mesmo com o número de outro processo vivo.
    os.unlink(lock)
    os.symlink(f"{socket.gethostname()}-{os.getpid()}", lock)
    assert engine.apply("navegadores", {key: "1"})
    with open(os.path.join(key.profile, "aberto")):
        assert engine.apply("navegadores", {key: "1"}) == []
        assert engine.restore().failed
        assert key.read() == "1"
    assert engine.restore().complete and key.read() is None


def test_broken_file_is_kept(engine, key):
    with open(key.path, "w") as file:
        file.write("{")
    with pytest.raises(Exception, match="JSON"):
        engine.apply("navegadores", {key: "1"})
    assert open(key.path).read() == "{"


def test_text_the_program_cut_in_half_is_kept(engine, key):
    with open(key.path, "w") as file:
        file.write(r'{"titulo": "\ud83d"}')
    engine.apply("navegadores", {key: "1"})
    assert json.load(open(key.path))["titulo"] == "\ud83d"
