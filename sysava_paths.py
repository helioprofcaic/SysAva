# -*- coding: utf-8 -*-
"""Caminhos do SysAva em desenvolvimento e no executável congelado (PyInstaller).

- Recursos empacotados (app.py, assets, .streamlit/config.toml, código) ficam em
  RESOURCES_DIR (sys._MEIPASS quando congelado).
- Dados graváveis ficam em RUNTIME_DIR:
    desenvolvimento -> raiz do repositório
    executável      -> Documentos\\SysAva (ou SYSAVA_HOME)
  Estrutura: data\\, plugins\\ (fora de data), backups\\.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

FROZEN = bool(getattr(sys, "frozen", False))
_SRC_ROOT = Path(__file__).resolve().parent


def _pasta_documentos() -> Path:
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as chave:
                valor, _ = winreg.QueryValueEx(chave, "Personal")
                if valor:
                    caminho = Path(os.path.expandvars(str(valor)))
                    if str(caminho):
                        return caminho
        except Exception:
            pass
    return Path.home() / "Documents"


if FROZEN:
    RESOURCES_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    override = str(os.environ.get("SYSAVA_HOME") or "").strip()
    RUNTIME_DIR = Path(override) if override else (_pasta_documentos() / "SysAva")
else:
    RESOURCES_DIR = _SRC_ROOT
    override = str(os.environ.get("SYSAVA_HOME") or "").strip()
    RUNTIME_DIR = Path(override) if override else _SRC_ROOT

DATA_DIR = RUNTIME_DIR / "data"
PLUGINS_DIR = RUNTIME_DIR / "plugins"
BACKUPS_DIR = RUNTIME_DIR / "backups"
LOGS_DIR = DATA_DIR / "logs"
LEGACY_PLUGINS_DIR = DATA_DIR / "repo" / "plugins"


def garantir_dirs() -> None:
    for p in (RUNTIME_DIR, DATA_DIR, PLUGINS_DIR, BACKUPS_DIR, LOGS_DIR,
              DATA_DIR / "Turmas", DATA_DIR / "repo", RUNTIME_DIR / ".streamlit"):
        try:
            p.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
    _instalar_templates()


def _instalar_templates() -> None:
    """Copia os modelos de credenciais (nunca segredos reais) para o runtime."""
    try:
        if RESOURCES_DIR.resolve() == RUNTIME_DIR.resolve():
            return
        src = RESOURCES_DIR / "templates"
        if not src.is_dir():
            return
        import shutil
        mapa = {
            "env.example": RUNTIME_DIR / ".env.example",
            "secrets.toml.example": RUNTIME_DIR / ".streamlit" / "secrets.toml.example",
            "credentials.example.json": DATA_DIR / "credentials.example.json",
            "drive_credentials.example.json": DATA_DIR / "drive_credentials.example.json",
            "LEIA-CREDENCIAIS.txt": RUNTIME_DIR / "LEIA-CREDENCIAIS.txt",
        }
        for origem, destino in mapa.items():
            arq = src / origem
            if arq.is_file() and not destino.exists():
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(arq, destino)
    except Exception:
        pass


def plugin_dir(plugin_id: str) -> Path:
    return PLUGINS_DIR / str(plugin_id)


def slug_id(texto: Any) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower() or "sem-nome"


def _ler_manifest(plugin_id: str) -> dict[str, Any]:
    arq = plugin_dir(plugin_id) / "manifest.json"
    if not arq.exists():
        return {}
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def entrada_plugin(plugin_id: str, entrypoint: str = "",
                   legados: list[Path | str] | None = None) -> Path | None:
    """Resolve o arquivo .py de entrada do plugin em plugins/<id>/manifest.json."""
    if not plugin_ativo(plugin_id):
        return None
    manifest = _ler_manifest(plugin_id)
    entry = entrypoint or str(manifest.get("entrypoint") or "")
    candidatos: list[Path] = []
    if entry:
        candidatos.append(plugin_dir(plugin_id) / entry)
    # fallback: qualquer arquivo do manifesto ou o entrypoint informado
    for c in candidatos:
        if c.exists():
            return c
    if entrypoint:
        p = plugin_dir(plugin_id) / entrypoint
        if p.exists():
            return p
    for leg in legados or []:
        p = Path(leg)
        if not p.is_absolute():
            leg_data = LEGACY_PLUGINS_DIR / leg
            if leg_data.exists():
                return leg_data
            p = RUNTIME_DIR / leg
            if p.exists():
                return p
            p = RESOURCES_DIR / leg
            if p.exists():
                return p
        elif p.exists():
            return p
    return None


def manifests_plugins() -> list[dict[str, Any]]:
    saida = []
    if not PLUGINS_DIR.exists():
        return saida
    for d in sorted(PLUGINS_DIR.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_")):
            continue
        manifest = _ler_manifest(d.name)
        if manifest:
            manifest = dict(manifest)
            manifest.setdefault("id", d.name)
            manifest["_dir"] = str(d)
            manifest["_ativo"] = d.name not in plugins_desativados()
            saida.append(manifest)
    return saida


def _disabled_file() -> Path:
    return PLUGINS_DIR / "_disabled.json"


def plugins_desativados() -> set[str]:
    try:
        dados = json.loads(_disabled_file().read_text(encoding="utf-8"))
        return {str(x) for x in dados} if isinstance(dados, list) else set()
    except Exception:
        return set()


def plugin_ativo(plugin_id: str) -> bool:
    return str(plugin_id) not in plugins_desativados()


def set_plugin_ativo(plugin_id: str, ativo: bool) -> None:
    desativados = plugins_desativados()
    if ativo:
        desativados.discard(str(plugin_id))
    else:
        desativados.add(str(plugin_id))
    PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    _disabled_file().write_text(
        json.dumps(sorted(desativados), ensure_ascii=False, indent=1), encoding="utf-8")


def remover_plugin(plugin_id: str) -> None:
    """Remove a pasta de um plugin instalado (somente filho direto de plugins/)."""
    import shutil
    alvo = (PLUGINS_DIR / str(plugin_id)).resolve()
    if alvo.parent != PLUGINS_DIR.resolve() or not alvo.is_dir():
        raise ValueError(f"Plugin inválido: {plugin_id}")
    shutil.rmtree(alvo)
    set_plugin_ativo(plugin_id, True)
