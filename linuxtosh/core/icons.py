import gzip
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass

from linuxtosh.core.errors import TargetError

COMMIT = "839848b9a8a38a92a6936e30c4abe35cc6f2546d"
URL = f"https://codeload.github.com/vinceliuice/MacTahoe-icon-theme/tar.gz/{COMMIT}"
# Do tar já descompactado: o GitHub pode mudar a compressão sem mudar o conteúdo.
SHA256 = "3c54833f2306d3c668b024f7df8d36a803852082fbcf688750e282aa2852d479"

NAME = "Linuxtosh"
VARIANTS = ("", "-light", "-dark")
MARKER = ".linuxtosh"
SOURCES = ".pastas"
TEMPLATE_COLOR = "#006efd"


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
            if current is None or current.split()[0] != version:
                self._install()
            self._paint(color)
            with open(self._marker(), "w", encoding="utf-8") as file:
                file.write(state)
        except (OSError, tarfile.TarError, EOFError, subprocess.SubprocessError) as error:
            if current is None:
                for folder in self._folders():
                    shutil.rmtree(folder, ignore_errors=True)
            reason = getattr(error, "reason", None) or getattr(error, "strerror", None) or error
            raise TargetError(f"não foi possível instalar os ícones: {reason}") from error

    def _install(self) -> None:
        with urllib.request.urlopen(URL, timeout=30) as response:
            data = gzip.decompress(response.read())
        if hashlib.sha256(data).hexdigest() != SHA256:
            raise TargetError("o pacote de ícones baixado não confere com o esperado")
        os.makedirs(self.root, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".linuxtosh-", dir=self.root) as work:
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                archive.extractall(work, filter="data")
            source = os.path.join(work, f"MacTahoe-icon-theme-{COMMIT}")
            output = os.path.join(work, "pronto")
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

    def _paint(self, color: str) -> None:
        main, _, dark = self._folders()
        source = os.path.join(main, SOURCES, "original" if color == "original" else "molde")
        for name in os.listdir(source):
            with open(os.path.join(source, name), encoding="utf-8") as file:
                drawing = file.read()
            if color != "original":
                drawing = drawing.replace(TEMPLATE_COLOR, color)
            for folder in (main, dark):
                with open(os.path.join(folder, "places", "scalable", name), "w", encoding="utf-8") as file:
                    file.write(drawing)
        for folder in (main, dark):
            # O GTK só relê o tema quando a data da pasta raiz muda.
            os.utime(folder)
            _refresh_cache(folder)

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "icones", "raiz": self.root}


def _refresh_cache(folder: str) -> None:
    subprocess.run(["gtk-update-icon-cache", "-qf", folder], check=True, capture_output=True, timeout=60)
