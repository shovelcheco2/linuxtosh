import gzip
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib

from linuxtosh.core.errors import TargetError
from linuxtosh.core.folders import FOLDERS, SYMBOLS, icon_name, with_symbol

COMMIT = "839848b9a8a38a92a6936e30c4abe35cc6f2546d"
URL = f"https://codeload.github.com/vinceliuice/MacTahoe-icon-theme/tar.gz/{COMMIT}"
# Do tar já descompactado: o GitHub pode mudar a compressão sem mudar o conteúdo.
SHA256 = "3c54833f2306d3c668b024f7df8d36a803852082fbcf688750e282aa2852d479"

NAME = "Linuxtosh"
VARIANTS = ("", "-light", "-dark")
MARKER = ".linuxtosh"
SOURCES = ".pastas"
TEMPLATE_COLOR = "#006efd"
# Muda quando o que é desenhado aqui muda, para uma instalação antiga ser repintada sem baixar de novo.
VERSION = f"{COMMIT[:7]}.4"

FILES_COLOR = "#56a9e6"
FILES_ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><defs>\
<linearGradient id="luz" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".16"/>\
<stop offset="1" stop-opacity=".12"/></linearGradient>\
<linearGradient id="frente" x2="0" y2="1"><stop stop-color="#fff"/><stop offset="1" stop-color="#e9eef6"/>\
</linearGradient></defs>\
<rect x="4" y="4" width="56" height="56" rx="13" fill="{color}"/>\
<rect x="4" y="4" width="56" height="56" rx="13" fill="url(#luz)"/>\
<path d="M13 23a4 4 0 0 1 4-4h9.2a4 4 0 0 1 2.9 1.2l1.7 1.8H47a4 4 0 0 1 4 4v16H13z" fill="#fff" opacity=".62"/>\
<rect x="13" y="26.5" width="38" height="21" rx="4" fill="url(#frente)"/></svg>
"""

# A decoração do Qt 6 no Wayland não lê CSS: procura window-*-symbolic.svg em qualquer pasta do tema.
# O GTK prefere o .symbolic.png vizinho, então o círculo aparece só no Qt.
WINDOW_BUTTONS = {"close": "255,95,87", "minimize": "254,188,46", "maximize": "40,200,64", "restore": "40,200,64"}
# Um tamanho por pasta: o PNG ampliado pelo GTK fica borrado.
WINDOW_DIRS = {f"janela/{size}@{scale}x": (size, scale) for size in (16, 24, 32, 48, 64) for scale in (1, 2)}
WINDOW_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\
<circle cx="8" cy="8" r="6" fill="rgb({color})"/></svg>
"""


@contextmanager
def download(root: str) -> Iterator[str]:
    """Entrega a pasta do projeto MacTahoe, apagada na saída; fica em "root" para o resultado poder ser só movido."""
    with urllib.request.urlopen(URL, timeout=30) as response:
        data = gzip.decompress(response.read())
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise TargetError("o pacote do MacTahoe baixado não confere com o esperado")
    os.makedirs(root, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".linuxtosh-", dir=root) as work:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(work, filter="data")
        yield os.path.join(work, f"MacTahoe-icon-theme-{COMMIT}")


@dataclass(frozen=True)
class IconTheme:
    """Tema MacTahoe instalado da origem. O estado é "versão cor", com a cor das pastas ou "original"."""
    root: str

    def __str__(self) -> str:
        return f"tema de ícones em {self.root}"

    def _folders(self) -> list[str]:
        return [os.path.join(self.root, NAME + variant) for variant in VARIANTS]

    def _marker(self) -> str:
        return os.path.join(self._folders()[0], MARKER)

    def read(self) -> str | None:
        try:
            with open(self._marker(), encoding="utf-8") as file:
                return file.read()
        except FileNotFoundError:
            pass
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error
        for folder in self._folders():
            if os.path.lexists(folder):
                raise TargetError(f"{folder} já existe e não foi criado pelo Linuxtosh")
        return None

    def normalize(self, state: str | None) -> str | None:
        return state

    def write(self, state: str | None) -> None:
        current = self.read()
        try:
            if state is None:
                # O marcador sai por último: sem ele, uma remoção interrompida não poderia ser retomada.
                for folder in reversed(self._folders()):
                    if os.path.isdir(folder):
                        shutil.rmtree(folder)
                return
            version, color = state.split()
            if current is None or current.split()[0].split(".")[0] != version.split(".")[0]:
                self._install()
            self._paint(color)
            with open(self._marker(), "w", encoding="utf-8") as file:
                file.write(state)
        except (OSError, tarfile.TarError, EOFError, subprocess.SubprocessError, GLib.Error) as error:
            if current is None:
                for folder in self._folders():
                    shutil.rmtree(folder, ignore_errors=True)
            reason = getattr(error, "reason", None) or getattr(error, "strerror", None) or error
            raise TargetError(f"não foi possível instalar os ícones: {reason}") from error

    def _install(self) -> None:
        with download(self.root) as source:
            output = os.path.join(source, "pronto")
            os.mkdir(output)
            subprocess.run([os.path.join(source, "install.sh"), "-d", output, "-n", NAME],
                           check=True, capture_output=True, timeout=300)
            main = os.path.join(output, NAME)
            for variant in VARIANTS:
                folder = os.path.join(output, NAME + variant)
                for cursors in ("cursors", "cursors_scalable"):
                    shutil.rmtree(os.path.join(folder, cursors), ignore_errors=True)
                index = os.path.join(folder, "index.theme")
                with open(index, encoding="utf-8") as file:
                    text = file.read()
                with open(index, "w", encoding="utf-8") as file:
                    file.write(text.replace("Name=MacTahoe", f"Name={NAME}{variant}", 1))
            template = os.path.join(source, "colors", "color-blue")
            shutil.copytree(template, os.path.join(main, SOURCES, "molde"))
            os.mkdir(os.path.join(main, SOURCES, "original"))
            for name in os.listdir(template):
                shutil.copy(os.path.join(main, "places", "scalable", name), os.path.join(main, SOURCES, "original"))
            for folder in self._folders():
                shutil.rmtree(folder, ignore_errors=True)
                os.replace(os.path.join(output, os.path.basename(folder)), folder)

    def _drawing(self, name: str, color: str) -> str:
        source = os.path.join(self._folders()[0], SOURCES, "original" if color == "original" else "molde")
        with open(os.path.join(source, name), encoding="utf-8") as file:
            return file.read().replace(TEMPLATE_COLOR, color)

    def _paint(self, color: str) -> None:
        main, _, dark = self._folders()
        drawings = {name: self._drawing(name, color) for name in os.listdir(os.path.join(main, SOURCES, "molde"))}
        for choice, value in {"geral": color, **FOLDERS}.items():
            plain = self._drawing("folder.svg", value)
            drawings[icon_name(choice, "nenhum") + ".svg"] = plain
            for symbol in SYMBOLS:
                drawings[icon_name(choice, symbol) + ".svg"] = with_symbol(plain, symbol)
        for folder in (main, dark):
            for name, drawing in drawings.items():
                with open(os.path.join(folder, "places", "scalable", name), "w", encoding="utf-8") as file:
                    file.write(drawing)
        with open(os.path.join(main, "apps", "scalable", "file-manager.svg"), "w", encoding="utf-8") as file:
            file.write(FILES_ICON.format(color=FILES_COLOR if color == "original" else color))
        self._window_buttons()
        for folder in self._folders():
            # O GTK só relê o tema quando a data da pasta raiz muda.
            os.utime(folder)
            _refresh_cache(folder)

    def _window_buttons(self) -> None:
        main, _, dark = self._folders()
        kept = os.path.join(main, SOURCES, "janela")
        os.makedirs(kept, exist_ok=True)
        for button, color in WINDOW_BUTTONS.items():
            name = f"window-{button}-symbolic"
            glyph = os.path.join(kept, name + ".svg")
            if not os.path.exists(glyph):
                shutil.copy(os.path.join(main, "actions", "symbolic", name + ".svg"), glyph)
            # O Qt fica com o primeiro arquivo que achar, em ordem imprevisível: o desenho original sai.
            for folder in (main, dark):
                original = os.path.join(folder, "actions", "symbolic", name + ".svg")
                for icon in os.scandir(os.path.dirname(original)):
                    # Outros nomes, como close-symbolic, são links para ele.
                    if icon.is_symlink() and os.path.realpath(icon.path) == os.path.realpath(original):
                        os.remove(icon.path)
                        shutil.copy(glyph, icon.path)
                with suppress(FileNotFoundError):
                    os.remove(original)
            for folder in self._folders():
                for directory, (size, scale) in WINDOW_DIRS.items():
                    path = os.path.join(folder, directory, name)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path + ".svg", "w", encoding="utf-8") as file:
                        file.write(WINDOW_SVG.format(color=color))
                    _symbolic_png(glyph, size * scale, path + ".symbolic.png")
        for folder in self._folders():
            _list_directories(os.path.join(folder, "index.theme"))

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "icones", "raiz": self.root}


def _symbolic_png(source: str, size: int, target: str) -> None:
    """O PNG simbólico guarda em preto o que o GTK deve pintar com a cor do texto."""
    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(source, size, size)
    pixels = bytearray(pixbuf.get_pixels())
    for channel in range(3):
        pixels[channel::4] = bytes(len(pixels) // 4)
    black = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(pixels)), pixbuf.get_colorspace(), True, 8,
                                            size, size, pixbuf.get_rowstride())
    black.savev(target, "png", [], [])


def _list_directories(index: str) -> None:
    with open(index, encoding="utf-8") as file:
        text = file.read()
    if f"[{next(iter(WINDOW_DIRS))}]" in text:
        return
    text = text.replace("Directories=", f"Directories={','.join(WINDOW_DIRS)},", 1)
    for directory, (size, scale) in WINDOW_DIRS.items():
        text += f"\n[{directory}]\nSize={size}\nScale={scale}\nContext=Actions\nType=Fixed\n"
    with open(index, "w", encoding="utf-8") as file:
        file.write(text)


def _refresh_cache(folder: str) -> None:
    subprocess.run(["gtk-update-icon-cache", "-qf", folder], check=True, capture_output=True, timeout=60)
