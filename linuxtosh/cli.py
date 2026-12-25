import argparse
import sys
from collections.abc import Callable
from functools import partial

from linuxtosh import __version__
from linuxtosh.core.engine import ApplyError, Engine, describe
from linuxtosh.core.registry import RegistryError
from linuxtosh.core.targets import Target, TargetError
from linuxtosh.modules import (ACCENTS, DOCK_SIZES, FOLDERS, GLASS, ICON_STYLES, MAGNIFY, MODULES, NOTICES,
                               RADII, SPEEDS, Changes, accent, accent_choice, bar, dock, dock_size, firefox, icons,
                               restore as restore_modules, restored_modules, windows)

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
    report = restore_modules(engine, module, (lambda target: True) if force else ask)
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
    if report.restored and module is None:
        print("Suas escolhas ficaram guardadas. Para voltar a elas: linuxtosh reaplicar")
    return 0 if report.complete else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="linuxtosh")
    parser.add_argument("--version", action="version", version=f"Linuxtosh {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="comando", help="sem comando, abre a janela")
    commands.add_parser("estado", help="lista o que o Linuxtosh alterou")
    for name, text in (("previa", "mostra o que seria alterado"), ("aplicar", "aplica os módulos")):
        command = commands.add_parser(name, help=text)
        command.add_argument("modules", nargs="+", choices=MODULES, metavar="módulo", help=", ".join(MODULES))
        command.add_argument("--canto", type=int, choices=RADII, help="canto das janelas, em px; sem isto, mantém o atual")
        command.add_argument("--destaque", choices=ACCENTS, help="cor de destaque; sem isto, mantém a atual")
        command.add_argument("--pastas", choices=FOLDERS, help="cor das pastas; sem isto, mantém a atual")
        command.add_argument("--estilo", choices=ICON_STYLES, help="estilo dos ícones; sem isto, mantém o atual")
        command.add_argument("--aumento", choices=MAGNIFY, help="aumento dos ícones do dock ao passar o mouse")
        command.add_argument("--velocidade", choices=SPEEDS, help="velocidade da animação do aumento")
        command.add_argument("--tamanho", type=int, choices=DOCK_SIZES, metavar=f"{DOCK_SIZES[0]}-{DOCK_SIZES[-1]}",
                             help="tamanho dos ícones do dock, em px; sem isto, mantém o atual")
        command.add_argument("--vidro", choices=GLASS,
                             help="fundo da barra, dos menus, da Central e, com o módulo dock, do dock; "
                                  "sem isto, mantém o atual")
    commands.add_parser("reaplicar", help="volta ao que estava aplicado antes de restaurar")
    undo = commands.add_parser("restaurar", help="desfaz as alterações")
    undo.add_argument("--modulo", help="desfaz só este módulo")
    undo.add_argument("--forcar", action="store_true", help="desfaz também o que você mudou depois")
    options = parser.parse_args(argv[1:])
    for option, module in (("canto", "janelas"), ("destaque", "cor"), ("pastas", "icones"), ("estilo", "icones"), ("aumento", "dock"),
                           ("tamanho", "dock"), ("velocidade", "dock"), ("vidro", "barra")):
        if getattr(options, option, None) and module not in options.modules:
            parser.error(f"--{option} só vale com o módulo {module}")

    if options.command is None:
        # O resto precisa funcionar num terminal de texto, sem GTK.
        from linuxtosh.app import run
        return run()

    engine = Engine()
    modules = {name: MODULES[name] for name in getattr(options, "modules", ())}
    if "janelas" in modules:
        modules["janelas"] = partial(windows, options.canto)
    if "firefox" in modules:
        modules["firefox"] = partial(firefox, options.canto)
    if "barra" in modules:
        modules["barra"] = partial(bar, options.vidro)
    if "icones" in modules:
        modules["icones"] = partial(icons, options.pastas, options.estilo)
    try:
        applied = {entry.module for entry in engine.registry.load().values()}
        if options.command == "reaplicar":
            modules = {name: MODULES[name] for name in restored_modules(engine)}
            if not modules:
                print("Nada para reaplicar.")
        if "cor" in modules:
            modules["cor"] = partial(accent, getattr(options, "destaque", None) or accent_choice(applied))
        if "dock" in modules:
            modules["dock"] = partial(dock, getattr(options, "aumento", None),
                                      getattr(options, "tamanho", None) or dock_size(applied),
                                      getattr(options, "velocidade", None), getattr(options, "vidro", None))
        if options.command == "estado":
            return show_status(engine)
        if options.command == "previa":
            return preview(engine, modules)
        if options.command in ("aplicar", "reaplicar"):
            return apply(engine, modules)
        return restore(engine, options.modulo, options.forcar)
    except (RegistryError, ApplyError, TargetError) as error:
        print(error, file=sys.stderr)
        return 1
