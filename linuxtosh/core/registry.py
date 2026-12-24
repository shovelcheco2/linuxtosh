import fcntl
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from gi.repository import GLib

from linuxtosh.core.targets import File, Target, from_dict

VERSION = 1


class RegistryError(Exception):
    pass


@dataclass
class Entry:
    module: str
    target: Target
    before: str | dict | None
    # Impressões digitais do que foi gravado. Mais de uma só enquanto uma troca está no meio do caminho.
    written: list[str]
    created_dirs: list[str] = field(default_factory=list)


class Registry:
    def __init__(self, path: str | None = None) -> None:
        self.path = path or os.path.join(GLib.get_user_state_dir(), "linuxtosh", "registro.json")

    @contextmanager
    def lock(self) -> Iterator[None]:
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        with open(self.path + ".lock", "w") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RegistryError("O Linuxtosh já está alterando o sistema em outra janela.") from error
            yield

    def load(self) -> dict[Target, Entry]:
        try:
            with open(self.path, encoding="utf-8") as file:
                data = json.load(file)
            if data["versao"] != VERSION:
                raise RegistryError(f"{self.path} foi gravado por outra versão do Linuxtosh.")
            entries = [
                Entry(item["modulo"], from_dict(item["alvo"]), item["antes"], item["escritos"], item["pastas"])
                for item in data["itens"]
            ]
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RegistryError(f"Não foi possível ler o registro em {self.path}.") from error
        return {entry.target: entry for entry in entries}

    def save(self, entries: dict[Target, Entry]) -> None:
        data = {
            "versao": VERSION,
            "itens": [
                {"modulo": entry.module, "alvo": entry.target.to_dict(), "antes": entry.before,
                 "escritos": entry.written, "pastas": entry.created_dirs}
                for entry in entries.values()
            ],
        }
        text = json.dumps(data, ensure_ascii=False, indent=1)
        File(self.path).write(File.content(text.encode(), 0o600))
