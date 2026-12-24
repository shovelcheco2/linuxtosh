import glob
import os
from dataclasses import dataclass, field

DEFAULT_PRESET = "Golden Gate"
SMALL_DOCK = 36
# Altura em pixels lógicos, já com a escala da tela descontada.
LOW_SCREEN = 900
LOW_MEMORY = 8
MEMORY_SIZES = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64)
# Placas antigas, de máquina virtual ou sem aceleração.
WEAK_DRIVERS = {"radeon", "nouveau", "gma500", "ast", "mgag200", "bochs-drm", "cirrus-qemu", "qxl", "vboxvideo",
                "virtio-pci", "virtio_gpu", "vmwgfx", "simple-framebuffer"}


@dataclass(frozen=True)
class Machine:
    memory: int | None = None
    screen_height: int | None = None
    weak_graphics: bool = False
    battery: bool = False
    firefox: bool = True
    browsers: bool = True


@dataclass
class Suggestions:
    """O que fica em None não é sugerido e continua como está."""
    preset: str = DEFAULT_PRESET
    glass: str | None = None
    magnify: str | None = None
    dock_size: int | None = None
    reasons: list[tuple[str, str]] = field(default_factory=list)


def suggest(machine: Machine) -> Suggestions:
    result = Suggestions()
    tweaks = []
    cause = None
    if machine.weak_graphics:
        cause = "A placa de vídeo é simples"
    elif machine.memory and machine.memory <= LOW_MEMORY:
        cause = f"O computador tem {machine.memory} GB de memória"

    if cause:
        result.glass = "solido"
        tweaks.append(("Vidro sólido", f"{cause}: sem transparência, a tela fica um pouco mais leve"))
    if cause or machine.battery:
        result.magnify = "desligado"
        reason = "Menos animação ajuda a poupar a bateria" if machine.battery else f"{cause}: menos animação ajuda"
        tweaks.append(("Dock sem aumento", reason))
    if machine.screen_height and machine.screen_height < LOW_SCREEN:
        result.dock_size = SMALL_DOCK
        tweaks.append(("Ícones menores no dock", "A tela é baixa: sobra mais espaço para as janelas"))

    style = ("Liga tudo, menos a tela de bloqueio, com as cores e os cantos do macOS mais novo" if tweaks
             else "Este computador dá conta do visual completo")
    result.reasons = [(f"Estilo {result.preset}", style), *tweaks]
    if not machine.firefox:
        result.reasons.append(("Firefox de fora", "Nenhum perfil do Firefox foi encontrado"))
    if not machine.browsers:
        result.reasons.append(("Navegadores de fora", "Nenhum perfil do Brave, Chrome, Chromium ou Edge foi encontrado"))
    return result


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read().strip()
    except OSError:
        return ""


def _memory(proc: str) -> int | None:
    for line in _read(os.path.join(proc, "meminfo")).splitlines():
        if line.startswith("MemTotal:"):
            size = int(line.split()[1]) / 1024 ** 2
            # O sistema mostra um pouco menos do que a memória instalada.
            return next((known for known in MEMORY_SIZES if known >= size), round(size))
    return None


def _weak_graphics(sys: str) -> bool:
    drivers = set()
    for path in glob.glob(os.path.join(sys, "class", "drm", "card[0-9]*", "device", "uevent")):
        drivers |= {line[len("DRIVER="):] for line in _read(path).splitlines() if line.startswith("DRIVER=")}
    # Sem informação, não se supõe que a placa seja fraca.
    return bool(drivers) and drivers <= WEAK_DRIVERS


def _battery(sys: str) -> bool:
    # Mouse e teclado sem fio também têm bateria, com o escopo "Device".
    return any(_read(os.path.join(supply, "type")) == "Battery" and _read(os.path.join(supply, "scope")) != "Device"
               for supply in glob.glob(os.path.join(sys, "class", "power_supply", "*")))


def read_machine(screen_height: int | None, firefox: bool, sys: str = "/sys", proc: str = "/proc",
                 browsers: bool = True) -> Machine:
    return Machine(_memory(proc), screen_height, _weak_graphics(sys), _battery(sys), firefox, browsers)
