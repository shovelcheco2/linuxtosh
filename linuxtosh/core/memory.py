import json
import os
from dataclasses import dataclass, field

from gi.repository import GLib

from linuxtosh.core.targets import File


@dataclass
class Memory:
    """O que estava ligado, e com quais opções, na última restauração."""
    choices: dict[str, str | int] = field(default_factory=dict)
    modules: list[str] = field(default_factory=list)
    # A restauração parou no meio: a próxima continua esta, em vez de guardar só o que sobrou.
    partial: bool = False


def _path() -> str:
    return os.path.join(GLib.get_user_state_dir(), "linuxtosh", "escolhas.json")


def load() -> Memory:
    try:
        with open(_path(), encoding="utf-8") as file:
            data = json.load(file)
        return Memory(dict(data["opcoes"]), list(data["modulos"]), bool(data["parcial"]))
    except (OSError, ValueError, KeyError, TypeError):
        return Memory()


def save(memory: Memory) -> None:
    data = {"opcoes": memory.choices, "modulos": memory.modules, "parcial": memory.partial}
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    File(_path()).write(File.content(text.encode(), 0o600))
