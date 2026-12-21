# -*- coding: utf-8 -*-
"""Wizard do Portal iSeduc: extrai dados do professor e importa no SysAva.

Passos para o professor:
  1. Na página Portal → 🧙 Wizard, clicar para abrir o iSeduc e fazer login manual.
  2. O robô extrai professor, escola(s), turmas, disciplinas e alunos e salva
     um pacote local de cadastros.
  3. Configure o Supabase em Admin → Setup (criando as tabelas pelo
     docs/DATABASE_MODEL.md); o SysAva importa o pacote automaticamente.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sysava_paths as SP


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def status_file() -> Path:
    SP.garantir_dirs()
    return SP.DATA_DIR / "wizard_status.json"


def result_file() -> Path:
    SP.garantir_dirs()
    return SP.DATA_DIR / "wizard_portal.json"


def import_file() -> Path:
    SP.garantir_dirs()
    return SP.DATA_DIR / "wizard_import.json"


def _log_file(run_id: str) -> Path:
    d = Path(SP.LOGS_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d / f"wizard_portal_{run_id}.log"


def _gravar(caminho: Path, dados: dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def _ler(caminho: Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if not caminho.exists():
        return dict(default or {})
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else dict(default or {})
    except Exception:
        return dict(default or {})


def iniciar_wizard(timeout_login: int = 600) -> str:
    SP.garantir_dirs()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:4]
    st_path = status_file()
    log_path = _log_file(run_id)
    status = {
        "run_id": run_id, "estado": "iniciando",
        "mensagem": "Abrindo o navegador do portal iSeduc...",
        "iniciado_em": _agora(), "atualizado_em": _agora(),
        "log_file": str(log_path), "resultado": None, "erro": None,
    }
    _gravar(st_path, status)
    modulo = "services.portal_wizard_job"
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--run-module", modulo]
    else:
        cmd = [sys.executable, "-m", modulo]
    cmd += ["--run-id", run_id, "--status-file", str(st_path),
            "--log-file", str(log_path), "--result-file", str(result_file()),
            "--timeout-login", str(int(timeout_login))]
    kwargs = {"cwd": str(SP.RUNTIME_DIR)}
    try:
        from dotenv import load_dotenv
        pass
    except Exception:
        pass
    env = os.environ.copy()
    env.setdefault("SYSAVA_HOME", str(SP.RUNTIME_DIR))
    kwargs["env"] = env
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(cmd, **kwargs)
    return run_id


def ler_status() -> dict[str, Any]:
    return _ler(status_file())


def esta_rodando() -> bool:
    st = ler_status()
    return st.get("estado") in ("iniciando", "aguardando_login", "coletando")


def carregar_resultado() -> dict[str, Any]:
    return _ler(result_file())


def _pacote_de_workspace(ws: dict[str, Any]) -> dict[str, Any]:
    from services import cadastros_prof_iseduc as cad_prof
    prof = ws.get("professor") or {}
    escola = ws.get("escola") or {}
    turmas = cad_prof._turmas_normalizadas([
        dict(t, nome_portal=t.get("nome_portal") or t.get("portal_name") or t.get("nome"))
        for t in (ws.get("turmas") or [])
    ])
    dados = {
        "schema_version": cad_prof.SCHEMA_VERSION,
        "tipo": cad_prof.TIPO,
        "gerado_em": _agora(),
        "gerado_por": "sysava_wizard",
        "workspace_id": str(ws.get("id") or ""),
        "ano_letivo": ws.get("ano_letivo"),
        "professor": {
            "nome": str(prof.get("nome") or "").strip(),
            "ra": str(prof.get("ra") or "").strip(),
            "perfil": str(prof.get("perfil") or "Professor(a)"),
            "email": str(prof.get("email") or "").strip(),
        },
        "escola": {
            "nome": str(escola.get("nome") or "").strip(),
            "inep": str(escola.get("inep") or "").strip(),
            "entidade_id": str(escola.get("entidade_id") or "").strip(),
            "gre": str(escola.get("gre") or "").strip(),
            "telefone": str(escola.get("telefone") or "").strip(),
            "email": str(escola.get("email") or "").strip(),
            "endereco": str(escola.get("endereco") or "").strip(),
        },
        "portal": dict(ws.get("portal") or {}),
        "turmas": turmas,
        "disciplinas": sorted({d for t in turmas for d in (t.get("disciplinas") or [])}),
    }
    dados["resumo"] = cad_prof.resumo_pacote(dados)
    return dados


def construir_pacotes(resultado: dict[str, Any]) -> list[dict[str, Any]]:
    return [_pacote_de_workspace(w) for w in (resultado.get("workspaces") or []) if isinstance(w, dict)]


def resumo_resultado(resultado: dict[str, Any] | None = None) -> dict[str, Any]:
    res = resultado if resultado is not None else carregar_resultado()
    pacotes = res.get("pacotes") or []
    turmas = sum(int((p.get("resumo") or {}).get("turmas") or 0) for p in pacotes)
    alunos = sum(int((p.get("resumo") or {}).get("alunos") or 0) for p in pacotes)
    disciplinas = sum(int((p.get("resumo") or {}).get("disciplinas") or 0) for p in pacotes)
    return {
        "extraido_em": res.get("extraido_em") or "",
        "professor": res.get("professor") or {},
        "ano_letivo": res.get("ano_letivo") or "",
        "escolas": [((p.get("escola") or {}).get("nome") or "?") for p in pacotes],
        "pacotes": len(pacotes), "turmas": turmas, "alunos": alunos,
        "disciplinas": disciplinas,
    }


def ja_importado(resultado: dict[str, Any] | None = None) -> bool:
    res = resultado if resultado is not None else carregar_resultado()
    if not res:
        return False
    imp = _ler(import_file())
    return bool(imp.get("extraido_em") and imp.get("extraido_em") == res.get("extraido_em")
                and imp.get("ok"))


def importar_resultado(resultado: dict[str, Any] | None = None, *,
                       aplicar: bool = True) -> dict[str, Any]:
    from services import cadastros_prof_iseduc as cad_prof
    from services import database as db

    res = resultado if resultado is not None else carregar_resultado()
    pacotes = res.get("pacotes") or []
    if not pacotes:
        return {"ok": False, "erro": "Nenhum dado extraído do portal ainda. Use o Wizard no Portal primeiro."}
    if not db.is_db_connected():
        return {"ok": False, "pendente": True,
                "mensagem": "Supabase ainda não configurado. Vá em Admin → Setup, configure as credenciais e rode o SQL do DATABASE_MODEL.md."}
    if not db.check_db_structure():
        return {"ok": False, "pendente": True,
                "mensagem": "Estrutura do banco ainda não existe. Em Admin → Setup, copie/execute o SQL do DATABASE_MODEL.md e tente novamente."}
    try:
        sb = getattr(db, "supabase", None)
        if sb is not None:
            sb.table("app_users").select("username, status, is_active, is_portal").limit(1).execute()
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False, "pendente": True,
            "mensagem": (
                "Estrutura do banco está desatualizada (ex.: coluna status/is_portal em app_users). "
                "Em Admin → Setup, copie e execute novamente o SQL atualizado do DATABASE_MODEL.md. "
                f"Detalhe: {str(exc)[:180]}"
            ),
        }
    logs: list[str] = []
    erros: list[str] = []
    pacotes_res = []
    for i, pacote in enumerate(pacotes, 1):
        nome = (pacote.get("escola") or {}).get("nome") or f"escola {i}"
        try:
            r = cad_prof.importar_pacote(pacote, aplicar=aplicar)
            pacotes_res.append({"escola": nome, "ok": bool(r.get("ok")),
                                "resumo": r.get("resumo") or {},
                                "erros": r.get("erros") or []})
            logs.extend(r.get("log") or [])
            if not r.get("ok"):
                erros.extend(r.get("erros") or [f"falha ao importar {nome}"])
        except Exception as exc:  # noqa: BLE001
            erros.append(f"{nome}: {str(exc)[:200]}")
            pacotes_res.append({"escola": nome, "ok": False, "erros": [str(exc)[:200]]})
    ok = bool(pacotes_res) and not erros and all(p.get("ok") for p in pacotes_res)
    if aplicar:
        _gravar(import_file(), {
            "extraido_em": res.get("extraido_em") or "",
            "importado_em": _agora(), "ok": ok,
            "erros": erros, "pacotes": pacotes_res,
        })
    return {"ok": ok, "aplicado": bool(aplicar), "pacotes": pacotes_res,
            "logs": logs[-200:], "erros": erros, "resumo": resumo_resultado(res)}


def dados_ausentes() -> bool:
    """True quando o banco está zerado/sem escola/turmas/disciplinas."""
    try:
        from services import database as db
        if not db.is_db_connected() or not db.check_db_structure():
            return True
        school = db.get_school()
        classes = db.get_classes() or []
        subjects = db.get_subjects() or []
        return not school and not classes and not subjects
    except Exception:
        return True
