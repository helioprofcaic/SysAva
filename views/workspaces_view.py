# -*- coding: utf-8 -*-
"""Tela de Workspaces anuais (restaurar/alternar anos sem perder a sessão)."""

from __future__ import annotations

import os

import streamlit as st

from services import database as db
from services import workspaces

try:
    import sysava_paths as SP
    BACKUPS_DIR = os.path.join(str(SP.DATA_DIR), "backups")
except Exception:
    BACKUPS_DIR = os.path.join("data", "backups")


def show_page():
    st.header("🗂️ Workspaces (Anos Letivos)")
    if st.session_state.get("role") not in ["admin", "teacher"]:
        st.error("Acesso restrito a professores e administradores.")
        return

    st.caption(
        "Cada workspace é um contexto independente: banco SQLite local, pasta do "
        "Google Drive (e service account opcional) e projeto Supabase próprios. "
        "Trocar o workspace ativo não desloga o usuário: a sessão continua e apenas "
        "o contexto usado pelo app muda.")

    atual = workspaces.ativo()
    if atual:
        st.info(f"Workspace ativo: **{atual}** · Banco: `{os.environ.get('SYSAVA_SQLITE_PATH', '-')}` "
                f"· Modo: `{os.environ.get('SYSAVA_DB_MODE', '-')}`")
    else:
        st.info(f"Workspace ativo: **padrão** · Banco: `{db.get_backend_label()}`")

    # --- Criar workspace ---
    st.divider()
    st.markdown("#### Criar workspace")
    bancos = workspaces.bancos_disponiveis(BACKUPS_DIR)
    opcoes = {"Banco atual": None}
    opcoes.update({f"Backup: {b['label']} ({b['tamanho_mb']} MB)": b["path"] for b in bancos})

    with st.form("ws_criar"):
        c1, c2 = st.columns(2)
        with c1:
            nome = st.text_input("Nome", placeholder="Ex.: Fechamento 2026")
        with c2:
            ano = st.number_input("Ano", min_value=2000, max_value=2100, step=1, value=2026)
        origem_label = st.selectbox("Origem dos dados", list(opcoes.keys()))
        st.markdown("**Contexto do professor (opcional)**")
        c3, c4 = st.columns(2)
        with c3:
            drive_folder = st.text_input("ID da pasta do Google Drive (deste workspace)")
        with c4:
            supabase_url = st.text_input("URL do Supabase (deste workspace)")
        supabase_key = st.text_input("Chave (anon) do Supabase", type="password")
        drive_sa = st.text_area(
            "JSON da service account do Drive (opcional; em branco usa a conta bot padrão)",
            height=120)
        criar = st.form_submit_button("Criar workspace", type="primary")
    if criar:
        try:
            meta = workspaces.criar(
                nome, ano=int(ano), origem_db=opcoes[origem_label],
                drive_folder_id=drive_folder, drive_sa_json=drive_sa or None,
                supabase_url=supabase_url, supabase_key=supabase_key)
            st.success(f"Workspace '{meta['nome']}' criado (id `{meta['id']}`).")
            st.rerun()
        except Exception as exc:
            st.error(f"Falha ao criar workspace: {exc}")

    # --- Lista de workspaces ---
    st.divider()
    st.markdown("#### Workspaces disponíveis")
    lista = workspaces.listar()
    if not lista:
        st.info("Nenhum workspace criado ainda.")
    for ws in lista:
        ws_id = ws["id"]
        status = " ✅ ativo" if ws["ativo"] else ""
        with st.expander(f"**{ws.get('nome') or ws_id}** · {ws.get('ano') or '-'}{status}"):
            st.caption(
                f"id: `{ws_id}` · criado em {ws.get('criado_em', '-')} · "
                f"origem: `{ws.get('origem', '-')}` · {ws.get('tamanho_mb', 0)} MB")
            st.caption(
                f"Modo: `{ws.get('db_mode', '-')}` · Drive: `{ws.get('drive_folder_id') or 'padrão'}`"
                f" · SA própria: {'sim' if ws.get('drive_sa_propria') else 'não'}"
                f" · Supabase: `{ws.get('supabase_url') or 'nenhum'}`")
            if st.toggle("Editar contexto (Drive/Supabase)", key=f"ws_ctx_{ws_id}"):
                with st.form(f"ws_ctx_form_{ws_id}"):
                    e_drive = st.text_input("ID da pasta do Google Drive",
                                            value=ws.get("drive_folder_id") or "",
                                            key=f"ws_ed_drive_{ws_id}")
                    e_url = st.text_input("URL do Supabase",
                                          value=ws.get("supabase_url") or "",
                                          key=f"ws_ed_url_{ws_id}")
                    e_key = st.text_input("Chave (anon) do Supabase",
                                          value=ws.get("supabase_key") or "",
                                          type="password", key=f"ws_ed_key_{ws_id}")
                    e_sa = st.text_area(
                        "Novo JSON da service account (em branco = manter; '-' = remover)",
                        height=100, key=f"ws_ed_sa_{ws_id}")
                    e_modo = st.selectbox(
                        "Modo do banco", ["auto", "local", "online"],
                        index=["auto", "local", "online"].index(ws.get("db_mode") or "auto"),
                        key=f"ws_ed_modo_{ws_id}")
                    if st.form_submit_button("Salvar contexto"):
                        try:
                            sa_val = None if not e_sa.strip() else ("" if e_sa.strip() == "-" else e_sa)
                            workspaces.atualizar_contexto(
                                ws_id, drive_folder_id=e_drive, drive_sa_json=sa_val,
                                supabase_url=e_url, supabase_key=e_key, db_mode=e_modo)
                            st.success("Contexto salvo.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Falha ao salvar contexto: {exc}")
            c1, c2, c3 = st.columns(3)
            with c1:
                if not ws["ativo"] and st.button("Ativar", key=f"ws_on_{ws_id}", width="stretch"):
                    try:
                        workspaces.ativar(ws_id)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Falha ao ativar: {exc}")
            with c2:
                if ws["ativo"] and st.button("Voltar ao padrão", key=f"ws_off_{ws_id}", width="stretch"):
                    try:
                        workspaces.ativar(None)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Falha ao voltar: {exc}")
            with c3:
                confirmar = st.checkbox("Confirmo remover", key=f"ws_rm_ok_{ws_id}")
                if st.button("Remover", key=f"ws_rm_{ws_id}", disabled=not confirmar, width="stretch"):
                    try:
                        workspaces.remover(ws_id)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Falha ao remover: {exc}")
