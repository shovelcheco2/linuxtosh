import os
import shutil
import tarfile
from dataclasses import dataclass

from linuxtosh.core.errors import TargetError
from linuxtosh.core.icons import COMMIT, MARKER, download

NAME = "Linuxtosh-seta"
VERSION = COMMIT[:7]
# O que faltar no tema vem do cursor do Ubuntu.
INDEX = f"[Icon Theme]\nName={NAME}\nInherits=Yaru\n"


@dataclass(frozen=True)
class CursorTheme:
    """Cursores MacTahoe instalados da origem. O estado é a versão."""
    root: str

    def __str__(self) -> str:
        return f"cursores em {self.root}"

    @property
    def folder(self) -> str:
        return os.path.join(self.root, NAME)

    def read(self) -> str | None:
        try:
            with open(os.path.join(self.folder, MARKER), encoding="utf-8") as file:
                return file.read()
        except FileNotFoundError:
            pass
        except OSError as error:
            raise TargetError(f"{self}: {error.strerror}") from error
        if os.path.lexists(self.folder):
            raise TargetError(f"{self.folder} já existe e não foi criado pelo Linuxtosh")
        return None

    def normalize(self, state: str | None) -> str | None:
        return state

    def write(self, state: str | None) -> None:
        current = self.read()
        try:
            if state is None:
                if current is not None:
                    shutil.rmtree(self.folder)
            elif state != current:
                self._install(state)
        except (OSError, tarfile.TarError, EOFError) as error:
            reason = getattr(error, "reason", None) or getattr(error, "strerror", None) or error
            raise TargetError(f"não foi possível instalar os cursores: {reason}") from error

    def _install(self, state: str) -> None:
        with download(self.root) as source:
            ready = os.path.join(source, "cursors", "dist")
            with open(os.path.join(ready, "index.theme"), "w", encoding="utf-8") as file:
                file.write(INDEX)
            with open(os.path.join(ready, MARKER), "w", encoding="utf-8") as file:
                file.write(state)
            shutil.rmtree(self.folder, ignore_errors=True)
            os.replace(ready, self.folder)

    def missing_parents(self) -> list[str]:
        return []

    def to_dict(self) -> dict:
        return {"tipo": "cursores", "raiz": self.root}
