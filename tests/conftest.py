import atexit
import os
import shutil
import sys
import tempfile

import pytest

home = tempfile.mkdtemp(prefix="linuxtosh-testes-")
atexit.register(shutil.rmtree, home, ignore_errors=True)
os.environ["HOME"] = home
for variable, folder in (("CONFIG", ".config"), ("DATA", ".local/share"), ("STATE", ".local/state"),
                         ("CACHE", ".cache")):
    os.environ[f"XDG_{variable}_HOME"] = os.path.join(home, folder)
# O TestDBus tira esta variável do serviço do dconf; se ela sobrar aqui, a leitura não percebe as gravações.
os.environ.pop("XDG_RUNTIME_DIR", None)
os.environ["GSETTINGS_BACKEND"] = "dconf"
# Quem grava é o serviço do dconf no barramento: sem um barramento próprio, os testes
# mudariam as configurações reais do usuário.
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from gi.repository import Gio  # noqa: E402

bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
bus.add_service_dir("/usr/share/dbus-1/services")
bus.up()
atexit.register(bus.stop)


@pytest.fixture(autouse=True)
def forget_choices():
    yield
    from linuxtosh.core import memory
    memory.save(memory.Memory())


@pytest.fixture
def engine(tmp_path):
    from linuxtosh.core.engine import Engine
    from linuxtosh.core.registry import Registry
    return Engine(Registry(str(tmp_path / "estado" / "registro.json")))
