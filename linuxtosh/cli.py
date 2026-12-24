import argparse
import sys
from collections.abc import Callable
from functools import partial

from linuxtosh.core.engine import ApplyError, Engine, State
from linuxtosh.core.registry import RegistryError
from linuxtosh.core.targets import File, Target, TargetError
from linuxtosh.modules import MODULES, NOTICES, RADII, Changes, windows

Modules = dict[str, Callable[[], Changes]]


def ask(target: Target) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(f"{target} foi mudado depois do Linuxtosh. Voltar ao valor original? [s/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("s", "sim")


def show_status(engine: Engine) -> int:
    entries = engine.registry.load()
    if not entries:
        print("Nada alterado pelo Linuxtosh.")
    for entry in entries.values():
        print(f"{entry.module}: {entry.target}")
    return 0


def describe(target: Target, state: State) -> str:
    if state is None:
        return "(não existe)" if isinstance(target, File) else "(padrão)"
    if isinstance(state, dict):
        return f"(link para {state['link']})" if "link" in state else "(arquivo)"
    return state


def preview(engine: Engine, modules: Modules) -> int:
    for module, changes in modules.items():
        steps = engine.preview(module, changes())
        if not steps:
            print(f"{module}: nada a mudar")
        for step in steps:
            note = "  [mudado por você]" if step.changed_by_user else ""
            print(f"{module}: {step.target}: {describe(step.target, step.current)} → {describe(step.target, step.desired)}{note}")
    return 0


def apply(engine: Engine, modules: Modules) -> int:
    result = 0
    for module, changes in modules.items():
        try:
            steps = engine.apply(module, changes())
        except (ApplyError, TargetError) as error:
            print(f"{module}: não aplicado. {error}", file=sys.stderr)
            result = 1
        else:
            print(f"{module}: itens alterados: {len(steps)}")
            if steps and module in NOTICES:
                print(NOTICES[module])
    return result


def restore(engine: Engine, module: str | None, force: bool) -> int:
    report = engine.restore(module, (lambda target: True) if force else ask)
    for target in report.restored:
        print(f"Restaurado: {target}")
    for target in report.kept:
        print(f"Mantido, porque foi mudado depois: {target}", file=sys.stderr)
    for _, message in report.failed:
        print(f"Falhou: {message}", file=sys.stderr)
    if report.kept:
        print("Para voltar tudo ao original: linuxtosh restaurar --forcar", file=sys.stderr)
    if report.complete and not report.restored:
        print("Nada para restaurar.")
    return 0 if report.complete else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="linuxtosh")
    commands = parser.add_subparsers(dest="command", required=True, metavar="comando")
    commands.add_parser("estado", help="lista o que o Linuxtosh alterou")
    for name, text in (("previa", "mostra o que seria alterado"), ("aplicar", "aplica os módulos")):
        command = commands.add_parser(name, help=text)
        command.add_argument("modules", nargs="+", choices=MODULES, metavar="módulo", help=", ".join(MODULES))
        command.add_argument("--canto", type=int, choices=RADII, help="canto das janelas, em px; sem isto, mantém o atual")
    undo = commands.add_parser("restaurar", help="desfaz as alterações")
    undo.add_argument("--modulo", help="desfaz só este módulo")
    undo.add_argument("--forcar", action="store_true", help="desfaz também o que você mudou depois")
    options = parser.parse_args(argv[1:])
    if getattr(options, "canto", None) and "janelas" not in options.modules:
        parser.error("--canto só vale com o módulo janelas")

    engine = Engine()
    modules = {name: MODULES[name] for name in getattr(options, "modules", ())}
    if "janelas" in modules:
        modules["janelas"] = partial(windows, options.canto)
    try:
        if options.command == "estado":
            return show_status(engine)
        if options.command == "previa":
            return preview(engine, modules)
        if options.command == "aplicar":
            return apply(engine, modules)
        return restore(engine, options.modulo, options.forcar)
    except (RegistryError, ApplyError, TargetError) as error:
        print(error, file=sys.stderr)
        return 1
