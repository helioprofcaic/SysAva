#!/usr/bin/env bash
#
# install-shortcut.sh — cria o atalho do SysAva no menu do Linux Mint
# (e, se existir, tambem um icone na Area de Trabalho).
#
# Uso:  chmod +x install-shortcut.sh && ./install-shortcut.sh
#
set -uo pipefail

APP_DIR="$(cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")" && pwd)"
RUN="$APP_DIR/run.sh"
ICON="$APP_DIR/assets/logo_sysava.png"

[ -f "$RUN" ] || { echo "run.sh nao encontrado em $APP_DIR"; exit 1; }
chmod +x "$RUN" 2>/dev/null || true
[ -f "$ICON" ] || ICON="utilities-terminal"

APPS_DIR="$HOME/.local/share/applications"
DESKTOP_FILE="$APPS_DIR/sysava.desktop"
mkdir -p "$APPS_DIR"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=SysAva
Comment=Plataforma de Ensino (Streamlit)
Exec="$RUN"
Path=$APP_DIR
Icon=$ICON
Terminal=true
Categories=Education;Development;
StartupNotify=false
EOF

chmod +x "$DESKTOP_FILE"
command -v update-desktop-database >/dev/null 2>&1 \
  && update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true

echo "Atalho instalado: $DESKTOP_FILE"
echo "Procure 'SysAva' no menu do Mint."

# Icone opcional na Area de Trabalho
DESK_DIR="$HOME/Desktop"
[ -d "$DESK_DIR" ] || DESK_DIR="$HOME/Área de Trabalho"
if [ -d "$DESK_DIR" ]; then
  cp "$DESKTOP_FILE" "$DESK_DIR/SysAva.desktop"
  chmod +x "$DESK_DIR/SysAva.desktop"
  command -v gio >/dev/null 2>&1 \
    && gio set "$DESK_DIR/SysAva.desktop" metadata::trusted true >/dev/null 2>&1 || true
  echo "Icone na Area de Trabalho: $DESK_DIR/SysAva.desktop"
  echo "Se aparecer o aviso, clique com o botao direito > 'Permitir iniciar'."
fi
