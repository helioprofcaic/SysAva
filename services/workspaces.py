# -*- coding: utf-8 -*-
"""Workspaces anuais: cópias independentes do banco local (data/escola_ativa.db).

Permite guardar o ano 2026 e o 2027 em arquivos SQLite separados e alternar
entre eles sem logout/sem perder a sessão do Streamlit: a troca apenas aponta
``SYSAVA_SQLITE_PATH`` para o banco do workspace, força o backend local,
recria o cliente SQLite e limpa o cache local.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime

try:
    import sysava_paths as SP
    ROOT = os.path.join(str(SP.DATA_DIR), "workspaces")
except Exception:
    ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "workspaces")

_ARQ_ESTADO = "_estado.json"
_DB_NOME = "escola_ativa.db"
_ARQ_DRIVE_SA = "drive_credentials.json"
_ENV_KEYS = (
    "SYSAVA_DB_MODE", "SYSAVA_SQLITE_PATH",
    "SYSAVA_SUPABASE_URL", "SYSAVA_SUPABASE_KEY",
    "SYSAVA_DRIVE_FOLDER_ID", "SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE",
    "SYSAVA_DRIVE_SERVICE_ACCOUNT_JSON",
)


def _estado_path() -> str:
    return os.path.join(ROOT, _ARQ_ESTADO)


def _ler_estado() -> dict:
    try:
        with open(_estado_path(), "r", encoding="utf-8") as fh:
            dados = json.load(fh)
            return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def _gravar_estado(dados: dict) -> None:
    os.makedirs(ROOT, exist_ok=True)
    with open(_estado_path(), "w", encoding="utf-8") as fh:
        json.dump(dados, fh, ensure_ascii=False, indent=1)


def _slug(texto: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower() or "workspace"


def _tamanho(path: str) -> int:
    try:
        return os.path.getsize(path) if os.path.isfile(path) else 0
    except OSError:
        return 0


def ativo() -> str | None:
    return _ler_estado().get("ativo") or None


def listar() -> list[dict]:
    if not os.path.isdir(ROOT):
        return []
    atual = ativo()
    saida = []
    for nome in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, nome)
        if not os.path.isdir(d) or nome.startswith(("_", ".")):
            continue
        meta_path = os.path.join(d, "workspace.json")
        if not os.path.isfile(meta_path):
            continue
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except Exception:
            continue
        db_file = os.path.join(d, _DB_NOME)
        meta["id"] = nome
        meta["ativo"] = nome == atual
        meta["tamanho_mb"] = round(_tamanho(db_file) / 1024 / 1024, 1)
        meta["existe_db"] = os.path.isfile(db_file)
        meta["drive_sa_propria"] = os.path.isfile(os.path.join(d, _ARQ_DRIVE_SA))
        meta["db_mode"] = meta.get("db_mode") or ("auto" if (meta.get("supabase_url") or meta.get("supabase_key")) else "local")
        saida.append(meta)
    return saida


def _copiar_sqlite(origem: str, destino: str) -> None:
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    src = sqlite3.connect(origem)
    try:
        dst = sqlite3.connect(destino)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def criar(nome: str, ano=None, origem_db: str | None = None, *,
          drive_folder_id: str = "", drive_sa_json: str | None = None,
          supabase_url: str = "", supabase_key: str = "",
          db_mode: str | None = None) -> dict:
    """Cria um workspace copiando o banco atual (ou um .db de backup)."""
    nome = str(nome or "").strip()
    if not nome:
        raise ValueError("Informe um nome para o workspace.")
    if origem_db:
        if not os.path.isfile(origem_db):
            raise FileNotFoundError(f"Banco de origem não encontrado: {origem_db}")
        origem = origem_db
    else:
        try:
            from services import db_sqlite
            origem = db_sqlite.db_path()
        except Exception:
            origem = os.path.join(ROOT, "..", "escola_ativa.db")
        if not os.path.isfile(origem):
            raise FileNotFoundError(f"Banco atual não encontrado: {origem}")

    base = _slug(f"{ano}-{nome}" if ano else nome)
    ws_id, i = base, 2
    while os.path.exists(os.path.join(ROOT, ws_id)):
        ws_id = f"{base}-{i}"
        i += 1
    d = os.path.join(ROOT, ws_id)
    os.makedirs(d, exist_ok=True)
    _copiar_sqlite(origem, os.path.join(d, _DB_NOME))
    if drive_sa_json:
        _salvar_drive_sa(d, drive_sa_json)
    supabase_url = str(supabase_url or "").strip()
    supabase_key = str(supabase_key or "").strip()
    modo = db_mode if db_mode in ("auto", "online", "local") else (
        "auto" if (supabase_url or supabase_key) else "local")
    meta = {
        "id": ws_id,
        "nome": nome,
        "ano": int(ano) if ano not in (None, "") else None,
        "criado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": os.path.basename(origem),
        "drive_folder_id": str(drive_folder_id or "").strip() or None,
        "supabase_url": supabase_url or None,
        "supabase_key": supabase_key or None,
        "db_mode": modo,
    }
    with open(os.path.join(d, "workspace.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    return meta


def _salvar_drive_sa(pasta_ws: str, texto: str) -> None:
    try:
        info = json.loads(texto)
    except Exception as exc:
        raise ValueError(f"JSON da service account inválido: {exc}") from exc
    if not isinstance(info, dict):
        raise ValueError("O JSON da service account precisa ser um objeto.")
    with open(os.path.join(pasta_ws, _ARQ_DRIVE_SA), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=2)


def atualizar_contexto(ws_id: str, *, drive_folder_id: str,
                       drive_sa_json: str | None = None,
                       supabase_url: str = "", supabase_key: str = "",
                       db_mode: str | None = None) -> dict:
    """Atualiza Drive/Supabase de um workspace (None no JSON mantém o arquivo)."""
    d = os.path.join(ROOT, str(ws_id))
    meta_path = os.path.join(d, "workspace.json")
    if not os.path.isfile(meta_path):
        raise FileNotFoundError(f"Workspace não encontrado: {ws_id}")
    with open(meta_path, "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    if drive_sa_json is not None:
        if str(drive_sa_json).strip():
            _salvar_drive_sa(d, drive_sa_json)
        else:
            try:
                os.remove(os.path.join(d, _ARQ_DRIVE_SA))
            except FileNotFoundError:
                pass
    supabase_url = str(supabase_url or "").strip()
    supabase_key = str(supabase_key or "").strip()
    meta["drive_folder_id"] = str(drive_folder_id or "").strip() or None
    meta["supabase_url"] = supabase_url or None
    meta["supabase_key"] = supabase_key or None
    meta["db_mode"] = db_mode if db_mode in ("auto", "online", "local") else (
        "auto" if (supabase_url or supabase_key) else "local")
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    if ativo() == str(ws_id):
        ativar(ws_id)
    return meta


def _aplicar_backend() -> None:
    try:
        from services import database, local_cache
        database.reset_backend()
        local_cache.invalidate()
        local_cache.invalidate_scores()
    except Exception:
        pass


def _ler_meta(ws_id: str) -> dict:
    try:
        with open(os.path.join(ROOT, str(ws_id), "workspace.json"), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _aplicar_env_contexto(ws_id: str) -> None:
    d = os.path.join(ROOT, str(ws_id))
    meta = _ler_meta(ws_id)
    db_file = os.path.join(d, _DB_NOME)
    if not os.path.isfile(db_file):
        raise FileNotFoundError(f"Workspace sem banco: {ws_id}")
    modo = meta.get("db_mode") or (
        "auto" if (meta.get("supabase_url") or meta.get("supabase_key")) else "local")

    os.environ["SYSAVA_DB_MODE"] = modo
    os.environ["SYSAVA_SQLITE_PATH"] = os.path.abspath(db_file)
    for chave, valor in (
        ("SYSAVA_SUPABASE_URL", meta.get("supabase_url")),
        ("SYSAVA_SUPABASE_KEY", meta.get("supabase_key")),
        ("SYSAVA_DRIVE_FOLDER_ID", meta.get("drive_folder_id")),
    ):
        if valor:
            os.environ[chave] = str(valor)
        else:
            os.environ.pop(chave, None)
    sa_file = os.path.join(d, _ARQ_DRIVE_SA)
    if os.path.isfile(sa_file):
        os.environ["SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE"] = os.path.abspath(sa_file)
        os.environ.pop("SYSAVA_DRIVE_SERVICE_ACCOUNT_JSON", None)
    else:
        os.environ.pop("SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE", None)
        os.environ.pop("SYSAVA_DRIVE_SERVICE_ACCOUNT_JSON", None)


def ativar(ws_id: str | None) -> None:
    """Ativa um workspace (ou None/'padrao' para voltar ao contexto padrão)."""
    estado = _ler_estado()
    if not ws_id or str(ws_id).lower() in ("padrao", "padrão", "default"):
        anterior = estado.get("env_anterior") or {}
        for chave in _ENV_KEYS:
            valor = anterior.get(chave)
            if valor is not None:
                os.environ[chave] = valor
            else:
                os.environ.pop(chave, None)
        _gravar_estado({"ativo": None})
        _aplicar_backend()
        return

    if "env_anterior" not in estado:
        estado["env_anterior"] = {k: os.environ.get(k) for k in _ENV_KEYS}
    _aplicar_env_contexto(ws_id)
    estado["ativo"] = str(ws_id)
    _gravar_estado(estado)
    _aplicar_backend()


def aplicar_ativo() -> None:
    """Reaplica no processo o workspace ativo salvo em disco (usado no boot)."""
    ws = ativo()
    if not ws:
        return
    try:
        _aplicar_env_contexto(ws)
    except FileNotFoundError:
        pass


def remover(ws_id: str) -> None:
    if ativo() == str(ws_id):
        ativar(None)
    alvo = os.path.join(ROOT, str(ws_id))
    if os.path.abspath(alvo).startswith(os.path.abspath(ROOT) + os.sep) and os.path.isdir(alvo):
        shutil.rmtree(alvo)


def bancos_disponiveis(pasta_backups: str) -> list[dict]:
    """Lista arquivos .db em data/backups que podem virar workspace."""
    saida = []
    if not os.path.isdir(pasta_backups):
        return saida
    for r, _, fs in os.walk(pasta_backups):
        for f in fs:
            if not f.lower().endswith(".db"):
                continue
            p = os.path.join(r, f)
            rel = os.path.relpath(p, pasta_backups)
            saida.append({"label": rel.replace("\\", "/"), "path": p,
                          "tamanho_mb": round(_tamanho(p) / 1024 / 1024, 1)})
    return sorted(saida, key=lambda x: x["label"].lower())
