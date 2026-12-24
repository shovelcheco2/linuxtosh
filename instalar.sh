#!/usr/bin/env bash
set -euo pipefail

APP_ID="io.github.shovelcheco2.Linuxtosh"
TARBALL="https://github.com/shovelcheco2/linuxtosh/archive/refs/heads/main.tar.gz"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin"

if [[ "${1:-}" == "--remover" ]]; then
  # Sem o app não há como desfazer o que ele aplicou.
  if [[ -x "$BIN/linuxtosh" ]]; then
    if ! "$BIN/linuxtosh" restaurar; then
      echo "O Linuxtosh não foi removido, porque parte das alterações continua no sistema." >&2
      exit 1
    fi
    rm -rf "${XDG_STATE_HOME:-$HOME/.local/state}/linuxtosh"
  fi
  rm -rf "$DATA/linuxtosh"
  rm -f "$BIN/linuxtosh" \
        "$DATA/applications/$APP_ID.desktop" \
        "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
  update-desktop-database "$DATA/applications" 2>/dev/null || true
  echo "Linuxtosh removido."
  exit 0
fi

if ! /usr/bin/python3 - 2>/dev/null <<'PY'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gtk, Pango
assert (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 6)
PY
then
  echo "Faltam dependências: PyGObject, GTK 4 e libadwaita 1.6 ou mais nova. No Ubuntu, instale com:" >&2
  echo "  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1" >&2
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ ! -d "$SRC/linuxtosh" ]]; then
  SRC="$(mktemp -d)"
  trap 'rm -rf "$SRC"' EXIT
  curl -fsSL "$TARBALL" | tar xz -C "$SRC" --strip-components=1
fi

rm -rf "$DATA/linuxtosh"
mkdir -p "$DATA/linuxtosh" "$BIN"
cp -r "$SRC/linuxtosh" "$DATA/linuxtosh/"
find "$DATA/linuxtosh" -name __pycache__ -prune -exec rm -rf {} +
cat > "$BIN/linuxtosh" <<SH
#!/bin/sh
PYTHONPATH="$DATA/linuxtosh" exec /usr/bin/python3 -m linuxtosh "\$@"
SH
chmod 755 "$BIN/linuxtosh"
install -Dm644 "$SRC/$APP_ID.desktop" "$DATA/applications/$APP_ID.desktop"
# O menu nem sempre tem ~/.local/bin no PATH.
sed -i "s|^Exec=.*|Exec=\"$BIN/linuxtosh\"|" "$DATA/applications/$APP_ID.desktop"
install -Dm644 "$SRC/$APP_ID.svg" "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
# O GNOME Shell só relê o tema de ícones quando a data da pasta raiz muda.
touch "$DATA/icons/hicolor"
update-desktop-database "$DATA/applications" 2>/dev/null || true

echo "Linuxtosh instalado. Abra pela grade de aplicativos."
