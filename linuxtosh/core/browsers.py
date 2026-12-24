import glob
import os
import shlex

from gi.repository import GLib

# Vivaldi e Opera guardam a mesma preferência, mas desenham a própria barra e a ignoram.
BROWSERS = {
    "BraveSoftware/Brave-Browser": "Brave", "BraveSoftware/Brave-Browser-Beta": "Brave Beta",
    "BraveSoftware/Brave-Browser-Nightly": "Brave Nightly",
    "google-chrome": "Chrome", "google-chrome-beta": "Chrome Beta", "google-chrome-unstable": "Chrome Dev",
    "chromium": "Chromium",
    "microsoft-edge": "Edge", "microsoft-edge-beta": "Edge Beta", "microsoft-edge-dev": "Edge Dev",
}


def program_name(folder: str) -> str:
    return next((name for path, name in BROWSERS.items() if folder.endswith(f"/{path}")), os.path.basename(folder).capitalize())


def _from_launchers() -> list[str]:
    """Pastas de dados separadas, que os atalhos de apps web passam ao navegador."""
    folders = []
    for path in sorted(glob.glob(os.path.join(GLib.get_user_data_dir(), "applications", "*.desktop"))):
        try:
            with open(path, encoding="utf-8") as file:
                commands = [line for line in file if line.startswith("Exec=")]
            words = [word for line in commands for word in shlex.split(line.removeprefix("Exec="))]
        except (OSError, ValueError):
            continue
        folders += [word.partition("=")[2] for word in words if word.startswith("--user-data-dir=/")]
    return folders


def browser_profiles() -> list[tuple[str, str]]:
    """A pasta de dados e o arquivo de preferências de cada perfil."""
    home, data = GLib.get_home_dir(), GLib.get_user_data_dir()
    folders = []
    for root in (GLib.get_user_config_dir(), os.path.join(home, ".var", "app", "*", "config"),
                 os.path.join(home, "snap", "*", "current", ".config"), os.path.join(home, "snap", "*", "common")):
        for name in BROWSERS:
            folders += sorted(glob.glob(os.path.join(root, name)))
    folders += _from_launchers()
    # Nem todo app web tem atalho; a pasta de dados se reconhece pelo Local State.
    for depth in ("*", "*/*"):
        folders += [os.path.dirname(path) for path in sorted(glob.glob(os.path.join(data, depth, "Local State")))]
    return [(folder, path) for folder in dict.fromkeys(map(os.path.normpath, folders))
            for path in sorted(glob.glob(os.path.join(glob.escape(folder), "*", "Preferences")))
            if os.path.basename(os.path.dirname(path)) not in ("System Profile", "Guest Profile")]
