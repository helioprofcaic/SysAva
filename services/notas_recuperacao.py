# -*- coding: utf-8 -*-
"""Recuperações (RPT) e consolidação local do caderno de notas do SysAva.

Regras:
- Recuperação = avaliação com type RM ou RECUP no type/título.
- Só entra nota >= 6,0 (notas menores são descartadas; o aluno deve repetir).
- Importação/consolidação NÃO sobrescreve valores já preenchidos no caderno.
- Avaliação que cobre T1/T2/T3 (ou sem trimestre explícito) exige confirmação
  dos trimestres antes de replicar a nota.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sqlite3
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TRIMESTRES = (1, 2, 3)
NOTA_MINIMA_RECUPERACAO = 6.0
MIRROR_TABLE = "student_scores_mirror"


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(texto: Any) -> str:
    t = unicodedata.normalize("NFD", str(texto or ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9]+", " ", t)).strip().upper()


def _to_float(valor: Any) -> float | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        return None
    try:
        n = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n):
        return None
    return n


def _sem_nan(valor: Any) -> Any:
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, dict):
        return {k: _sem_nan(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_sem_nan(v) for v in valor]
    return valor


def _vazio(valor: Any) -> bool:
    if valor is None or valor == "":
        return True
    n = _to_float(valor)
    return n is not None and n == 0.0


def eh_recuperacao(assessment: dict[str, Any]) -> bool:
    tipo = str(assessment.get("type") or "").strip().upper()
    texto = _norm(f"{assessment.get('type', '')} {assessment.get('title', '')}")
    return tipo == "RM" or "RECUP" in texto


def trimestres_detectados(assessment: dict[str, Any]) -> list[int]:
    texto = _norm(f"{assessment.get('type', '')} {assessment.get('title', '')}")
    achados: set[int] = set()
    for m in re.findall(r"\bT\s*([123])\b", texto):
        achados.add(int(m))
    for m in re.findall(r"\b([123])\s*(?:O|º|°)?\s*(?:TRI|TRIMESTRE)\b", texto):
        achados.add(int(m))
    if "TRIMESTRAL" in texto and not achados:
        return list(TRIMESTRES)
    return sorted(achados)


def nota_recuperacao(score: Any, minimo: float = NOTA_MINIMA_RECUPERACAO) -> float | None:
    n = _to_float(score)
    if n is None or n < minimo or n > 10.0:
        return None
    return round(n, 2)


def _submissoes_por_avaliacao(submissions: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    saida: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sub in submissions or []:
        if not isinstance(sub, dict):
            continue
        aid = str(sub.get("assessment_id") or "").strip()
        if aid:
            saida[aid].append(sub)
    return saida


def montar_sugestao_recuperacao(assessment: dict[str, Any],
                                submissions: list[dict[str, Any]]) -> dict[str, Any]:
    por_ra: dict[str, list[tuple[float, str]]] = defaultdict(list)
    for sub in submissions or []:
        if not isinstance(sub, dict):
            continue
        ra = str(sub.get("user_username") or "").strip()
        n = _to_float(sub.get("score"))
        if not ra or n is None:
            continue
        por_ra[ra].append((n, str(sub.get("submitted_at") or "")))

    alunos: dict[str, dict[str, Any]] = {}
    descartados: dict[str, float] = {}
    for ra, tentativas in por_ra.items():
        melhor, _ = max(tentativas, key=lambda x: (x[0], x[1]))
        ultima = max((dt for _, dt in tentativas if dt), default="")
        nota = nota_recuperacao(melhor)
        if nota is None:
            descartados[ra] = round(melhor, 2)
        else:
            alunos[ra] = {
                "nota": nota,
                "tentativas": len(tentativas),
                "ultima_em": ultima,
            }

    trimestres = trimestres_detectados(assessment)
    return {
        "assessment_id": assessment.get("id"),
        "subject_id": str(assessment.get("subject_id") or ""),
        "tipo": str(assessment.get("type") or ""),
        "titulo": str(assessment.get("title") or ""),
        "trimestres_detectados": trimestres,
        "requer_confirmacao": len(trimestres) != 1,
        "alunos": alunos,
        "descartados": descartados,
    }


def sugestoes_recuperacao(assessments: list[dict[str, Any]],
                          submissions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    por_av = _submissoes_por_avaliacao(submissions)
    saida: list[dict[str, Any]] = []
    for assessment in assessments or []:
        if not isinstance(assessment, dict) or not eh_recuperacao(assessment):
            continue
        aid = str(assessment.get("id") or "").strip()
        subs = por_av.get(aid) or []
        if not subs:
            continue
        saida.append(montar_sugestao_recuperacao(assessment, subs))
    return saida


def sugestoes_notas_regulares(assessments: list[dict[str, Any]],
                              submissions: list[dict[str, Any]]) -> dict[tuple[str, str, str], dict[str, float]]:
    por_av = _submissoes_por_avaliacao(submissions)
    melhores: dict[tuple[str, int, str, str], float] = {}
    for assessment in assessments or []:
        if not isinstance(assessment, dict) or eh_recuperacao(assessment):
            continue
        tipo = str(assessment.get("type") or "").strip().upper()
        m = re.fullmatch(r"T([123])_N([123])", tipo)
        if m:
            tri, campo = int(m.group(1)), f"N{m.group(2)}"
        else:
            m = re.fullmatch(r"MN([123])", tipo)
            if not m:
                continue
            tri, campo = 1, f"N{m.group(1)}"
        sid = str(assessment.get("subject_id") or "").strip()
        if not sid:
            continue
        for sub in por_av.get(str(assessment.get("id") or "").strip(), []):
            ra = str(sub.get("user_username") or "").strip()
            nota = _to_float(sub.get("score"))
            if not ra or nota is None or nota < 0.0 or nota > 10.0:
                continue
            chave = (sid, tri, campo, ra)
            if chave not in melhores or nota > melhores[chave]:
                melhores[chave] = nota
    saida: dict[tuple[str, str, str], dict[str, float]] = {}
    for (sid, tri, campo, ra), nota in melhores.items():
        saida.setdefault((sid, f"T{tri}", campo), {})[ra] = round(nota, 2)
    return saida


def aplicar_notas(scores_data: dict[str, Any],
                  sugestoes: dict[tuple[str, str, str], dict[str, float]],
                  *, sobrescrever: bool = False) -> dict[str, int]:
    stats = {"aplicadas": 0, "preservadas": 0, "alunos_ausentes": 0}
    students = scores_data.setdefault("students_data", {})
    for (sid, tri_key, campo), por_ra in (sugestoes or {}).items():
        if tri_key not in ("T1", "T2", "T3"):
            continue
        for ra, nota_bruta in (por_ra or {}).items():
            info = students.get(str(ra))
            if not isinstance(info, dict):
                stats["alunos_ausentes"] += 1
                continue
            subj = info.setdefault("subjects", {}).setdefault(str(sid), {})
            cel = subj.setdefault(tri_key, {"N1": 0.0, "N2": 0.0, "N3": 0.0})
            if campo not in ("N1", "N2", "N3"):
                continue
            nota = round(float(nota_bruta), 2)
            atual = cel.get(campo)
            if not sobrescrever and not _vazio(atual):
                stats["preservadas"] += 1
                continue
            cel[campo] = nota
            stats["aplicadas"] += 1
    return stats


def aplicar_recuperacoes(scores_data: dict[str, Any],
                         sugestoes: list[dict[str, Any]],
                         *,
                         trimestres_por_avaliacao: dict[str, list[int]] | None = None,
                         sobrescrever: bool = False) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "aplicadas": 0,
        "preservadas": 0,
        "descartadas": 0,
        "alunos_ausentes": 0,
        "pendentes": [],
    }
    students = scores_data.setdefault("students_data", {})
    mapa = {str(k): list(v or []) for k, v in (trimestres_por_avaliacao or {}).items()}
    for sug in sugestoes or []:
        if not isinstance(sug, dict):
            continue
        aid = str(sug.get("assessment_id") or "")
        detectados = [int(t) for t in (sug.get("trimestres_detectados") or []) if int(t) in TRIMESTRES]
        if aid in mapa:
            trims = [int(t) for t in mapa[aid] if int(t) in TRIMESTRES]
        elif len(detectados) == 1:
            trims = detectados
        else:
            trims = []
        if not trims:
            if sug.get("alunos"):
                stats["pendentes"].append(sug)
            else:
                stats["descartadas"] += len(sug.get("descartados") or {})
            continue
        stats["descartadas"] += len(sug.get("descartados") or {})
        sid = str(sug.get("subject_id") or "")
        alunos = sug.get("alunos") or {}
        for ra, info in alunos.items():
            bruto = info.get("nota") if isinstance(info, dict) else info
            nota = nota_recuperacao(bruto)
            if nota is None:
                stats["descartadas"] += 1
                continue
            aluno = students.get(str(ra))
            if not isinstance(aluno, dict):
                stats["alunos_ausentes"] += 1
                continue
            subj = aluno.setdefault("subjects", {}).setdefault(sid, {})
            for tri in trims:
                cel = subj.setdefault(f"T{tri}", {"N1": 0.0, "N2": 0.0, "N3": 0.0})
                atual = cel.get("RPT")
                if not sobrescrever and not _vazio(atual):
                    stats["preservadas"] += 1
                    continue
                cel["RPT"] = nota
                stats["aplicadas"] += 1
    return stats


def sincronizar_scores(scores_data: dict[str, Any],
                       assessments: list[dict[str, Any]],
                       submissions: list[dict[str, Any]],
                       *,
                       trimestres_por_avaliacao: dict[str, list[int]] | None = None,
                       sobrescrever: bool = False) -> dict[str, Any]:
    notas = sugestoes_notas_regulares(assessments, submissions)
    rec = sugestoes_recuperacao(assessments, submissions)
    rel_notas = aplicar_notas(scores_data, notas, sobrescrever=sobrescrever)
    rel_rec = aplicar_recuperacoes(scores_data, rec,
                                   trimestres_por_avaliacao=trimestres_por_avaliacao,
                                   sobrescrever=sobrescrever)
    pendentes = rel_rec.pop("pendentes", [])
    return {"notas": rel_notas, "recuperacoes": rel_rec, "pendentes": pendentes}


def espelhar_sqlite(scores_data: dict[str, Any], db_path: str | os.PathLike[str]) -> int:
    caminho = Path(db_path)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    agora = _agora()
    linhas: list[tuple[Any, ...]] = []
    for username, info in (scores_data.get("students_data") or {}).items():
        if not isinstance(info, dict):
            continue
        for sid, subj in (info.get("subjects") or {}).items():
            if not isinstance(subj, dict):
                continue
            for tri in ("T1", "T2", "T3"):
                cel = subj.get(tri)
                if not isinstance(cel, dict):
                    continue
                linhas.append((
                    str(username), str(sid), tri,
                    _to_float(cel.get("N1")), _to_float(cel.get("N2")),
                    _to_float(cel.get("N3")), _to_float(cel.get("RPT")),
                    agora,
                ))
    con = sqlite3.connect(str(caminho), timeout=10)
    try:
        con.execute(
            f"""CREATE TABLE IF NOT EXISTS {MIRROR_TABLE} (
                username TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                trimestre TEXT NOT NULL,
                n1 REAL, n2 REAL, n3 REAL, rpt REAL,
                atualizado_em TEXT,
                PRIMARY KEY (username, subject_id, trimestre)
            )"""
        )
        with con:
            con.execute(f"DELETE FROM {MIRROR_TABLE}")
            if linhas:
                con.executemany(
                    f"INSERT INTO {MIRROR_TABLE} "
                    "(username, subject_id, trimestre, n1, n2, n3, rpt, atualizado_em) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    linhas,
                )
    finally:
        con.close()
    return len(linhas)


def salvar_scores_json(path: str | os.PathLike[str], scores_data: dict[str, Any]) -> str | None:
    caminho = Path(path)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if caminho.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = caminho.with_name(f"{caminho.name}.bak_{stamp}")
        shutil.copy2(caminho, backup)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(_sem_nan(scores_data), ensure_ascii=False,
                              indent=4, allow_nan=False), encoding="utf-8")
    os.replace(tmp, caminho)
    return str(backup) if backup else None


def salvar_snapshot_avaliacoes(path: str | os.PathLike[str],
                               assessments: list[dict[str, Any]],
                               submissions: list[dict[str, Any]]) -> None:
    caminho = Path(path)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "sincronizado_em": _agora(),
        "assessments": assessments,
        "student_assessments": submissions,
    }
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(_sem_nan(payload), ensure_ascii=False, indent=2, allow_nan=False),
                   encoding="utf-8")
    os.replace(tmp, caminho)
