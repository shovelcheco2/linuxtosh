import hashlib
import json
import os
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field

from linuxtosh.core.registry import Entry, Registry
from linuxtosh.core.targets import CursorTheme, File, IconTheme, JsonKey, Target, TargetError, close_first

State = str | dict | None


def fingerprint(state: State) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


class ApplyError(Exception):
    pass


def describe(target: Target, state: State) -> str:
    if state is None:
        return "(não existe)" if isinstance(target, (File, IconTheme, CursorTheme)) else "(padrão)"
    if isinstance(state, dict):
        return f"(link para {state['link']})" if "link" in state else "(arquivo)"
    if isinstance(target, CursorTheme):
        return f"versão {state}"
    if isinstance(target, IconTheme):
        color = state.split()[1]
        return "MacTahoe" if color == "original" else f"MacTahoe com pastas {color}"
    if isinstance(target, JsonKey) and target.keys[-1] == "system_theme":
        return {"0": "clássico", "1": "GTK", "2": "Qt"}.get(state, state)
    return state


@dataclass(frozen=True)
class Step:
    target: Target
    current: State
    desired: State
    changed_by_user: bool


@dataclass
class RestoreReport:
    restored: list[Target] = field(default_factory=list)
    kept: list[Target] = field(default_factory=list)
    failed: list[tuple[Target, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.kept and not self.failed


class Engine:
    def __init__(self, registry: Registry | None = None) -> None:
        self.registry = registry or Registry()

    def preview(self, module: str, changes: Mapping[Target, State]) -> list[Step]:
        return self._plan(self.registry.load(), module, changes)

    def _plan(self, entries: dict[Target, Entry], module: str, changes: Mapping[Target, State]) -> list[Step]:
        steps = []
        for target, state in changes.items():
            entry = entries.get(target)
            if entry and entry.module != module:
                raise ApplyError(f"{target} já é controlado pelo módulo {entry.module}.")
            current, desired = target.read(), target.normalize(state)
            if current != desired:
                changed = entry is not None and current != entry.before and fingerprint(current) not in entry.written
                steps.append(Step(target, current, desired, changed))
        # O que o módulo escreveu antes e não quer mais volta ao original.
        for entry in reversed(entries.values()):
            if entry.module != module or entry.target in changes:
                continue
            current = entry.target.read()
            if current != entry.before:
                steps.append(Step(entry.target, current, entry.before,
                                  fingerprint(current) not in entry.written))
        return steps

    def apply(self, module: str, changes: Mapping[Target, State]) -> list[Step]:
        """Devolve o que foi alterado. Se um item falhar, desfaz os anteriores e lança ApplyError."""
        with self.registry.lock():
            previous = self.registry.load()
            steps = [step for step in self._plan(previous, module, changes)
                     if step.target in changes or not step.changed_by_user]
            programs = dict.fromkeys(step.target.program for step in steps
                                     if isinstance(step.target, JsonKey) and step.target.in_use())
            if programs:
                raise ApplyError(close_first(list(programs)))
            entries = deepcopy(previous)
            for step in steps:
                if step.target in changes:
                    self._record(entries, module, step)
            # Gravado antes de tocar no sistema: uma queda no meio ainda pode ser desfeita.
            self.registry.save(entries)

            done: list[Step] = []
            try:
                for step in steps:
                    done.append(step)
                    step.target.write(step.desired)
                    if step.desired is None:
                        self._remove_dirs(entries[step.target])
            except TargetError as error:
                self._roll_back(done, entries, previous, error)
                raise ApplyError(str(error)) from error

            for target, entry in list(entries.items()):
                if entry.module == module:
                    state = target.read()
                    if state == entry.before:
                        del entries[target]
                    elif target in changes:
                        entry.written = [fingerprint(state)]
            self.registry.save(entries)
            return steps

    @staticmethod
    def _record(entries: dict[Target, Entry], module: str, step: Step) -> None:
        entry = entries.get(step.target)
        if entry is None:
            entry = entries[step.target] = Entry(module, step.target, step.current, [])
        elif step.changed_by_user:
            entry.before = step.current
        entry.written.append(fingerprint(step.desired))
        entry.created_dirs += [path for path in step.target.missing_parents() if path not in entry.created_dirs]

    def _roll_back(self, done: list[Step], entries: dict[Target, Entry], previous: dict[Target, Entry],
                   cause: TargetError) -> None:
        for step in reversed(done):
            try:
                if step.target.read() != step.current:
                    step.target.write(step.current)
                if step.current is None:
                    self._remove_dirs(entries[step.target])
            except TargetError as error:
                # O registro ampliado continua no disco, então `restaurar` ainda alcança este item.
                raise ApplyError(f"{cause}. Também não foi possível desfazer {error}.") from cause
        self.registry.save(previous)

    @staticmethod
    def _remove_dirs(entry: Entry) -> None:
        for path in entry.created_dirs:
            try:
                os.rmdir(path)
            except OSError:
                return

    def restore(self, module: str | None = None,
                overwrite: Callable[[Target], bool] = lambda target: False) -> RestoreReport:
        """`overwrite` decide sobre cada item que o usuário mudou depois de aplicado."""
        report = RestoreReport()
        with self.registry.lock():
            entries = self.registry.load()
            for target, entry in reversed(list(entries.items())):
                if module not in (None, entry.module):
                    continue
                try:
                    current = target.read()
                    if current != entry.before:
                        if fingerprint(current) not in entry.written and not overwrite(target):
                            report.kept.append(target)
                            continue
                        target.write(entry.before)
                    if entry.before is None:
                        self._remove_dirs(entry)
                except TargetError as error:
                    report.failed.append((target, str(error)))
                    continue
                del entries[target]
                self.registry.save(entries)
                report.restored.append(target)
        return report
