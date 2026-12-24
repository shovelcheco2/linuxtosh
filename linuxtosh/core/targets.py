import base64
import glob
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass

from gi.repository import Gio, GLib

from linuxtosh.core.browsers import program_name
from linuxtosh.core.errors import TargetError
from linuxtosh.core.cursors import CursorTheme
from linuxtosh.core.icons import IconTheme


@dataclass(frozen=True)
class Setting:
    schema: str
    key: str
    path: str | None = None
    # Extensões guardam o esquema na própria pasta, fora da lista do sistema.
    extension: str | None = None

    def __str__(self) -> str:
        return f"{self.schema} {self.key}"

    def _source(self) -> Gio.SettingsSchemaSource | None:
        source = Gio.SettingsSchemaSource.get_default()
        if self.extension is None:
            return source
        for root in (GLib.get_user_data_dir(), *GLib.get_system_data_dirs()):
            folder = os.path.join(root, "gnome-shell", "extensions", self.extension, "schemas")
            if os.path.exists(os.path.join(folder, "gschemas.compiled")):
                try:
                    return Gio.SettingsSchemaSource.new_from_directory(folder, source, True)
                except GLib.Error as error:
                    raise TargetError(f"{self}: {error.message}") from error
        return None

    def uninstalled(self) -> bool:
        return self.extension is not None and self._source() is None

    def _open(self) -> tuple[Gio.Settings, Gio.SettingsSchemaKey]:
        # Gio.Settings encerra o processo quando o esquema ou a chave não existem.
        source = self._source()
        schema = source.lookup(self.schema, True) if source else None
        if schema is None or not schema.has_key(self.key):
            raise TargetError(f"{self}: configuração inexistente neste sistema")
        return Gio.Settings.new_full(schema, None, self.path), schema.get_key(self.key)

    def read(self) -> str | None:
        # Sem a extensão não há o que restaurar, e isso não pode travar o resto.
        if self.uninstalled():
            return None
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
        data = {"tipo": "chave", "esquema": self.schema, "chave": self.key, "caminho": self.path}
        return data if self.extension is None else {**data, "extensao": self.extension}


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


def close_first(programs: list[str]) -> str:
    return (f"Feche antes e tente de novo: {', '.join(programs)}. "
            "Se um deles continuar em segundo plano, abra-o e use Sair no menu")


@dataclass(frozen=True)
class JsonKey:
    """Uma chave de um JSON que o próprio programa regrava, por isso o resto do arquivo não entra no registro."""
    path: str
    keys: tuple[str, ...]
    # Pasta de dados de um programa Chromium ou Electron, que ao fechar grava por cima do que mudou com ele aberto.
    profile: str | None = None

    def __str__(self) -> str:
        return f"{self.path} {'.'.join(self.keys)}"

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as file:
                data = json.load(file)
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error
        except ValueError as error:
            raise TargetError(f"{self}: o arquivo não é um JSON válido") from error
        if not isinstance(data, dict):
            raise TargetError(f"{self}: o arquivo não tem o formato esperado")
        return data

    def read(self) -> str | None:
        if not os.path.exists(self.path):
            return None
        value = self._load()
        for key in self.keys:
            if not isinstance(value, dict) or key not in value:
                return None
            value = value[key]
        return self._dump(value)

    @staticmethod
    def _dump(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)

    def normalize(self, state: str | None) -> str | None:
        return None if state is None else self._dump(json.loads(state))

    def in_use(self) -> bool:
        if self.profile is None:
            return False
        if not os.path.lexists(os.path.join(self.profile, "SingletonLock")):
            return False
        # O número de processo da trava não serve: num flatpak ele só vale lá dentro, e depois de uma queda a trava fica.
        folder = os.path.realpath(self.profile) + os.sep
        for link in glob.iglob("/proc/[0-9]*/fd/*"):
            try:
                if os.readlink(link).startswith(folder):
                    return True
            except OSError:
                continue
        return False

    @property
    def program(self) -> str:
        return program_name(self.profile or os.path.dirname(self.path))

    def write(self, state: str | None) -> None:
        if self.in_use():
            raise TargetError(close_first([self.program]))
        if state is None and not os.path.exists(self.path):
            return
        data = parent = self._load()
        for key in self.keys[:-1]:
            if state is None and key not in parent:
                return
            parent = parent.setdefault(key, {})
            if not isinstance(parent, dict):
                raise TargetError(f"{self}: o arquivo não tem o formato esperado")
        if state is None:
            parent.pop(self.keys[-1], None)
        else:
            parent[self.keys[-1]] = json.loads(state)
        file = File(os.path.realpath(self.path))
        mode = file.read()["modo"]
        file.write(File.content(json.dumps(data, separators=(",", ":")).encode(), mode))

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "json", "caminho": self.path, "chaves": list(self.keys), "perfil": self.profile}


@dataclass(frozen=True)
class JsonListItem(JsonKey):
    """Um item de uma lista do JSON: os outros podem mudar à vontade entre aplicar e restaurar."""
    item: str = ""

    def _items(self) -> tuple[dict, list]:
        data = self._load() if os.path.exists(self.path) else {}
        items = data.get(self.keys[0]) or []
        if not isinstance(items, list):
            raise TargetError(f"{self}: o arquivo não tem o formato esperado")
        return data, items

    def read(self) -> str | None:
        return self._dump(self.item) if self.item in self._items()[1] else None

    def write(self, state: str | None) -> None:
        if self.in_use():
            raise TargetError(close_first([self.program]))
        data, items = self._items()
        items = [item for item in items if item != self.item] + ([self.item] if state else [])
        data[self.keys[0]] = items
        if not items:
            del data[self.keys[0]]
        file = File(os.path.realpath(self.path))
        mode = (file.read() or {}).get("modo", 0o644)
        file.write(File.content(json.dumps(data, ensure_ascii=False, indent=2).encode(), mode))

    def to_dict(self) -> dict:
        return {**super().to_dict(), "tipo": "item-json", "item": self.item}


JSON_TOKEN = re.compile(r'(?P<ignored>[\s\ufeff]+|//[^\r\n]*|/\*.*?\*/)|"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"/]+',
                        re.DOTALL)


@dataclass(frozen=True)
class CommentedJsonKey:
    """Uma chave de primeiro nível de um JSON com comentários e vírgula sobrando. O resto do texto não muda."""
    path: str
    key: str

    def __str__(self) -> str:
        return f"{self.path} {self.key}"

    def _load(self) -> str:
        try:
            # Sem newline="", as quebras de linha do Windows seriam trocadas.
            with open(self.path, encoding="utf-8", newline="") as file:
                return file.read()
        except FileNotFoundError:
            return ""
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error
        except UnicodeDecodeError as error:
            raise TargetError(f"{self}: o arquivo não está em UTF-8") from error

    def _find(self, text: str) -> tuple[list[re.Match], int | None]:
        """Os símbolos do texto, sem espaços nem comentários, e a posição da chave entre eles."""
        tokens: list[re.Match] = []
        depth = position = 0
        found = None
        while position < len(text):
            token = JSON_TOKEN.match(text, position)
            if token is None:
                break
            position = token.end()
            if token["ignored"]:
                continue
            if token[0] == ":" and depth == 1 and tokens[-1][0] == json.dumps(self.key):
                found = len(tokens) - 1
            depth += (token[0] in "{[") - (token[0] in "}]")
            tokens.append(token)
            if depth < 1:
                break
        rest = JSON_TOKEN.sub(lambda token: "" if token["ignored"] else token[0], text[position:])
        if rest or depth or tokens and tokens[0][0] != "{" or found is not None and tokens[found + 2][0] in "{[,}":
            raise TargetError(f"{self}: o arquivo não tem o formato esperado")
        return tokens, found

    def read(self) -> str | None:
        tokens, found = self._find(self._load())
        if found is None:
            return None
        try:
            return self.normalize(tokens[found + 2][0])
        except ValueError as error:
            raise TargetError(f"{self}: o valor não é válido") from error

    def normalize(self, state: str | None) -> str | None:
        return None if state is None else json.dumps(json.loads(state), ensure_ascii=False)

    def write(self, state: str | None) -> None:
        text = self._load()
        tokens, found = self._find(text)
        if found is None and state is None:
            return
        if not tokens:
            text = f"{text}\n{{}}\n" if text else "{}\n"
            tokens, _ = self._find(text)
        if found is None:
            line = "\r\n" if "\r\n" in text else "\n"
            start = end = tokens[0].end()
            new = f"{line}    {json.dumps(self.key)}: {state}" + (line if len(tokens) == 2 else ",")
        elif state is not None:
            (start, end), new = tokens[found + 2].span(), state
        else:
            start, new = tokens[found].start(), ""
            end = tokens[found + 3 if tokens[found + 3][0] == "," else found + 2].end()
            blank = len(text[:start].rstrip())
            # Depois de um comentário de linha, juntar as linhas comentaria o que vem a seguir.
            if blank == tokens[found - 1].end() or text[end] in "\r\n":
                start = blank
        file = File(os.path.realpath(self.path))
        mode = (file.read() or {}).get("modo", 0o644)
        file.write(File.content((text[:start] + new + text[end:]).encode(), mode))

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "json-comentado", "caminho": self.path, "chave": self.key}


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


Target = Setting | File | JsonKey | JsonListItem | CommentedJsonKey | ShellExtension | IconTheme | CursorTheme


def from_dict(data: dict) -> Target:
    if data["tipo"] == "chave":
        return Setting(data["esquema"], data["chave"], data["caminho"], data.get("extensao"))
    if data["tipo"] == "arquivo":
        return File(data["caminho"])
    if data["tipo"] == "json":
        return JsonKey(data["caminho"], tuple(data["chaves"]), data["perfil"])
    if data["tipo"] == "item-json":
        return JsonListItem(data["caminho"], tuple(data["chaves"]), data["perfil"], data["item"])
    if data["tipo"] == "json-comentado":
        return CommentedJsonKey(data["caminho"], data["chave"])
    if data["tipo"] == "extensao":
        return ShellExtension(data["uuid"])
    if data["tipo"] == "icones":
        return IconTheme(data["raiz"])
    if data["tipo"] == "cursores":
        return CursorTheme(data["raiz"])
    raise ValueError(data["tipo"])
