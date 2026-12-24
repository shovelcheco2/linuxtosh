import base64
import os
import stat
import tempfile
from dataclasses import dataclass

from gi.repository import Gio, GLib

from linuxtosh.core.errors import TargetError
from linuxtosh.core.cursors import CursorTheme
from linuxtosh.core.icons import IconTheme


@dataclass(frozen=True)
class Setting:
    schema: str
    key: str
    path: str | None = None

    def __str__(self) -> str:
        return f"{self.schema} {self.key}"

    def _open(self) -> tuple[Gio.Settings, Gio.SettingsSchemaKey]:
        # Gio.Settings encerra o processo quando o esquema ou a chave não existem.
        source = Gio.SettingsSchemaSource.get_default()
        schema = source.lookup(self.schema, True) if source else None
        if schema is None or not schema.has_key(self.key):
            raise TargetError(f"{self}: configuração inexistente neste sistema")
        return Gio.Settings.new_full(schema, None, self.path), schema.get_key(self.key)

    def read(self) -> str | None:
        value = self._open()[0].get_user_value(self.key)
        return None if value is None else value.print_(True)

    def strings(self) -> list[str]:
        return self._open()[0].get_strv(self.key)

    def write_strings(self, values: list[str]) -> None:
        default = self._open()[0].get_default_value(self.key).unpack()
        self.write(None if values == default else GLib.Variant("as", values).print_(True))

    def normalize(self, state: str | None) -> str | None:
        return None if state is None else self._parse(state).print_(True)

    def _parse(self, state: str) -> GLib.Variant:
        key = self._open()[1]
        try:
            value = GLib.Variant.parse(key.get_value_type(), state, None, None)
        except GLib.Error as error:
            raise TargetError(f"{self}: valor inválido {state}") from error
        if not key.range_check(value):
            raise TargetError(f"{self}: valor fora do permitido {state}")
        return value

    def write(self, state: str | None) -> None:
        settings, _ = self._open()
        if not settings.is_writable(self.key):
            raise TargetError(f"{self}: configuração bloqueada")
        if state is None:
            settings.reset(self.key)
        else:
            settings.set_value(self.key, self._parse(state))
        Gio.Settings.sync()
        # O dconf não devolve erro quando a gravação falha; só a releitura mostra.
        if self.read() != state:
            raise TargetError(f"{self}: o sistema não gravou o valor")

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "chave", "esquema": self.schema, "chave": self.key, "caminho": self.path}


@dataclass(frozen=True)
class File:
    path: str

    def __str__(self) -> str:
        return self.path

    @staticmethod
    def content(data: bytes, mode: int = 0o644) -> dict:
        return {"conteudo": base64.b64encode(data).decode(), "modo": mode}

    def read(self) -> dict | None:
        try:
            info = os.lstat(self.path)
            if stat.S_ISLNK(info.st_mode):
                return {"link": os.readlink(self.path)}
            if not stat.S_ISREG(info.st_mode):
                raise TargetError(f"{self}: não é um arquivo comum")
            with open(self.path, "rb") as file:
                return self.content(file.read(), stat.S_IMODE(info.st_mode))
        except FileNotFoundError:
            return None
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error

    def normalize(self, state: dict | None) -> dict | None:
        return state

    def write(self, state: dict | None) -> None:
        try:
            if state is None:
                if os.path.lexists(self.path):
                    os.unlink(self.path)
                return
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".linuxtosh-", dir=os.path.dirname(self.path)) as directory:
                temporary = os.path.join(directory, "novo")
                if "link" in state:
                    os.symlink(state["link"], temporary)
                else:
                    with open(temporary, "wb") as file:
                        file.write(base64.b64decode(state["conteudo"]))
                        os.fchmod(file.fileno(), state["modo"])
                        file.flush()
                        os.fsync(file.fileno())
                os.replace(temporary, self.path)
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error

    def missing_parents(self) -> list[str]:
        missing = []
        parent = os.path.dirname(self.path)
        while not os.path.lexists(parent):
            missing.append(parent)
            parent = os.path.dirname(parent)
        return missing

    def to_dict(self) -> dict:
        return {"tipo": "arquivo", "caminho": self.path}


@dataclass(frozen=True)
class ShellExtension:
    """Liga ou desliga uma extensão sem tocar nas outras da lista, que é compartilhada."""
    uuid: str

    def __str__(self) -> str:
        return f"extensão {self.uuid}"

    def _lists(self) -> tuple[Setting, list[str], Setting, list[str]]:
        enabled, disabled = (Setting("org.gnome.shell", f"{name}-extensions") for name in ("enabled", "disabled"))
        return enabled, enabled.strings(), disabled, disabled.strings()

    def read(self) -> str:
        _, enabled, _, disabled = self._lists()
        return "ligada" if self.uuid in enabled and self.uuid not in disabled else "desligada"

    def normalize(self, state: str) -> str:
        return state

    def write(self, state: str) -> None:
        enabled_key, enabled, disabled_key, disabled = self._lists()
        if state == "ligada":
            # A lista de desligadas vence a de ligadas.
            if self.uuid in disabled:
                disabled_key.write_strings([uuid for uuid in disabled if uuid != self.uuid])
            if self.uuid not in enabled:
                enabled_key.write_strings([*enabled, self.uuid])
        elif self.uuid in enabled:
            enabled_key.write_strings([uuid for uuid in enabled if uuid != self.uuid])

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "extensao", "uuid": self.uuid}


Target = Setting | File | ShellExtension | IconTheme | CursorTheme


def from_dict(data: dict) -> Target:
    if data["tipo"] == "chave":
        return Setting(data["esquema"], data["chave"], data["caminho"])
    if data["tipo"] == "arquivo":
        return File(data["caminho"])
    if data["tipo"] == "extensao":
        return ShellExtension(data["uuid"])
    if data["tipo"] == "icones":
        return IconTheme(data["raiz"])
    if data["tipo"] == "cursores":
        return CursorTheme(data["raiz"])
    raise ValueError(data["tipo"])
