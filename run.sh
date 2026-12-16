#!/usr/bin/env bash
#
# run.sh — Launcher do SysAva para Linux (equivalente ao run.bat do Windows)
#
# Premissas:
#   - Projeto em disco Linux (ext4). Rodar a partir de NTFS funciona mal para venv.
#   - Python 3.11 (recomendado). Instale com:
#       sudo add-apt-repository -y ppa:deadsnakes/ppa
#       sudo apt update
#       sudo apt install -y python3.11 python3.11-venv python3.11-dev
#
# Uso:  chmod +x run.sh && ./run.sh
#
set -uo pipefail

# Sempre executa a partir da pasta do projeto
cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")" || exit 1

# ----------------------------- cores -----------------------------
if [ -t 1 ]; then
  BOLD=$(tput bold 2>/dev/null || true); GREEN=$(tput setaf 2 2>/dev/null || true)
  YELLOW=$(tput setaf 3 2>/dev/null || true); BLUE=$(tput setaf 4 2>/dev/null || true)
  RED=$(tput setaf 1 2>/dev/null || true); RESET=$(tput sgr0 2>/dev/null || true)
else
  BOLD=""; GREEN=""; YELLOW=""; BLUE=""; RED=""; RESET=""
fi
log()  { printf '%s==> %s%s\n' "$BLUE$BOLD" "$*" "$RESET"; }
ok()   { printf '%s  ok  %s%s\n' "$GREEN" "$*" "$RESET"; }
warn() { printf '%s  !!  %s%s\n' "$YELLOW" "$*" "$RESET"; }
die()  { printf '%s erro  %s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }

VENV_DIR=".sysenv"

# --------------------- Python e ambiente virtual -----------------
pick_python() {
  local c
  for c in python3.11 python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1; then echo "$c"; return 0; fi
  done
  return 1
}
PYTHON_BIN="$(pick_python)" || die "python3 nao encontrado. Instale python3.11 + -venv."
PYVER="$("$PYTHON_BIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)"
if [ "$PYVER" != "3.11" ]; then
  warn "SysAva foi feito para Python 3.11 (detectado $PYVER). Se houver erro, instale o 3.11 (ppa:deadsnakes)."
fi

# venv criado no Windows (Scripts/) ou invalido -> recria
if [ -d "$VENV_DIR" ] && [ ! -x "$VENV_DIR/bin/python" ]; then
  warn "Removendo $VENV_DIR incompativel (provavelmente criado no Windows)."
  rm -rf "$VENV_DIR"
fi
if [ ! -x "$VENV_DIR/bin/python" ]; then
  log "Criando ambiente virtual em $VENV_DIR com $PYTHON_BIN ($PYVER)..."
  "$PYTHON_BIN" -m venv "$VENV_DIR" || die "falha ao criar venv (instale python3.11-venv)."
fi
VENV_PY="$VENV_DIR/bin/python"
VENV_STREAMLIT="$VENV_DIR/bin/streamlit"

# --------------------------- dependencias ------------------------
install_deps() {
  [ -f requirements.txt ] || die "requirements.txt nao encontrado."
  log "Atualizando pip e instalando requirements (ignorando llama-cpp-python)..."
  "$VENV_PY" -m pip install --upgrade pip wheel >/dev/null 2>&1 || true
  local tmp; tmp="$(mktemp)"
  grep -viE '^[[:space:]]*llama-cpp-python' requirements.txt > "$tmp"
  "$VENV_PY" -m pip install -r "$tmp" || { rm -f "$tmp"; die "falha no pip install."; }
  rm -f "$tmp"
  ok "Dependencias instaladas."
}

install_llama() {
  warn "Instalando llama-cpp-python (opcional, compila; precisa build-essential+cmake)."
  "$VENV_PY" -m pip install "llama-cpp-python==0.1.9" \
    || warn "Falhou. Instale 'build-essential cmake' ou ignore (so afeta a API de modelos)."
}

# ----------------------- API de modelos (:8001) ------------------
start_model_api() {
  if "$VENV_PY" -c 'import llama_cpp' >/dev/null 2>&1; then
    if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | grep -q ':8001 '; then
      warn "API de modelos ja ativa na porta 8001."
    else
      log "Iniciando API de modelos (:8001) em segundo plano..."
      nohup "$VENV_PY" scripts/model_manager_api.py >/tmp/sysava_model_api.log 2>&1 &
    fi
  fi
}

# ------------------------------ apps -----------------------------
run_app() {
  local script="$1"; shift
  [ -f "$script" ] || { warn "Arquivo nao encontrado: $script"; return; }
  if ! "$VENV_PY" -c 'import streamlit' >/dev/null 2>&1; then
    install_deps
  fi
  log "streamlit run $script $*"
  PYTHONUTF8=1 \
  STREAMLIT_SERVER_ADDRESS="${STREAMLIT_SERVER_ADDRESS:-0.0.0.0}" \
  FORCE_LOCAL_MODE=1 \
    "$VENV_STREAMLIT" run "$script" "$@"
}

open_docs() {
  if [ -f apps/README.md ]; then xdg-open apps/README.md >/dev/null 2>&1 || warn "abra manualmente: apps/README.md"; else warn "apps/README.md nao encontrado."; fi
}
open_repo() { xdg-open "https://github.com/hiseg10/syava-apps" >/dev/null 2>&1 || warn "Abra: https://github.com/hiseg10/syava-apps"; }

school_name() {
  if [ -f data/Turmas/Escola.txt ]; then head -n1 data/Turmas/Escola.txt; else echo "SysAva"; fi
}

# ------------------------------ menu -----------------------------
menu() {
  start_model_api
  while true; do
    clear
    printf '%s\n' "${BOLD}========================================================${RESET}"
    printf '%s\n' "${BOLD}                 PAINEL DE CONTROLE SYSAVA (Linux)      ${RESET}"
    printf '%s\n' "${BOLD}========================================================${RESET}"
    printf '  Python: %s  |  venv: %s  |  escola: %s\n\n' "$VENV_PY" "$VENV_DIR" "$(school_name)"
    cat <<EOF
 [1] Iniciar o $(school_name) (Aplicacao Principal)
 [2] Verificador de Duplicatas (historico_aulas)
 [3] Monitor de Consumo do Supabase (Egress)
 [4] Planejamento e Registro            (porta 8510)
 [5] Down SeducTec (PDFs/videos)        (porta 8504)
 [6] Analise de Notas (dashboard/robot) (porta 8511)
 [7] Abrir documentacao dos Apps (README)
 [8] Abrir repositorio no GitHub
 [d] Reinstalar/atualizar dependencias
 [l] Instalar llama-cpp-python (API de modelos, opcional)
 [0] Sair
EOF
    printf '%s\n' "${BOLD}========================================================${RESET}"
    read -rp "Opcao: " opt
    case "$opt" in
      1) run_app app.py ;;
      2) run_app apps/duplicate_checker/duplicate_checker_streamlit.py ;;
      3) run_app apps/supabase_monitor/supabase_monitor_streamlit.py ;;
      4) run_app apps/planejamento_registro/planejamento_registro_streamlit.py --server.port 8510 ;;
      5) run_app apps/down_seductec/down_seductec_streamlit.py --server.port 8504 ;;
      6) run_app apps/analise_notas/analise_notas_streamlit.py --server.port 8511 ;;
      7) open_docs ;;
      8) open_repo ;;
      d|D) install_deps ;;
      l|L) install_llama ;;
      0|q|Q) ok "Ate mais!"; break ;;
      *) warn "Opcao invalida." ;;
    esac
    echo
    read -rp "Pressione ENTER para voltar ao menu..." _
  done
}

# --------------------------- dispatcher --------------------------
case "${1:-}" in
  --deps) install_deps; exit 0 ;;
  --app)  shift; run_app app.py; exit $? ;;
  --llama) install_llama; exit 0 ;;
  ""|menu) menu ;;
  *) die "uso: ./run.sh [--deps|--app|--llama]" ;;
esac
