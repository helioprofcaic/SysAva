# -*- coding: utf-8 -*-
"""Plugin interno: backup de fechamento e balanço anual do SysAva."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import datetime

import streamlit as st

try:
    import sysava_paths as SP
    ROOT = str(SP.RUNTIME_DIR)
    RESOURCES_DIR = str(SP.RESOURCES_DIR)
except Exception:
    SP = None
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RESOURCES_DIR = ROOT

DB_PATH = os.path.join(ROOT, "data", "escola_ativa.db")
BACKUPS_DIR = os.path.join(ROOT, "data", "backups")


def _achar_script_backup() -> str | None:
    for base in (ROOT, RESOURCES_DIR):
        p = os.path.join(base, "scripts", "backup_ano_2026.py")
        if os.path.isfile(p):
            return p
    return None

TABELAS_BALANCO = [
    ("app_users", "Usuários"),
    ("classes", "Turmas"),
    ("subjects", "Disciplinas"),
    ("student_enrollments", "Matrículas"),
    ("lessons", "Aulas"),
    ("quizzes", "Quizzes"),
    ("quiz_questions", "Questões de quiz"),
    ("assessments", "Avaliações"),
    ("assessment_questions", "Questões de avaliação"),
    ("student_assessments", "Submissões"),
    ("student_assessment_answers", "Respostas"),
    ("attendance", "Frequência"),
    ("historico_aulas", "Registros de aula"),
    ("forum_posts", "Fórum"),
    ("user_history", "Histórico do aluno"),
    ("planejamento", "Planejamento"),
]


def contar_tabelas(db_path: str = DB_PATH) -> list[dict]:
    """Contagens das tabelas principais do banco local (somente leitura)."""
    if not os.path.exists(db_path):
        return []
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        existentes = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        out = []
        for tabela, rotulo in TABELAS_BALANCO:
            if tabela in existentes:
                n = con.execute(f'SELECT COUNT(*) FROM "{tabela}"').fetchone()[0]
                out.append({"Tabela": rotulo, "Registros": n})
        return out
    finally:
        con.close()


def _tamanho(path: str) -> int:
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for r, _, fs in os.walk(path):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return total


def listar_backups(pasta: str = BACKUPS_DIR) -> list[dict]:
    if not os.path.isdir(pasta):
        return []
    itens = []
    for nome in os.listdir(pasta):
        if "fechamento" not in nome.lower() and not nome.lower().startswith("florestan_"):
            continue
        p = os.path.join(pasta, nome)
        try:
            ts = datetime.fromtimestamp(os.path.getmtime(p))
        except OSError:
            continue
        itens.append({
            "Backup": nome,
            "Tipo": "ZIP" if nome.lower().endswith(".zip") else "pasta",
            "Tamanho (MB)": round(_tamanho(p) / 1024 / 1024, 1),
            "Data": ts.strftime("%d/%m/%Y %H:%M"),
        })
    return sorted(itens, key=lambda x: x["Data"], reverse=True)


def show_backup_anual():
    st.markdown("### 🗄️ Backup e Balanço Anual")
    st.caption("Gera o pacote de fechamento do ano (banco limpo, JSONs dos plugins, "
               "fichas e ZIP) e mostra a contagem de registros do banco local.")

    st.markdown("#### 📊 Balanço anual (banco local)")
    try:
        linhas = contar_tabelas()
    except Exception as exc:
        linhas = []
        st.warning(f"Não foi possível ler o banco local: {exc}")
    if not linhas:
        st.info(f"Banco local não encontrado em `{DB_PATH}`.")
    else:
        st.dataframe(linhas, width="stretch", hide_index=True)

    st.divider()
    st.markdown("#### 💾 Backup de fechamento")
    c1, c2, c3 = st.columns(3)
    with c1:
        com_turmas = st.checkbox("Incluir data/Turmas (materiais)", key="bk_turmas")
    with c2:
        com_monitor = st.checkbox("Incluir atividades do monitor", key="bk_monitor")
    with c3:
        gerar_zip = st.checkbox("Gerar ZIP", value=True, key="bk_zip")
    if st.button("📦 Gerar backup anual", type="primary", key="bk_gerar"):
        script = _achar_script_backup()
        if not script:
            st.error("Script de backup não encontrado (scripts/backup_ano_2026.py).")
        else:
            try:
                import contextlib
                import importlib.util
                import io
                # Roda no próprio processo (no executável congelado sys.executable é o SysAva.exe).
                spec = importlib.util.spec_from_file_location("_sysava_backup_ano", script)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                buf = io.StringIO()
                with st.spinner("Gerando backup..."):
                    with contextlib.redirect_stdout(buf):
                        resultado = mod.gerar_backup(
                            com_turmas=com_turmas, com_monitor=com_monitor,
                            sem_zip=not gerar_zip)
                st.success(f"Backup gerado em `{resultado.get('dest')}`.")
                st.code((buf.getvalue() or "").strip()[-3000:] or "Sem saída.")
            except Exception as exc:
                st.error(f"Falha ao gerar backup: {exc}")

    st.divider()
    st.markdown("#### 📁 Backups existentes")
    backups = listar_backups()
    if not backups:
        st.info("Nenhum backup de fechamento em `data/backups`.")
    else:
        st.dataframe(backups, width="stretch", hide_index=True)
