# -*- coding: utf-8 -*-
"""Importação/exportação de cadastros entre prof_iseduc e SysAva.

O pacote é o mesmo schema canônico do prof_iseduc:
  escola, professor, turmas (código/nome/disciplinas/alunos[RA,nome]).

No SysAva a importação usa as funções já existentes de `services.database`
(upsert_school, upsert_class, upsert_subject, link_subject_to_class,
create_user/enroll_student_in_class), de forma idempotente e com dry-run.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services import database as db

SCHEMA_VERSION = 1
TIPO = "cadastros_prof_iseduc"


def _agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _s(valor: Any) -> str:
    return str(valor or "").strip()


def _norm(texto: Any) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", " ", s).strip().upper()


def _turmas_normalizadas(turmas: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    saida = []
    vistos = set()
    for t in turmas or []:
        if not isinstance(t, dict):
            continue
        codigo = _s(t.get("codigo") or t.get("code"))
        portal = _s(t.get("portal_name") or t.get("nome_portal") or t.get("nome"))
        nome = _s(t.get("nome") or portal)
        if not codigo and not portal:
            continue
        chave = codigo or portal
        if chave in vistos:
            continue
        vistos.add(chave)
        disciplinas = []
        for d in t.get("disciplinas") or []:
            d = _s(d)
            if d and d not in disciplinas:
                disciplinas.append(d)
        disciplinas.sort()
        alunos = []
        ras = set()
        for a in t.get("alunos") or []:
            if not isinstance(a, dict):
                continue
            ra = _s(a.get("ra"))
            nome_a = _s(a.get("nome") or a.get("name"))
            if not ra or not nome_a or ra in ras:
                continue
            ras.add(ra)
            email_a = _s(a.get("email"))
            alunos.append({"ra": ra, "nome": nome_a, "email": email_a})
        alunos.sort(key=lambda x: (x["nome"], x["ra"]))
        saida.append({
            "codigo": codigo, "nome": nome, "portal_name": portal,
            "disciplinas": disciplinas, "alunos": alunos,
        })
    saida.sort(key=lambda x: (x["portal_name"], x["codigo"]))
    return saida


def resumo_pacote(dados: dict[str, Any]) -> dict[str, int]:
    turmas = dados.get("turmas") or []
    disciplinas = {d for t in turmas for d in (t.get("disciplinas") or [])}
    alunos = {a.get("ra") for t in turmas for a in (t.get("alunos") or []) if a.get("ra")}
    return {"turmas": len(turmas), "disciplinas": len(disciplinas), "alunos": len(alunos)}


def validar_pacote(dados: Any) -> list[str]:
    erros: list[str] = []
    if not isinstance(dados, dict):
        return ["Pacote não é um objeto JSON."]
    if str(dados.get("tipo") or "") != TIPO:
        erros.append(f"tipo inválido (esperado '{TIPO}').")
    try:
        versao = int(dados.get("schema_version") or 0)
    except (TypeError, ValueError):
        versao = 0
    if versao < 1 or versao > SCHEMA_VERSION:
        erros.append(f"schema_version não suportado: {dados.get('schema_version')!r}.")
    escola = dados.get("escola")
    if not isinstance(escola, dict) or not _s(escola.get("nome")):
        erros.append("escola.nome é obrigatório.")
    turmas = dados.get("turmas")
    if not isinstance(turmas, list) or not turmas:
        erros.append("turmas deve ser uma lista não vazia.")
        return erros
    codigos = set()
    for i, t in enumerate(turmas):
        if not isinstance(t, dict):
            erros.append(f"turmas[{i}] não é um objeto.")
            continue
        codigo = _s(t.get("codigo"))
        if not codigo:
            erros.append(f"turmas[{i}].codigo é obrigatório.")
        elif codigo in codigos:
            erros.append(f"turma duplicada no pacote: {codigo}.")
        codigos.add(codigo)
        if not _s(t.get("nome") or t.get("portal_name")):
            erros.append(f"turmas[{i}].nome/portal_name é obrigatório.")
        if not isinstance(t.get("disciplinas") or [], list):
            erros.append(f"turmas[{i}].disciplinas deve ser uma lista.")
        if not isinstance(t.get("alunos") or [], list):
            erros.append(f"turmas[{i}].alunos deve ser uma lista.")
            continue
        ras = set()
        for j, a in enumerate(t.get("alunos") or []):
            if not isinstance(a, dict) or not _s(a.get("ra")) or not _s(a.get("nome")):
                erros.append(f"turmas[{i}].alunos[{j}] precisa de ra e nome.")
                continue
            ra = _s(a.get("ra"))
            if ra in ras:
                erros.append(f"RA duplicado na turma {codigo}: {ra}.")
            ras.add(ra)
    return erros


def ler_pacote(origem: str | Path | bytes | bytearray | Any) -> dict[str, Any]:
    if isinstance(origem, (bytes, bytearray)):
        bruto = bytes(origem)
    elif hasattr(origem, "read"):
        bruto = origem.read()
    else:
        bruto = Path(origem).read_bytes()
    if bruto[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(bruto)) as zf:
            if "cadastros.json" not in zf.namelist():
                raise ValueError("ZIP sem 'cadastros.json'.")
            dados = json.loads(zf.read("cadastros.json").decode("utf-8"))
    else:
        try:
            dados = json.loads(bruto.decode("utf-8-sig"))
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Pacote ilegível: {exc}") from exc
    erros = validar_pacote(dados)
    if erros:
        raise ValueError("Pacote inválido: " + "; ".join(erros))
    return dados


def _csv_bytes(header: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
    return buf.getvalue().encode("utf-8-sig")


def _empacotar(dados: dict[str, Any]) -> bytes:
    turmas = dados.get("turmas") or []
    escola = dados.get("escola") or {}
    prof = dados.get("professor") or {}
    manifest = {
        "schema_version": SCHEMA_VERSION, "tipo": TIPO,
        "gerado_em": _agora_iso(), "gerado_por": "sysava",
        "ano_letivo": dados.get("ano_letivo"),
        "professor": prof,
        "escola": {"nome": escola.get("nome")},
        "resumo": resumo_pacote(dados),
    }
    csvs = {
        "escola.csv": _csv_bytes(
            ["nome", "inep", "entidade_id", "gre"],
            [[escola.get("nome"), escola.get("inep"), escola.get("entidade_id"), escola.get("gre")]]),
        "turmas.csv": _csv_bytes(
            ["codigo", "nome", "portal_name"],
            [[t.get("codigo"), t.get("nome"), t.get("portal_name")] for t in turmas]),
        "disciplinas.csv": _csv_bytes(
            ["turma_codigo", "disciplina"],
            [[t.get("codigo"), d] for t in turmas for d in (t.get("disciplinas") or [])]),
        "alunos.csv": _csv_bytes(
            ["ra", "nome", "email"],
            [[a.get("ra"), a.get("nome"), a.get("email") or ""] for t in turmas for a in (t.get("alunos") or [])]),
        "matriculas.csv": _csv_bytes(
            ["turma_codigo", "ra", "nome"],
            [[t.get("codigo"), a.get("ra"), a.get("nome")] for t in turmas for a in (t.get("alunos") or [])]),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr("cadastros.json", json.dumps(dados, ensure_ascii=False, indent=2))
        for nome, conteudo in csvs.items():
            zf.writestr(nome, conteudo)
    return buf.getvalue()


def exportar_cadastros_atuais(professor: dict[str, Any] | None = None) -> bytes:
    """Exporta escola/turmas/disciplinas/alunos atuais do SysAva no mesmo schema."""
    if not db.is_db_connected():
        raise RuntimeError("Banco de dados não conectado.")
    school = db.get_school() or {}
    classes = db.get_classes() or []
    turmas = []
    for c in classes:
        cid = c.get("id")
        subs = db.get_subjects_for_class(cid) if cid is not None else []
        students = db.get_students_by_class(cid) if cid is not None else []
        turmas.append({
            "codigo": _s(c.get("code")),
            "nome": _s(c.get("name")),
            "portal_name": _s(c.get("portal_name") or c.get("official_name") or c.get("name")),
            "disciplinas": sorted({_s(s.get("name")) for s in (subs or []) if s.get("name")}),
            "alunos": [
                {"ra": _s(s.get("ra") or s.get("username")), "nome": _s(s.get("name")),
                 "email": _s(s.get("email"))}
                for s in (students or []) if _s(s.get("ra") or s.get("username")) and s.get("name")
            ],
        })
    prof = dict(professor or {})
    prof.setdefault("perfil", "Professor(a)")
    dados = {
        "schema_version": SCHEMA_VERSION, "tipo": TIPO,
        "gerado_em": _agora_iso(), "gerado_por": "sysava",
        "ano_letivo": datetime.now().year,
        "professor": {"nome": _s(prof.get("nome")), "ra": _s(prof.get("ra")),
                      "perfil": _s(prof.get("perfil")) or "Professor(a)"},
        "escola": {
            "nome": _s(school.get("name")), "inep": _s(school.get("inep")),
            "entidade_id": _s(school.get("entidade_id") or school.get("id")),
            "gre": _s(school.get("gre")), "telefone": "", "email": "", "endereco": "",
        },
        "portal": {},
        "turmas": _turmas_normalizadas(turmas),
        "disciplinas": [],
    }
    dados["disciplinas"] = sorted({d for t in dados["turmas"] for d in t["disciplinas"]})
    dados["resumo"] = resumo_pacote(dados)
    # Exportação não falha por escola vazia: usa nome explícito se existir.
    if not dados["escola"]["nome"]:
        dados["escola"]["nome"] = "Escola não cadastrada"
    return _empacotar(dados)


def _encontrar_disciplina(nome: str, subjects_por_norm: dict[str, dict], subjects: list[dict]) -> dict | None:
    alvo = _norm(nome)
    if alvo in subjects_por_norm:
        return subjects_por_norm[alvo]
    for s in subjects:
        if _norm(s.get("name")) == alvo:
            return s
    try:
        return db.get_subject_by_name(nome)
    except Exception:
        return None


def planejar_importacao(dados: dict[str, Any]) -> dict[str, Any]:
    """Compara o pacote com o banco atual sem gravar nada (dry-run)."""
    erros = validar_pacote(dados)
    if erros:
        return {"ok": False, "erros": erros, "log": ["Pacote inválido."]}
    if not db.is_db_connected():
        return {"ok": False, "erros": ["Banco de dados não conectado."], "log": []}

    escola_in = dados.get("escola") or {}
    escola_nome = _s(escola_in.get("nome"))
    escola_atual = db.get_school()
    alertas = []
    if escola_atual and _norm(escola_atual.get("name")) != _norm(escola_nome):
        alertas.append(
            f"Já existe escola no SysAva: '{escola_atual.get('name')}'. "
            f"O pacote pede '{escola_nome}'."
        )
    classes_atuais = {_s(c.get("code")): c for c in (db.get_classes() or [])}
    users = db.get_all_users() or []
    users_por_ra = {_s(u.get("ra")): u for u in users if _s(u.get("ra"))}
    users_por_username = {_s(u.get("username")): u for u in users if _s(u.get("username"))}
    subjects = db.get_subjects() or []
    subjects_por_norm = {_norm(s.get("name")): s for s in subjects}
    try:
        enroll_rows = db.supabase.table("student_enrollments").select("user_username,class_id").execute().data or []
    except Exception:
        enroll_rows = []
    enroll_por_username: dict[str, set[str]] = {}
    for row in enroll_rows:
        enroll_por_username.setdefault(_s(row.get("user_username")), set()).add(_s(row.get("class_id")))

    turmas_plan = []
    disciplinas_vistas = set()
    disciplinas_plan = []
    alunos_plan = []
    ras_vistos = set()
    turmas_norm = _turmas_normalizadas(dados.get("turmas"))
    for t in turmas_norm:
        code = t["codigo"]
        cls = classes_atuais.get(code)
        turmas_plan.append({
            "codigo": code, "nome": t.get("nome") or t.get("portal_name"),
            "acao": "existente" if cls else "nova",
        })
        for d in t.get("disciplinas") or []:
            n = _norm(d)
            if n in disciplinas_vistas:
                continue
            disciplinas_vistas.add(n)
            existente = _encontrar_disciplina(d, subjects_por_norm, subjects)
            disciplinas_plan.append({
                "nome": d,
                "nome_existente": (existente or {}).get("name") or "",
                "acao": "existente" if existente else "nova",
            })
        for a in t.get("alunos") or []:
            ra = a["ra"]
            if ra in ras_vistos:
                continue
            ras_vistos.add(ra)
            user = users_por_ra.get(ra) or users_por_username.get(ra)
            username = _s((user or {}).get("username") or ra)
            matriculado = str(classes_atuais.get(code, {}).get("id", "")) if cls else ""
            ja_matriculado = bool(matriculado and matriculado in enroll_por_username.get(username, set()))
            alunos_plan.append({
                "ra": ra, "nome": a["nome"], "turma": code,
                "usuario": username,
                "acao": "existente" if user else "novo",
                "matricula": "existente" if ja_matriculado else "nova",
            })

    prof = dados.get("professor") or {}
    prof_ra = _s(prof.get("ra"))
    prof_user = (users_por_ra.get(prof_ra) or users_por_username.get(prof_ra)) if prof_ra else None
    professor_plan = {
        "nome": _s(prof.get("nome")), "ra": prof_ra,
        "username": _s((prof_user or {}).get("username") or prof_ra),
        "acao": "existente" if prof_user else ("novo" if prof_ra else "ignorado"),
    }
    resumo = {
        **resumo_pacote(dados),
        "turmas_novas": sum(1 for x in turmas_plan if x["acao"] == "nova"),
        "turmas_existentes": sum(1 for x in turmas_plan if x["acao"] == "existente"),
        "disciplinas_novas": sum(1 for x in disciplinas_plan if x["acao"] == "nova"),
        "disciplinas_existentes": sum(1 for x in disciplinas_plan if x["acao"] == "existente"),
        "alunos_novos": sum(1 for x in alunos_plan if x["acao"] == "novo"),
        "alunos_existentes": sum(1 for x in alunos_plan if x["acao"] == "existente"),
        "matriculas_novas": sum(1 for x in alunos_plan if x["matricula"] == "nova"),
    }
    return {
        "ok": True, "erros": [], "alertas": alertas,
        "escola": {"nome": escola_nome, "acao": "existente" if escola_atual else "nova"},
        "turmas": turmas_plan, "disciplinas": disciplinas_plan,
        "alunos": alunos_plan, "professor": professor_plan,
        "resumo": resumo, "log": [],
    }


def importar_pacote(dados: dict[str, Any], *, aplicar: bool = False,
                    criar_professor: bool = True) -> dict[str, Any]:
    """Valida, simula e (se `aplicar=True`) grava o pacote no SysAva."""
    plano = planejar_importacao(dados)
    if not plano.get("ok"):
        return plano
    if not aplicar:
        plano = dict(plano)
        plano["aplicado"] = False
        plano["log"] = ["Simulação (dry-run): nada foi gravado."]
        return plano

    from services import auth as auth_service

    logs: list[str] = []
    erros: list[str] = []
    escola = dados.get("escola") or {}
    escola_nome = _s(escola.get("nome"))
    escola_gre = _s(escola.get("gre"))
    school_id = None
    try:
        school_id = db.upsert_school(escola_nome, escola_gre)
        if not school_id:
            raise RuntimeError("não foi possível criar/localizar a escola")
        logs.append(f"Escola: {escola_nome} (id={school_id})")
    except Exception as exc:  # noqa: BLE001
        erros.append(f"escola: {exc}")

    # Disciplinas: cria/reaproveita uma vez por nome normalizado
    subjects = db.get_subjects() or []
    subjects_por_norm = {_norm(s.get("name")): s for s in subjects}
    disciplinas_ids: dict[str, int] = {}
    for t in _turmas_normalizadas(dados.get("turmas")):
        for d in t.get("disciplinas") or []:
            chave = _norm(d)
            if chave in disciplinas_ids:
                continue
            try:
                existente = _encontrar_disciplina(d, subjects_por_norm, subjects)
                if existente:
                    sid = int(existente["id"])
                    tag = "existente"
                else:
                    sid = db.upsert_subject(d)
                    if not sid:
                        raise RuntimeError("upsert_subject retornou vazio")
                    sid = int(sid)
                    subjects.append({"id": sid, "name": d})
                    subjects_por_norm[chave] = {"id": sid, "name": d}
                    tag = "criada"
                disciplinas_ids[chave] = sid
                logs.append(f"Disciplina: {d} ({tag}, id={sid})")
            except Exception as exc:  # noqa: BLE001
                erros.append(f"disciplina {d}: {exc}")

    users_atuais = db.get_all_users() or []
    users_por_ra = {_s(u.get("ra")): u for u in users_atuais if _s(u.get("ra"))}
    users_por_username = {_s(u.get("username")): u for u in users_atuais if _s(u.get("username"))}

    prof = dados.get("professor") or {}
    prof_ra = _s(prof.get("ra"))
    prof_email = _s(prof.get("email"))
    if criar_professor and prof_ra:
        existing_prof = users_por_ra.get(prof_ra) or users_por_username.get(prof_ra)
        if existing_prof:
            logs.append(f"Professor: jǭ existe ({existing_prof.get('username')}).")
            if prof_email and _s(existing_prof.get("email")) != prof_email:
                _, err_email = db.update_user_email(existing_prof.get("username") or prof_ra, prof_email)
                if err_email:
                    logs.append(f"  e-mail do professor nǜo atualizado: {err_email}")
                else:
                    logs.append(f"  e-mail do professor atualizado: {prof_email}")
        else:
            try:
                hashed = auth_service.hash_password(prof_ra)
                _, err = db.create_user(prof_ra, hashed, _s(prof.get("nome")), prof_ra,
                                        role="teacher", email=prof_email or None)
                if err:
                    raise RuntimeError(err)
                logs.append(f"Professor criado: {prof.get('nome')} (username={prof_ra}).")
            except Exception as exc:  # noqa: BLE001
                erros.append(f"professor: {exc}")

    for t in _turmas_normalizadas(dados.get("turmas")):
        code = t["codigo"]
        try:
            if not school_id:
                raise RuntimeError("escola não resolvida")
            cls = db.get_class_by_code(code)
            if cls:
                class_id = int(cls["id"])
                logs.append(f"Turma {code}: existente (id={class_id})")
            else:
                class_id = db.upsert_class(t.get("nome") or t.get("portal_name"), code, school_id)
                if not class_id:
                    raise RuntimeError("upsert_class retornou vazio")
                class_id = int(class_id)
                logs.append(f"Turma {code}: criada (id={class_id})")
            # nome de portal/oficial, se colunas existirem
            try:
                db.supabase.table("classes").update({
                    "portal_name": t.get("portal_name") or t.get("nome"),
                    "official_name": t.get("portal_name") or t.get("nome"),
                }).eq("code", code).execute()
            except Exception:
                pass
            try:
                db.local_cache.invalidate("classes")
            except Exception:
                pass

            for d in t.get("disciplinas") or []:
                sid = disciplinas_ids.get(_norm(d))
                if sid:
                    try:
                        db.link_subject_to_class(class_id=class_id, subject_id=sid)
                    except Exception as exc:  # noqa: BLE001
                        erros.append(f"vínculo turma {code}/disciplina {d}: {exc}")

            for a in t.get("alunos") or []:
                ra = a["ra"]
                user = users_por_ra.get(ra) or users_por_username.get(ra)
                email_a = _s(a.get("email"))
                if not user:
                    try:
                        hashed = auth_service.hash_password(ra)
                        _, err = db.create_user(ra, hashed, a["nome"], ra, role="student",
                                                email=email_a or None)
                        if err:
                            raise RuntimeError(err)
                        logs.append(f"Aluno criado: {a['nome']} (RA {ra})")
                        users_por_ra[ra] = {"username": ra, "ra": ra, "name": a["nome"],
                                            "role": "student", "email": email_a}
                        users_por_username[ra] = users_por_ra[ra]
                        username = ra
                    except Exception as exc:  # noqa: BLE001
                        erros.append(f"aluno {ra}: {exc}")
                        continue
                else:
                    username = _s(user.get("username") or ra)
                    logs.append(f"Aluno existente: {a['nome']} (RA {ra})")
                    if email_a and _s(user.get("email")) != email_a:
                        _, err_email = db.update_user_email(username, email_a)
                        user["email"] = email_a
                        if err_email:
                            logs.append(f"  e-mail de {username} nǜo atualizado: {err_email}")
                        else:
                            logs.append(f"  e-mail de {username}: {email_a}")
                try:
                    atual = db.get_user_enrollment(username)
                    atual_id = str((atual or {}).get("class_id") or "")
                    if atual_id == str(class_id):
                        continue
                    db.enroll_student_in_class(username, class_id)
                    if atual_id and atual_id != str(class_id):
                        logs.append(f"  matrícula de {username}: turma {atual_id} -> {class_id}")
                    else:
                        logs.append(f"  matrícula: {username} -> turma {class_id}")
                except Exception as exc:  # noqa: BLE001
                    erros.append(f"matrícula {username}/{code}: {exc}")

        except Exception as exc:  # noqa: BLE001
            erros.append(f"turma {code}: {exc}")

    try:
        db.local_cache.invalidate()
    except Exception:
        pass
    return {
        "ok": not erros, "aplicado": True, "erros": erros, "alertas": plano.get("alertas") or [],
        "resumo": plano.get("resumo"), "log": logs,
    }
