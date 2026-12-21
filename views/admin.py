import streamlit as st
import streamlit.components.v1 as components
from services import database as db
from services import local_cache
from services import auth
from services import ai_generation as ai
from services import cadastros_prof_iseduc as cad_prof_iseduc
from views.aulas import clean_svg_content
from services.pdf_extractor import strip_base64_images
from services import quiz_parser
import re
import json
import html
import pandas as pd
import time
import os
import random

# Caminho para o arquivo de exceções de frequência
try:
    import sysava_paths as _SP
    ATTENDANCE_EXCEPTIONS_PATH = os.path.join(str(_SP.DATA_DIR), "repo", "plugins", "attendance_exceptions.json")
except Exception:
    ATTENDANCE_EXCEPTIONS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "repo", "plugins", "attendance_exceptions.json")

def adicionar_aluno_excecao_frequencia(username: str, nome_aluno: str, ra: str, turma: str = "geral", status: str = "Falta"):
    """Adiciona um aluno ao arquivo de exceções de frequência (attendance_exceptions.json)."""
    try:
        if os.path.exists(ATTENDANCE_EXCEPTIONS_PATH):
            with open(ATTENDANCE_EXCEPTIONS_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {"exceptions": []}
        
        # Verifica se o aluno já existe nas exceções
        for exc in data.get("exceptions", []):
            if exc.get("ra") == ra or exc.get("nome_aluno", "").upper() == nome_aluno.upper():
                # Atualiza o status se já existir
                exc["status"] = status
                exc["turma"] = turma
                with open(ATTENDANCE_EXCEPTIONS_PATH, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                return True, "Aluno já existe nas exceções, status atualizado."
        
        # Adiciona nova exceção
        nova_excecao = {
            "turma": turma,
            "ra": ra,
            "nome_aluno": nome_aluno.upper(),
            "status": status
        }
        data["exceptions"].append(nova_excecao)
        
        with open(ATTENDANCE_EXCEPTIONS_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        
        return True, "Aluno adicionado às exceções de frequência."
    except Exception as e:
        return False, f"Erro ao adicionar exceção: {str(e)}"

def format_display_text(text):
    """
    Formata texto para exibição correta no Markdown do Streamlit:
    1. Desfaz entidades HTML literais (&lt; -> <, &gt; -> >).
    2. Tags HTML soltas (como <section>, <div>) são automaticamente envolvidas em crases `<tag>`.
    3. Tags já dentro de crases são mantidas como código inline.
    """
    if not text:
        return ""
    text = html.unescape(str(text))

    parts = text.split('`')
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'(?<!`)(</?[a-zA-Z][a-zA-Z0-9_\-]*(\s+[^>]*)?>)(?!`)', r'`\1`', parts[i])
    
    result = '`'.join(parts)
    result = re.sub(r'``+', r'`', result)
    return result

def generate_printable_answer_key_html(school_name, subject_name, type_label, export_data):
    """Gera uma visualização HTML formatada para impressão do gabarito."""
    date_str = pd.Timestamp.now().strftime("%d/%m/%Y")
    
    rows_html = ""
    for item in export_data:
        rows_html += f"""
        <tr>
            <td style="padding: 10px; border-bottom: 1px solid #eee; text-align: center;">{item['Nº']}</td>
            <td style="padding: 10px; border-bottom: 1px solid #eee; text-align: center; font-size: 1.1em;"><strong>{item['Letra']}</strong></td>
            <td style="padding: 10px; border-bottom: 1px solid #eee;">{item['Enunciado']}</td>
            <td style="padding: 10px; border-bottom: 1px solid #eee;">{item['Resposta Correta']}</td>
        </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Gabarito - {subject_name}</title>
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; line-height: 1.6; color: #333; max-width: 800px; margin: 0 auto; padding: 20px; }}
            .header {{ text-align: center; border-bottom: 2px solid #333; padding-bottom: 10px; margin-bottom: 30px; }}
            .header h1 {{ margin: 0; font-size: 22px; }}
            .header p {{ margin: 5px 0; color: #666; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th {{ background-color: #f8f9fa; padding: 12px; border-bottom: 2px solid #dee2e6; text-align: left; }}
            @media print {{
                .no-print {{ display: none !important; }}
                body {{ margin: 0; padding: 0; }}
            }}
        </style>
    </head>
    <body>
        <div class="no-print" style="text-align: center; margin-bottom: 20px;">
            <button onclick="window.print()" style="background-color: #28a745; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; font-weight: bold;">🖨️ CLIQUE PARA IMPRIMIR / PDF</button>
        </div>
        <div class="header">
            <h1>{school_name}</h1>
            <p><strong>Gabarito Oficial:</strong> {subject_name} | <strong>Origem:</strong> {type_label}</p>
            <p><strong>Data de Emissão:</strong> {date_str}</p>
        </div>
        <table style="font-size: 0.9em;">
            <thead><tr><th style="text-align: center; width: 40px;">Nº</th><th style="text-align: center; width: 50px;">Letra</th><th>Enunciado</th><th style="width: 250px;">Resposta Correta</th></tr></thead>
            <tbody>{rows_html}</tbody>
        </table>
    </body>
    </html>
    """
    return html

def show_page():
    st.header("🛡️ Painel Administrativo")
    st.markdown(
        """
        <style>
        /* Destaque dos campos a preencher no painel administrativo */
        div[data-testid="stAppViewContainer"] div[data-testid="stTextInput"] input,
        div[data-testid="stAppViewContainer"] div[data-testid="stTextArea"] textarea,
        div[data-testid="stAppViewContainer"] div[data-testid="stNumberInput"] input,
        div[data-testid="stAppViewContainer"] div[data-testid="stDateInput"] input {
            border: 2px solid #f59e0b !important;
            border-radius: 8px !important;
            background-color: rgba(245, 158, 11, 0.10) !important;
            box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.25) !important;
            transition: border-color .15s ease, box-shadow .15s ease, background-color .15s ease;
        }
        div[data-testid="stAppViewContainer"] div[data-testid="stTextInput"] input:focus,
        div[data-testid="stAppViewContainer"] div[data-testid="stTextArea"] textarea:focus,
        div[data-testid="stAppViewContainer"] div[data-testid="stNumberInput"] input:focus,
        div[data-testid="stAppViewContainer"] div[data-testid="stDateInput"] input:focus {
            border-color: #ef4444 !important;
            background-color: rgba(239, 68, 68, 0.10) !important;
            box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.35) !important;
        }
        div[data-testid="stAppViewContainer"] input[aria-invalid="true"],
        div[data-testid="stAppViewContainer"] textarea[aria-invalid="true"] {
            border-color: #ef4444 !important;
            background-color: rgba(239, 68, 68, 0.12) !important;
        }
        div[data-testid="stAppViewContainer"] div[data-testid="stSelectbox"] > div > div[data-baseweb="select"] > div {
            border: 2px solid #f59e0b !important;
            border-radius: 8px !important;
            background-color: rgba(245, 158, 11, 0.08) !important;
        }
        div[data-testid="stAppViewContainer"] div[data-testid="stSelectbox"] > div > div[data-baseweb="select"] > div:focus-within {
            border-color: #ef4444 !important;
            box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.35) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.caption("⚠️ Campos com contorno amarelo (vermelho ao focar) indicam preenchimento pendente/obrigatório.")

    if not db.is_db_connected():
        st.warning("Funcionalidade disponível apenas com banco de dados conectado.")
        # Não retornamos aqui para permitir que a aba de configuração apareça mesmo offline

    db_structure_exists = db.check_db_structure()

    # Wizard do Portal: importa automaticamente dados extraídos do iSeduc quando o banco estiver pronto
    try:
        from services import portal_wizard as _wizard
        _wiz_res = _wizard.carregar_resultado()
        if _wiz_res and not _wizard.ja_importado(_wiz_res):
            if db.is_db_connected() and db_structure_exists:
                with st.spinner("Importando automaticamente os dados extraídos do iSeduc (Wizard)..."):
                    _res_wiz = _wizard.importar_resultado(_wiz_res, aplicar=True)
                if _res_wiz.get("ok"):
                    r = _res_wiz.get("resumo") or {}
                    st.success(
                        f"✅ Dados do iSeduc importados automaticamente: {r.get('pacotes', 0)} escola(s), "
                        f"{r.get('turmas', 0)} turma(s), {r.get('alunos', 0)} aluno(s)."
                    )
                    st.cache_data.clear()
                else:
                    _msg_wiz = _res_wiz.get("mensagem") or "; ".join(_res_wiz.get("erros") or [])
                    st.warning("Não foi possível concluir a importação automática do Wizard: "
                               + str(_msg_wiz)[:600])
            else:
                st.info(
                    "🧙 Há dados extraídos do iSeduc aguardando importação. Configure o Supabase e "
                    "crie a estrutura (expander 1 e 2 abaixo); a importação será automática."
                )
    except Exception as _e_wiz:  # noqa: BLE001
        st.caption(f"Wizard: {str(_e_wiz)[:160]}")

    main_section = st.radio("Seção", ["⚙️ Configurações Gerais", "📚 Configurações de Conteúdos"], horizontal=True)

    if main_section == "⚙️ Configurações Gerais":
        # Usar st.radio para navegação para garantir isolamento de estado
        selected_tab = st.radio(
            "Menu de Configurações",
            ["Setup", "Usuários", "Simulador", "Relatórios"],
            format_func=lambda x: {"Setup": "⚙️ Setup", "Usuários": "👥 Usuários", "Simulador": "🤖 Simulador", "Relatórios": "📊 Relatórios"}.get(x, x),
            horizontal=True,
            label_visibility="collapsed"
        )
    else:
        selected_tab = st.radio(
            "Menu de Conteúdos",
            ["Aulas", "Turmas", "Treinamentos", "Quizzes", "Avaliações", "Auditoria", "Gabaritos", "IA"],
            format_func=lambda x: {"Aulas": "📖 Aulas", "Turmas": "🏫 Turmas", "Treinamentos": "🚀 Treinamentos", "Quizzes": "📝 Quizzes", "Avaliações": "🎓 Avaliações", "Auditoria": "🔍 Auditoria", "Gabaritos": "🔑 Gabaritos", "IA": "✨ IA"}.get(x, x),
            horizontal=True,
            label_visibility="collapsed"
        )

    st.divider()

    if selected_tab == "Setup":
            st.subheader("🛠️ Setup Inicial do Sistema")

            with st.expander("1 Conexao com Banco de Dados (Supabase)", expanded=not db.is_db_connected()):
                st.markdown("""
                1. Crie uma conta em [supabase.com](https://supabase.com).
                2. Crie um novo projeto.
                3. Copie a **Project URL** em **Project Settings > Data API**.
                4. Copie a **Publishable key** em **Project Settings > API Keys**
                   (em projetos antigos: **anon public key** em **Project Settings > API**).
                5. Use só a chave publicável/anon. Nunca use a **Secret key**.
                """)

                # Le valores atuais (secrets ou env)
                current_url = os.environ.get("SUPABASE_URL", "")
                current_key = (os.environ.get("SUPABASE_KEY")
                               or os.environ.get("SUPABASE_PUBLISHABLE_KEY", ""))
                try:
                    if not current_url:
                        current_url = st.secrets.get("SUPABASE_URL", "")
                    if not current_key:
                        current_key = (st.secrets.get("SUPABASE_KEY")
                                       or st.secrets.get("SUPABASE_PUBLISHABLE_KEY", ""))
                except Exception:
                    pass

                c1, c2 = st.columns(2)
                url_input = c1.text_input("Project URL", value=current_url, key="setup_url")
                key_input = c2.text_input("Publishable Key (ou anon public key)", type="password",
                                          value=current_key, key="setup_key")

                if st.button("Salvar Credenciais (Sessao Atual)", key="setup_save_creds"):
                    if url_input and key_input:
                        os.environ["SUPABASE_URL"] = url_input
                        os.environ["SUPABASE_KEY"] = key_input
                        st.cache_resource.clear()
                        st.success("Credenciais salvas! Recarregando...")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("Preencha ambos os campos.")

                if db.is_db_connected():
                    st.success("Conectado ao Supabase com sucesso!")
                else:
                    st.error("Desconectado.")
                    st.info("Se as credenciais estao configuradas no Streamlit Cloud, clique em 'Salvar Credenciais' acima para forcar a reconexao.")

            with st.expander("2️⃣ Criar Estrutura do Banco (Primeira Vez)", expanded=db.is_db_connected() and not db_structure_exists):
                st.warning("Atenção: As tabelas do banco de dados parecem não existir.")
                st.info("Copie o código abaixo e execute-o no 'SQL Editor' do seu projeto Supabase para criar toda a estrutura necessária.")

                try:
                    _docs_modelo = []
                    try:
                        import sysava_paths as _SP
                        _docs_modelo = [
                            os.path.join(str(_SP.RESOURCES_DIR), "docs", "DATABASE_MODEL.md"),
                            os.path.join(str(_SP.RUNTIME_DIR), "docs", "DATABASE_MODEL.md"),
                        ]
                    except Exception:
                        pass
                    _docs_modelo.append(os.path.join("docs", "DATABASE_MODEL.md"))
                    _arq_modelo = next((p for p in _docs_modelo if os.path.exists(p)), None)
                    if not _arq_modelo:
                        raise FileNotFoundError("docs/DATABASE_MODEL.md")
                    with open(_arq_modelo, "r", encoding="utf-8") as f:
                        content = f.read()

                    # Extrai o bloco de código SQL do arquivo markdown
                    sql_match = re.search(r"```sql\n(.*?)```", content, re.DOTALL)
                    if sql_match:
                        sql_code = sql_match.group(1).strip()
                        st.text_area("Código SQL para criar tabelas", sql_code, height=300, key="setup_sql_area")
                        if st.button("Já executei o SQL, verificar novamente"):
                            st.rerun()
                    else:
                        st.error("Não foi possível ler o bloco SQL do arquivo 'docs/DATABASE_MODEL.md'.")
                except FileNotFoundError:
                    st.error("Arquivo 'docs/DATABASE_MODEL.md' não encontrado. Verifique se ele está na pasta 'docs/'.")

            with st.expander("3️⃣ Dados da Escola", expanded=db.is_db_connected() and db_structure_exists):
                current_school = db.get_school()
                s_name = st.text_input("Nome da Escola", value=current_school['name'] if current_school else "Escola Modelo", disabled=not db_structure_exists, key="setup_school_name")
                s_gre = st.text_input("Regional (GRE)", value=current_school['gre'] if current_school else "GRE-01", disabled=not db_structure_exists, key="setup_school_gre")

                if st.button("Salvar Dados da Escola", disabled=not db_structure_exists, key="setup_save_school"):
                    if db.upsert_school(s_name, s_gre):
                        st.success("Dados da escola atualizados!")
                        st.rerun()
                    else:
                        st.error("Erro ao salvar.")

            with st.expander("4️⃣ Importar Estrutura (Turmas e Disciplinas)", expanded=db.is_db_connected() and db_structure_exists):
                st.info("Cole aqui o conteúdo do seu arquivo `Escola.txt` para criar turmas e disciplinas em lote.")
                import_text = st.text_area("Conteúdo do Arquivo", height=200, placeholder="Nome da Escola\nGRE: 21\nNome da Turma\nCódigo da Turma: 123\nDisciplina 1\nDisciplina 2...", disabled=not db_structure_exists, key="setup_import_text")

                if st.button("🚀 Processar Importação", disabled=not db_structure_exists, key="setup_do_import"):
                    if import_text.strip():
                        with st.spinner("Processando..."):
                            # Filtra linhas indesejadas antes de enviar para a função de importação
                            lines = import_text.split('\n')
                            ignore_list = [
                                "disciplinas:", 
                                "componentes curriculares:"
                            ]
                            filtered_lines = [line for line in lines if line.strip() and line.strip().lower() not in ignore_list]
                            filtered_text = "\n".join(filtered_lines)

                            success, msg = db.import_school_structure(filtered_text)
                            if success:
                                st.success("Importação concluída!")
                                st.text_area("Log de Importação", value=msg, height=150)
                            else:
                                st.error(f"Erro: {msg}")

            with st.expander("5️⃣ Importar / Exportar Cadastros (prof_iseduc)", expanded=False):
                st.caption(
                    "Pacote `.zip`/`.json` gerado pelo prof_iseduc com escola, turmas, "
                    "disciplinas e alunos (RA + nome). A importação é idempotente."
                )
                _prof_export = {}
                try:
                    _u_sess = db.get_user(st.session_state.get("username") or "")
                    _prof_export = {
                        "nome": st.session_state.get("usuario") or (_u_sess or {}).get("name") or "",
                        "ra": (_u_sess or {}).get("ra") or "",
                        "perfil": "Professor(a)",
                    }
                except Exception:
                    _prof_export = {"nome": st.session_state.get("usuario") or "", "ra": ""}

                cad_upload = st.file_uploader(
                    "Pacote de cadastros do prof_iseduc (.zip ou .json)",
                    type=["zip", "json"],
                    key="setup_cad_prof_upload",
                    disabled=not db.is_db_connected(),
                )
                if cad_upload is not None and db.is_db_connected():
                    try:
                        _dados_cad = cad_prof_iseduc.ler_pacote(cad_upload.getvalue())
                        _plano_cad = cad_prof_iseduc.planejar_importacao(_dados_cad)
                        if not _plano_cad.get("ok"):
                            for _e in _plano_cad.get("erros") or []:
                                st.error(_e)
                        else:
                            _r = _plano_cad.get("resumo") or {}
                            st.success(
                                f"Pacote válido: escola **{(_plano_cad.get('escola') or {}).get('nome')}** · "
                                f"{_r.get('turmas', 0)} turma(s), {_r.get('disciplinas', 0)} disciplina(s), "
                                f"{_r.get('alunos', 0)} aluno(s)."
                            )
                            for _a in _plano_cad.get("alertas") or []:
                                st.warning(_a)
                            m1, m2, m3, m4 = st.columns(4)
                            m1.metric("Turmas novas/existentes",
                                      f"{_r.get('turmas_novas', 0)}/{_r.get('turmas_existentes', 0)}")
                            m2.metric("Disciplinas novas/existentes",
                                      f"{_r.get('disciplinas_novas', 0)}/{_r.get('disciplinas_existentes', 0)}")
                            m3.metric("Alunos novos/existentes",
                                      f"{_r.get('alunos_novos', 0)}/{_r.get('alunos_existentes', 0)}")
                            m4.metric("Matrículas novas", _r.get("matriculas_novas", 0))
                            _prof_plano = _plano_cad.get("professor") or {}
                            st.caption(
                                f"Professor(a): {_prof_plano.get('nome') or '—'} "
                                f"(RA {_prof_plano.get('ra') or '—'}) → {_prof_plano.get('acao')}"
                            )
                            if _plano_cad.get("turmas"):
                                st.dataframe(pd.DataFrame(_plano_cad["turmas"]),
                                             use_container_width=True, hide_index=True)
                            if _plano_cad.get("disciplinas"):
                                with st.expander(f"Disciplinas ({len(_plano_cad['disciplinas'])})"):
                                    st.dataframe(pd.DataFrame(_plano_cad["disciplinas"]),
                                                 use_container_width=True, hide_index=True)
                            _criar_prof = st.checkbox(
                                "Criar conta de professor se não existir (senha inicial = RA)",
                                value=True, key="setup_cad_prof_criar_prof",
                            )
                            if st.button("📥 Aplicar importação de cadastros", type="primary",
                                         key="setup_cad_prof_apply"):
                                with st.spinner("Importando cadastros..."):
                                    _res = cad_prof_iseduc.importar_pacote(
                                        _dados_cad, aplicar=True, criar_professor=_criar_prof)
                                if _res.get("ok"):
                                    st.success("Cadastros importados com sucesso!")
                                else:
                                    st.warning("Importação concluída com avisos/erros.")
                                if _res.get("log"):
                                    st.text_area("Log da importação", value="\n".join(_res["log"]),
                                                 height=180, key="setup_cad_prof_log")
                                for _e in _res.get("erros") or []:
                                    st.error(_e)
                    except Exception as _exc:
                        st.error(f"Erro ao ler o pacote: {_exc}")

                st.divider()
                if st.button("📤 Gerar pacote de cadastros atuais (.zip)",
                             key="setup_cad_prof_export", disabled=not db.is_db_connected()):
                    try:
                        _bytes = cad_prof_iseduc.exportar_cadastros_atuais(_prof_export)
                        st.session_state["setup_cad_prof_export_zip"] = _bytes
                    except Exception as _exc:
                        st.error(f"Erro ao exportar cadastros: {_exc}")
                if st.session_state.get("setup_cad_prof_export_zip"):
                    st.download_button(
                        "⬇️ Baixar cadastros do SysAva (.zip)",
                        data=st.session_state["setup_cad_prof_export_zip"],
                        file_name="cadastros_sysava.zip",
                        mime="application/zip",
                        key="setup_cad_prof_download",
                    )

            if db.is_db_connected() and db_structure_exists:
                st.divider()
                st.success("🎉 Configuração básica concluída!")
                st.markdown("""
                    O sistema está pronto para ser utilizado. Você já pode começar a gerenciar usuários, aulas e avaliações nas outras abas.

                    Para mais informações, tutoriais e atualizações, visite o repositório oficial do projeto no GitHub:

                    **[https://github.com/helioprofcaic/SysAva](https://github.com/helioprofcaic/SysAva)**
                """)

                st.warning("""
                ⚠️ **Importante: Privacidade e Deploy Próprio**

                Se você está acessando este sistema através de um link compartilhado (ex: Streamlit Cloud de outro professor), saiba que **você está utilizando o banco de dados dele**.

                Para utilizar o SysAva na **sua escola** com total privacidade e controle sobre os dados dos seus alunos:
                1. Acesse o GitHub acima e faça um **Fork** (cópia) do projeto.
                2. Crie sua própria conta no **Streamlit Cloud**.
                3. Faça o deploy do **seu** repositório.
                4. Configure suas próprias credenciais do Supabase na aba de Configuração do seu novo link.
                """)

    elif selected_tab == "Usuários":
            st.info(
                "Para criar contas, desativar o acesso ao portal e remover cadastros, "
                "use a aba **Gestão de Usuários** no menu lateral. Os botões de "
                "desativar/desligar abaixo controlam a frequência (Falta/Inativo)."
            )
            if st.button("Abrir Gestão de Usuários", key="abrir_gestao_usuarios", type="primary"):
                st.session_state.page = "Gestão de Usuários"
                st.rerun()
            with st.expander("➕ Cadastrar Novo Usuário", expanded=False):
                with st.form("register_user_form", clear_on_submit=True):
                    col_a, col_b = st.columns(2)
                    with col_a:
                        new_name = st.text_input("Nome Completo", key="users_new_name")
                        new_user = st.text_input("Usuário (Login)", key="users_new_user")
                        new_ra = st.text_input("RA (Registro Acadêmico)", key="users_new_ra")
                    with col_b:
                        new_pass = st.text_input("Senha", type="password", key="users_new_pass")
                        new_role = st.selectbox("Função", ["student", "teacher", "admin"], format_func=lambda x: {"student": "Aluno", "teacher": "Professor", "admin": "Administrador"}.get(x, x), key="users_new_role")

                    if st.form_submit_button("Cadastrar", key="users_new_submit"):
                        if new_name and new_user and new_pass and new_ra:
                            hashed = auth.hash_password(new_pass)
                            _, error = db.create_user(new_user, hashed, new_name, new_ra, new_role)
                            if error:
                                st.error(f"Erro: {error}")
                            else:
                                st.success("Usuário cadastrado com sucesso!")
                                st.rerun()
                        else:
                            st.warning("Preencha todos os campos.")

            st.divider()
            st.subheader("Filtros de Usuarios")

            # --- FILTROS ---
            col_f1, col_f2 = st.columns(2)

            role_map_filter = {"Todos": None, "Alunos": "student", "Professores": "teacher", "Administradores": "admin"}
            selected_role_key = col_f1.selectbox("Filtrar por Funcao", list(role_map_filter.keys()), key="users_filter_role")

            selected_class_id = None
            if selected_role_key == "Alunos":
                classes = db.get_classes()
                class_options = {"Todas as Turmas": None}
                class_options.update({c['name']: c['id'] for c in classes})

                selected_class_name = col_f2.selectbox("Filtrar por Turma", list(class_options.keys()), key="users_filter_class")
                selected_class_id = class_options[selected_class_name]

            # --- LOGICA DE BUSCA E EXIBICAO ---
            st.subheader("Usuarios Cadastrados")
            users = []
            if selected_role_key == "Alunos" and selected_class_id is not None:
                users = db.get_students_by_class(selected_class_id)
            else:
                all_users = db.get_all_users()
                target_role = role_map_filter[selected_role_key]
                if target_role:
                    users = [u for u in all_users if u.get('role') == target_role]
                else:
                    users = all_users

            if users:
                role_map = {"student": "Aluno", "teacher": "Professor", "admin": "Administrador"}

                # Verifica se tem is_active (compatibilidade com banco antigo)
                has_active_field = users[0].get('is_active') is not None if users else False

                if selected_role_key == "Alunos" and selected_class_id is None:
                    # --- VISAO AGRUPADA POR TURMA ---
                    classes = db.get_classes()
                    class_map = {c['id']: c['name'] for c in classes}

                    # Agrupa alunos por turma
                    students_by_class = {}
                    unassigned = []
                    for u in users:
                        enrollment = db.get_user_enrollment(u['username'])
                        if enrollment and enrollment.get('class_id') in class_map:
                            cid = enrollment['class_id']
                            if cid not in students_by_class:
                                students_by_class[cid] = []
                            students_by_class[cid].append(u)
                        else:
                            unassigned.append(u)

                    # Exibe cada turma como uma secao
                    for cid, cname in sorted(class_map.items(), key=lambda x: x[1]):
                        students = students_by_class.get(cid, [])
                        if not students:
                            continue

                        with st.expander(f"{cname} ({len(students)} alunos)", expanded=False):
                            col_h1, col_h2, col_h3, col_h4, col_h5, col_h6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                            col_h1.markdown("**Nome**")
                            col_h2.markdown("**Usuario**")
                            col_h3.markdown("**Status**")
                            col_h4.markdown("**Acao**")
                            col_h5.markdown("**Desligar**")
                            col_h6.markdown("**Excluir**")
                            st.divider()

                            for u in students:
                                c1, c2, c3, c4, c5, c6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                                c1.write(u['name'])
                                c2.write(u['username'])

                                # Status (ativo/inativo)
                                is_active = u.get('is_active', True) if has_active_field else True
                                if has_active_field:
                                    c3.caption("Ativo" if is_active else "Inativo")
                                else:
                                    c3.caption("-")

                                # Botao Ativar/Desativar
                                if u['username'] != st.session_state.get('username'):
                                    if has_active_field:
                                        if is_active:
                                            if c4.button("Desativar", key=f"deact_{u['username']}"):
                                                _, err = db.toggle_user_active(u['username'], False)
                                                if err:
                                                    st.error(f"Erro: {err}")
                                                else:
                                                    st.success(f"Conta de {u['username']} desativada.")
                                                    st.rerun()
                                        else:
                                            if c4.button("Ativar", key=f"act_{u['username']}", type="primary"):
                                                _, err = db.toggle_user_active(u['username'], True)
                                                if err:
                                                    st.error(f"Erro: {err}")
                                                else:
                                                    st.success(f"Conta de {u['username']} ativada.")
                                                    st.rerun()
                                    else:
                                        c4.caption("-")

                                    # Botao Desligar (desativar + remover de frequência)
                                    if has_active_field and is_active:
                                        if c5.button("Desligar", key=f"desligar_{u['username']}", type="primary"):
                                            # 1. Desativa no banco
                                            _, err = db.toggle_user_active(u['username'], False)
                                            if err:
                                                st.error(f"Erro ao desativar: {err}")
                                            else:
                                                # 2. Adiciona às exceções de frequência
                                                ok, msg = adicionar_aluno_excecao_frequencia(
                                                    username=u['username'],
                                                    nome_aluno=u['name'],
                                                    ra=u.get('ra', ''),
                                                    turma=str(cid),
                                                    status="Falta"
                                                )
                                                if ok:
                                                    st.success(f"✅ {u['name']} desligado e removido das listas de frequência.")
                                                    st.rerun()
                                                else:
                                                    st.warning(f"Conta desativada, mas: {msg}")
                                    else:
                                        c5.caption("-")

                                    # Botao Excluir
                                    if c6.button("Excluir", key=f"del_user_{u['username']}"):
                                        _, err = db.delete_user(u['username'])
                                        if err:
                                            st.error(f"Erro: {err}")
                                        else:
                                            st.success(f"Usuario {u['username']} removido.")
                                            st.rerun()
                                else:
                                    c4.caption("Voce")
                                    c5.caption("-")
                                    c6.caption("-")
                                st.divider()

                    # Alunos sem turma
                    if unassigned:
                        with st.expander(f"Sem Turma ({len(unassigned)})", expanded=False):
                            col_h1, col_h2, col_h3, col_h4, col_h5, col_h6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                            col_h1.markdown("**Nome**")
                            col_h2.markdown("**Usuario**")
                            col_h3.markdown("**Status**")
                            col_h4.markdown("**Acao**")
                            col_h5.markdown("**Desligar**")
                            col_h6.markdown("**Excluir**")
                            st.divider()

                            for u in unassigned:
                                c1, c2, c3, c4, c5, c6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                                c1.write(u['name'])
                                c2.write(u['username'])
                                is_active = u.get('is_active', True) if has_active_field else True
                                if has_active_field:
                                    c3.caption("Ativo" if is_active else "Inativo")
                                else:
                                    c3.caption("-")

                                if u['username'] != st.session_state.get('username'):
                                    if has_active_field:
                                        if is_active:
                                            if c4.button("Desativar", key=f"deact_un_{u['username']}"):
                                                _, err = db.toggle_user_active(u['username'], False)
                                                if err: st.error(f"Erro: {err}")
                                                else: st.rerun()
                                        else:
                                            if c4.button("Ativar", key=f"act_un_{u['username']}", type="primary"):
                                                _, err = db.toggle_user_active(u['username'], True)
                                                if err: st.error(f"Erro: {err}")
                                                else: st.rerun()
                                    else:
                                        c4.caption("-")

                                    # Botao Desligar (desativar + remover de frequência)
                                    if has_active_field and is_active:
                                        if c5.button("Desligar", key=f"desligar_un_{u['username']}", type="primary"):
                                            _, err = db.toggle_user_active(u['username'], False)
                                            if err:
                                                st.error(f"Erro ao desativar: {err}")
                                            else:
                                                ok, msg = adicionar_aluno_excecao_frequencia(
                                                    username=u['username'],
                                                    nome_aluno=u['name'],
                                                    ra=u.get('ra', ''),
                                                    turma="sem_turma",
                                                    status="Falta"
                                                )
                                                if ok:
                                                    st.success(f"✅ {u['name']} desligado e removido das listas de frequência.")
                                                    st.rerun()
                                                else:
                                                    st.warning(f"Conta desativada, mas: {msg}")
                                    else:
                                        c5.caption("-")

                                    if c6.button("Excluir", key=f"del_un_{u['username']}"):
                                        _, err = db.delete_user(u['username'])
                                        if err: st.error(f"Erro: {err}")
                                        else: st.rerun()
                                else:
                                    c4.caption("Voce")
                                    c5.caption("-")
                                    c6.caption("-")
                                st.divider()

                else:
                    # --- VISAO FLAT (Professores, Admins, ou Turma especifica) ---
                    col_h1, col_h2, col_h3, col_h4, col_h5, col_h6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                    col_h1.markdown("**Nome**")
                    col_h2.markdown("**Usuario**")
                    col_h3.markdown("**Funcao**")
                    col_h4.markdown("**Acao**")
                    col_h5.markdown("**Desligar**")
                    col_h6.markdown("**Excluir**")
                    st.divider()

                    for u in users:
                        c1, c2, c3, c4, c5, c6 = st.columns([0.25, 0.2, 0.15, 0.2, 0.2, 0.15])
                        c1.write(u['name'])
                        c2.write(u['username'])
                        c3.write(role_map.get(u['role'], u['role']))

                        is_active = u.get('is_active', True) if has_active_field else True

                        if u['username'] != st.session_state.get('username'):
                            if has_active_field:
                                if is_active:
                                    if c4.button("Desativar", key=f"deact_{u['username']}"):
                                        _, err = db.toggle_user_active(u['username'], False)
                                        if err: st.error(f"Erro: {err}")
                                        else: st.rerun()
                                else:
                                    if c4.button("Ativar", key=f"act_{u['username']}", type="primary"):
                                        _, err = db.toggle_user_active(u['username'], True)
                                        if err: st.error(f"Erro: {err}")
                                        else: st.rerun()
                            else:
                                c4.caption("-")

                            # Botao Desligar (desativar + remover de frequência) - apenas para alunos
                            if has_active_field and is_active and u.get('role') == 'student':
                                if c5.button("Desligar", key=f"desligar_flat_{u['username']}", type="primary"):
                                    _, err = db.toggle_user_active(u['username'], False)
                                    if err:
                                        st.error(f"Erro ao desativar: {err}")
                                    else:
                                        # Busca a turma do aluno
                                        enrollment = db.get_user_enrollment(u['username'])
                                        turma_id = str(enrollment.get('class_id', 'geral')) if enrollment else 'geral'
                                        ok, msg = adicionar_aluno_excecao_frequencia(
                                            username=u['username'],
                                            nome_aluno=u['name'],
                                            ra=u.get('ra', ''),
                                            turma=turma_id,
                                            status="Falta"
                                        )
                                        if ok:
                                            st.success(f"✅ {u['name']} desligado e removido das listas de frequência.")
                                            st.rerun()
                                        else:
                                            st.warning(f"Conta desativada, mas: {msg}")
                            else:
                                c5.caption("-")

                            if c6.button("Excluir", key=f"del_user_{u['username']}"):
                                _, err = db.delete_user(u['username'])
                                if err: st.error(f"Erro: {err}")
                                else: st.rerun()
                        else:
                            c4.caption("Voce")
                            c5.caption("-")
                            c6.caption("-")
                        st.divider()
            else:
                st.info("Nenhum usuario encontrado com os filtros selecionados.")

            # --- IS-040: Frequencia (falta / inativo) ---
            st.divider()
            with st.expander("🚫 Frequência — status dos alunos (Falta / Inativo)", expanded=False):
                flags = db.get_frequency_flags()
                if not flags:
                    st.info("Não foi possível ler as flags de frequência do banco.")
                else:
                    rows = []
                    for username in sorted(flags, key=lambda u: (flags[u].get("name") or "")):
                        f = flags[username]
                        rows.append({
                            "username": username,
                            "Nome": f.get("name") or "",
                            "RA": str(f.get("ra") or ""),
                            "Frequência": f.get("frequencia_status") or "normal",
                            "Motivo": f.get("motivo") or "",
                        })
                    df_freq = pd.DataFrame(rows)

                    st.caption(
                        "**normal** = conta presença · **falta** = aparece na chamada iniciando como "
                        "Falta · **inativo** = excluído da lista de chamada (não bloqueia o login)."
                    )

                    edited_freq = st.data_editor(
                        df_freq,
                        column_config={
                            "username": None,
                            "Nome": st.column_config.TextColumn(disabled=True),
                            "RA": st.column_config.TextColumn(disabled=True),
                            "Frequência": st.column_config.SelectboxColumn(
                                "Frequência",
                                options=list(db.FREQUENCIA_STATUS_VALIDOS),
                                required=True,
                            ),
                            "Motivo": st.column_config.TextColumn("Motivo", width="medium"),
                        },
                        hide_index=True,
                        width="stretch",
                        key="editor_frequencia_alunos",
                    )

                    orig_freq = {
                        r["username"]: (r["Frequência"], r["Motivo"])
                        for _, r in df_freq.iterrows()
                    }
                    alterados = [
                        (r["username"], r["Frequência"], r["Motivo"])
                        for _, r in edited_freq.iterrows()
                        if (r["Frequência"], r["Motivo"]) != orig_freq.get(r["username"])
                    ]

                    contagem = df_freq["Frequência"].value_counts().to_dict()
                    st.caption(
                        f"Resumo: {contagem.get('normal', 0)} normal · "
                        f"{contagem.get('falta', 0)} falta · {contagem.get('inativo', 0)} inativo"
                    )

                    if st.button(
                        "💾 Salvar status de frequência",
                        key="btn_save_frequencia",
                        type="primary",
                        width="stretch",
                        disabled=not alterados,
                    ):
                        erros = 0
                        for username, st_frequencia, motivo in alterados:
                            _, err = db.set_frequency_flag(username, st_frequencia, motivo=motivo)
                            if err:
                                st.error(f"{username}: {err}")
                                erros += 1
                        if erros == 0:
                            ok, msg = db.sync_blacklist_json_mirror()
                            if ok:
                                st.success(f"{len(alterados)} aluno(s) atualizado(s). Espelho local: {msg}")
                            else:
                                st.warning(
                                    f"{len(alterados)} aluno(s) atualizado(s) no banco. "
                                    f"Espelho local não gravado ({msg}) — normal no Streamlit Cloud."
                                )
                            st.rerun()

    elif selected_tab == "Aulas":
            st.subheader("Aulas")

            with st.expander("➕ Criar Nova Turma"):
                with st.form("new_class_form", clear_on_submit=True):
                    class_name = st.text_input("Nome da Turma (ex: 3º Ano A - 2024)", key="aulas_new_class_name")
                    class_code = st.text_input("Código Único da Turma (ex: 3A2024)", key="aulas_new_class_code")
                    submitted_class = st.form_submit_button("Criar Turma", key="aulas_new_class_submit")
                    if submitted_class and class_name and class_code:
                        # Use a default school for simplicity, as school management is not a primary UI feature
                        school_id = db.upsert_school("Escola Padrão", "N/A")
                        if school_id:
                            new_class_id = db.upsert_class(class_name, class_code, school_id)
                            if new_class_id:
                                st.success(f"Turma '{class_name}' criada com sucesso!")
                                st.rerun()
                            else:
                                st.error("Erro ao criar a turma. O código pode já existir.")
                        else:
                            st.error("Erro ao acessar a escola padrão.")

            # Seletor de Turma
            classes = db.get_classes()
            class_options = {c['name']: c['id'] for c in classes} if classes else {}
            selected_class_name = st.selectbox("Selecione a Turma para gerenciar", options=["-- Selecione --"] + list(class_options.keys()), key="sel_class_aulas")

            if selected_class_name != "-- Selecione --":
                class_id = int(class_options[selected_class_name])

                with st.expander("➕ Criar Nova Disciplina e Vincular a esta Turma", key="exp_new_subj_aulas"):
                    with st.form("new_subject_form_tab2", clear_on_submit=True):
                        subject_name = st.text_input("Nome da Disciplina (ex: Programação com Python)", key="aulas_new_subj_name")
                        submitted_subject = st.form_submit_button("Criar e Vincular Disciplina", key="aulas_new_subj_submit")
                        if submitted_subject and subject_name:
                            subject_id = db.upsert_subject(subject_name)
                            if subject_id:
                                db.link_subject_to_class(class_id, subject_id)
                                st.success(f"Disciplina '{subject_name}' vinculada à turma '{selected_class_name}'!")
                                st.rerun()
                            else:
                                st.error("Erro ao criar a disciplina.")

                # Seletor de Disciplina (baseado na turma)
                subjects = db.get_subjects_for_class(class_id)
                subjects = [s for s in subjects if s.get('is_active', True)]
                subject_options = {s['name']: s['id'] for s in subjects}

                if not subjects:
                    st.warning("Esta turma não possui disciplinas vinculadas. Crie e vincule uma no formulário acima.")
                else:
                    selected_subject_name = st.selectbox("Selecione a Disciplina", options=list(subject_options.keys()), key="sel_subj_aulas")
                    subject_id = subject_options[selected_subject_name]

                    st.divider()

                    # Formulário de Criação (Agora vinculado à disciplina selecionada)
                    with st.expander(f"Adicionar Nova Aula em {selected_subject_name}", expanded=False, key="exp_aula_aulas"):
                        with st.form("new_lesson_form", clear_on_submit=True):
                            st.markdown("##### Preencher manualmente ou importar de arquivo .md")
                            uploaded_file = st.file_uploader("Importar Aula de arquivo Markdown", type=['md'])

                            title_val, desc_val, video_val = "", "", ""

                            if uploaded_file is not None:
                                # Lê o conteúdo do arquivo
                                content = uploaded_file.getvalue().decode("utf-8")

                                # Extrai o título (linha que começa com #)
                                title_match = re.search(r"^#\s*(.*)", content, re.MULTILINE)
                                if title_match:
                                    title_val = title_match.group(1).strip()
                                    # Remove a linha do título do conteúdo restante
                                    content = content[title_match.end():].strip()

                                # Extrai a URL do vídeo
                                video_match = re.search(r"\*\*Vídeo:\*\*\s*(https?://[^\s\n]+)", content, re.IGNORECASE)
                                if video_match:
                                    video_val = video_match.group(1).strip()
                                    # Remove a linha do vídeo do conteúdo restante
                                    content = content.replace(video_match.group(0), "").strip()

                                desc_val = content

                            title = st.text_input("Título da Aula", value=title_val, key="aulas_new_title")
                            description = st.text_area("Descrição", value=desc_val, height=250, key="aulas_new_desc")
                            video_url = st.text_input("URL do Vídeo (YouTube)", value=video_val, key="aulas_new_video")
                            submitted = st.form_submit_button("Salvar Aula", key="aulas_new_submit")

                            if submitted and title:
                                # Limpa o conteúdo (SVGs/Markdown) antes de enviar para o Supabase
                                clean_description = clean_svg_content(description)
                                _, error = db.create_lesson(title, subject_id, clean_description, video_url)
                                if error: st.error(f"Erro ao criar aula: {error}")
                                else: st.success(f"Aula criada com sucesso na disciplina {selected_subject_name}!"); st.rerun()

                    st.write(f"Aulas de **{selected_subject_name}** ({selected_class_name}):")
                    lessons = db.get_lessons_for_subject(subject_id)
                    st.dataframe(lessons, width="stretch", column_config={"id": "ID", "title": "Título", "video_url": "Link", "created_at": "Criado em"})

                    if lessons:
                        with st.expander("🗑️ Excluir Aulas (Individual ou Lote)"):
                            st.warning("Atenção: A exclusão é permanente e removerá também os quizzes e posts do fórum associados.")

                            lesson_options = {f"{l['id']} - {l['title']}": l['id'] for l in lessons}
                            selected_to_delete = st.multiselect("Selecione as aulas para excluir:", options=list(lesson_options.keys()), key="msel_del_aulas")

                            if selected_to_delete:
                                if st.button(f"Confirmar Exclusão de {len(selected_to_delete)} aula(s)", key="btn_del_aulas"):
                                    errors = []
                                    for lesson_key in selected_to_delete:
                                        lid = lesson_options[lesson_key]
                                        data, err = db.delete_lesson(lid)
                                        if err:
                                            errors.append(f"Erro em {lesson_key}: {err}")
                                        elif not data:
                                            errors.append(f"Não excluído (RLS/Permissão): {lesson_key}")
                                        time.sleep(0.1)

                                    if errors:
                                        for e in errors: st.error(e)
                                    else:
                                        st.success("Aulas excluídas com sucesso!")
                                        time.sleep(0.5)
                                        st.rerun()

    elif selected_tab == "Turmas":
            st.subheader("🏫 Gestão e Isolamento de Turmas")
            
            # 1. Seleção de Turma
            classes = db.get_classes()
            if not classes:
                st.warning("Nenhuma turma cadastrada.")
            else:
                class_options = {c['name']: c['id'] for c in classes}
                selected_class_name = st.selectbox("Selecione a Turma para configurar:", ["-- Selecione --"] + list(class_options.keys()), key="sel_class_turmas")
                
                if selected_class_name != "-- Selecione --":
                    class_id = class_options[selected_class_name]
                    
                    # --- Configuracao de Disciplinas (Visibilidade + Carga Horaria) ---
                    st.markdown("#### Configuracao das Disciplinas")
                    st.caption("Ative/desative disciplinas e configure a carga horaria (40h ou 80h) para cada uma.")

                    subjects_links = []
                    if db.is_db_connected():
                        try:
                            res = db.supabase.table("class_subjects").select("*, subjects(name, duration_type, max_hours, lessons_per_week, group_type, id)").eq("class_id", class_id).execute()
                            subjects_links = res.data if res.data else []
                        except Exception as e:
                            st.error(f"Erro ao buscar disciplinas vinculadas: {e}")

                    if not subjects_links:
                        st.info("Nenhuma disciplina vinculada a esta turma.")
                    else:
                        df_links = []
                        for link in subjects_links:
                            subj = link.get('subjects') or {}
                            dur_type = subj.get('duration_type')
                            lpw = subj.get('lessons_per_week')
                            
                            if dur_type == 'anual' or subj.get('group_type') == 'anual':
                                if lpw and int(lpw) >= 2:
                                    regime_str = "Anual (2 aulas/sem - 80h)"
                                else:
                                    regime_str = "Anual (1 aula/sem - 40h)"
                            else:
                                regime_str = "Mensal (8 aulas/sem - 40h)"

                            df_links.append({
                                "id": link['id'],
                                "subject_id": subj.get('id'),
                                "Disciplina": subj.get('name', 'N/A'),
                                "Regime": regime_str,
                                "Ativo": link.get('is_active', True)
                            })

                        df_links_pd = pd.DataFrame(df_links)
                        edited_links = st.data_editor(
                            df_links_pd,
                            column_config={
                                "id": None,
                                "subject_id": None,
                                "Disciplina": st.column_config.TextColumn(disabled=True),
                                "Regime": st.column_config.SelectboxColumn(
                                    "Regime / Formato",
                                    options=[
                                        "Mensal (8 aulas/sem - 40h)",
                                        "Anual (1 aula/sem - 40h)",
                                        "Anual (2 aulas/sem - 80h)"
                                    ],
                                    help="Mensal = 40h (8 aulas/semana) | Anual = 40h (1 aula/semana) ou 80h"
                                ),
                                "Ativo": st.column_config.CheckboxColumn("Ativo", help="Se desmarcado, a disciplina sera ocultada nos seletores desta turma.")
                            },
                            hide_index=True,
                            width="stretch",
                            key=f"editor_links_{class_id}"
                        )

                        if st.button("Salvar Configuracoes", width="stretch", key="btn_save_status_turmas"):
                            visibility_changed = False
                            for idx, row in edited_links.iterrows():
                                orig = df_links_pd.iloc[idx]
                                # Atualiza visibilidade
                                if row['Ativo'] != orig['Ativo']:
                                    db.supabase.table("class_subjects").update({"is_active": row['Ativo']}).eq("id", row['id']).execute()
                                    visibility_changed = True
                                # Atualiza carga horaria e regime
                                if row['Regime'] != orig['Regime']:
                                    selected_regime = row['Regime']
                                    if "Mensal" in selected_regime:
                                        dur_val = 'mensal'
                                        max_h = 40
                                        lpw_val = 8
                                        grp_val = 'semana'
                                    elif "80h" in selected_regime:
                                        dur_val = 'anual'
                                        max_h = 80
                                        lpw_val = 2
                                        grp_val = 'anual'
                                    else: # Anual 40h (1 aula/sem)
                                        dur_val = 'anual'
                                        max_h = 40
                                        lpw_val = 1
                                        grp_val = 'anual'

                                    subject_id_to_update = int(row['subject_id']) if pd.notna(row['subject_id']) else None
                                    if subject_id_to_update:
                                        update_data = {
                                            "duration_type": dur_val,
                                            "max_hours": max_h,
                                            "lessons_per_week": lpw_val,
                                            "group_type": grp_val
                                        }
                                        try:
                                            db.supabase.table("subjects").update(update_data).eq("id", subject_id_to_update).execute()
                                        except Exception:
                                            db.supabase.table("subjects").update({"duration_type": dur_val}).eq("id", subject_id_to_update).execute()
                            if visibility_changed:
                                # Invalida o cache de disciplinas da turma para que a
                                # nova visibilidade (is_active) apareca imediatamente.
                                local_cache.invalidate(f"subjects_for_class:{class_id}")
                            st.success("Configuracoes atualizadas!")
                            st.rerun()

                    st.divider()

                    # --- PROBLEMA 2: Isolamento por Matriz (Clonagem) ---
                    st.markdown("#### 🌳 Instanciar Disciplina Matriz (Isolamento)")
                    st.info("Cria uma cópia exclusiva de uma disciplina matriz para esta turma, garantindo isolamento total de Fórum, Quizzes e Notas.")
                    
                    all_subjects = db.get_subjects()
                    # Filtra apenas disciplinas que não são 'training'
                    matrix_options = {s['name']: s['id'] for s in all_subjects if s.get('type') != 'training'}
                    
                    selected_matrix = st.selectbox("Escolha a Disciplina Matriz (Origem):", ["-- Selecione --"] + list(matrix_options.keys()), key="sel_matrix_turmas")
                    
                    if selected_matrix != "-- Selecione --":
                        matrix_id = matrix_options[selected_matrix]
                        new_subject_name = st.text_input("Nome da Nova Disciplina Isolada:", value=f"{selected_matrix} ({selected_class_name})", key="txt_new_subj_turmas")
                        
                        st.warning("⚠️ **Atenção:** Ao instanciar uma disciplina, os alunos desta turma começarão com **0% de progresso** na nova cópia. O histórico de aulas e quizzes da Matriz **não** será transferido, garantindo o isolamento total.")
                        
                        if st.button("🚀 Criar Instância Isolada para esta Turma", type="primary", width="stretch", key="btn_clone_turmas"):
                            with st.spinner("Clonando estrutura de aulas e quizzes..."):
                                # 1. Criar a nova disciplina
                                new_sub_id = db.upsert_subject(new_subject_name)
                                if new_sub_id:
                                    # 2. Vincular à turma
                                    db.link_subject_to_class(class_id, new_sub_id)
                                    
                                    # 3. Clonar Aulas, Quizzes e Questões
                                    lessons = db.get_lessons_for_subject_full(matrix_id)
                                    for l in lessons:
                                        new_l_data, err = db.create_lesson(l['title'], new_sub_id, strip_base64_images(l.get('description', '')), l.get('video_url', ''))
                                        if not err and new_l_data:
                                            new_lesson_id = new_l_data[0]['id']
                                            old_quiz = db.get_quiz_for_lesson(l['id'])
                                            if old_quiz:
                                                new_quiz_data, q_err = db.create_quiz(new_lesson_id, old_quiz['title'])
                                                if not q_err and new_quiz_data:
                                                    new_quiz_id = new_quiz_data[0]['id']
                                                    old_questions = db.get_quiz_questions(old_quiz['id'])
                                                    for q in old_questions:
                                                        db.create_quiz_question(new_quiz_id, q['question_text'], q['options'], q['correct_option_index'])
                                    
                                    st.success(f"Disciplina '{new_subject_name}' instanciada e isolada!")
                                    st.balloons()
                                    time.sleep(1)
                                    st.rerun()

    elif selected_tab == "Treinamentos":
            st.subheader("🚀 Gerenciar Treinamentos e Olimpíadas")
            st.markdown("Crie disciplinas flutuantes e vincule-as a múltiplas turmas. Ideal para preparatórios, olimpíadas e revisões.")

            with st.expander("➕ Criar Novo Treinamento/Olimpíada"):
                with st.form("new_training_form", clear_on_submit=True):
                    training_name = st.text_input("Nome do Treinamento (ex: Olimpíada de Informática 2024)", key="training_new_name")
                    if st.form_submit_button("Criar Treinamento", key="training_new_submit"):
                        if training_name:
                            # Cria a disciplina com o tipo 'training'
                            training_id = db.upsert_subject(training_name, type='training')
                            if training_id:
                                st.success(f"Treinamento '{training_name}' criado! Agora vincule as turmas abaixo.")
                                st.rerun()
                            else:
                                st.error("Erro ao criar o treinamento.")

            st.divider()
            st.subheader("Vincular Turmas e Gerenciar Aulas")

            # 1. Selecionar o treinamento
            all_subjects = db.get_subjects()
            training_subjects = {s['name']: s['id'] for s in all_subjects if s.get('type') == 'training'}

            if not training_subjects:
                st.info("Nenhum treinamento criado ainda. Crie um no formulário acima.")
            else:
                selected_training_name = st.selectbox("Selecione o Treinamento para gerenciar:", options=list(training_subjects.keys()), key="sel_training")
                training_id = int(training_subjects[selected_training_name])

                # 2. Vincular turmas
                st.markdown("#### Vincular Turmas a este Treinamento")
                all_classes = db.get_classes()
                class_map = {c['id']: c['name'] for c in all_classes}

                # Turmas atualmente vinculadas
                linked_class_ids = db.get_classes_for_subject(training_id)

                selected_class_ids = st.multiselect(
                    "Selecione todas as turmas que participarão deste treinamento:",
                    options=list(class_map.keys()),
                    format_func=lambda class_id: class_map[class_id],
                    default=list(linked_class_ids) if linked_class_ids else [],
                    key="msel_link_training"
                )

                if st.button("💾 Salvar Vínculos de Turmas", key="btn_save_links_training"):
                    db.update_training_links(training_id, selected_class_ids)
                    st.success("Vínculos de turmas atualizados com sucesso!")
                    st.rerun()

                st.divider()

                # 3. Gerenciar aulas do treinamento (reaproveitando a lógica anterior)
                st.markdown(f"#### Aulas de **{selected_training_name}**")
                with st.expander(f"Adicionar Nova Aula em {selected_training_name}", expanded=False):
                    with st.form(f"new_lesson_training_form_{training_id}", clear_on_submit=True):
                        title = st.text_input("Título da Aula", key=f"training_lesson_title_{training_id}")
                        description = st.text_area("Descrição", key=f"training_lesson_desc_{training_id}")
                        video_url = st.text_input("URL do Vídeo (YouTube)", key=f"training_lesson_video_{training_id}")
                        submitted = st.form_submit_button("Salvar Aula", key=f"training_lesson_submit_{training_id}")

                        if submitted and title:
                            _, error = db.create_lesson(title, training_id, strip_base64_images(description), video_url)
                            if error:
                                st.error(f"Erro ao criar aula: {error}")
                            else:
                                st.success(f"Aula criada com sucesso no treinamento {selected_training_name}!")
                                st.rerun()

                lessons = db.get_lessons_for_subject(training_id)
                st.dataframe(lessons, width="stretch", column_config={"id": "ID", "title": "Título", "video_url": "Link", "created_at": "Criado em"})


    elif selected_tab == "Quizzes":
            st.subheader("Gerenciar Quizzes")

            # --- Seletor de Contexto em Cascata ---
            classes = db.get_classes()
            if not classes:
                st.warning("Cadastre turmas primeiro no sistema.")
            else:
                class_options = {c['name']: c['id'] for c in classes}
                selected_class_name_qz = st.selectbox("Selecione a Turma", options=["-- Selecione --"] + list(class_options.keys()), key="sel_class_quizzes")

                if selected_class_name_qz != "-- Selecione --":
                    class_id_qz = int(class_options[selected_class_name_qz])
                    subjects = db.get_subjects_for_class(class_id_qz)
                    subjects = [s for s in subjects if s.get('is_active', True)]

                    if not subjects:
                        st.warning("Esta turma ainda não possui disciplinas cadastradas.")
                    else:
                        subject_options = {s['name']: s['id'] for s in subjects} if subjects else {}
                        selected_subject_name_qz = st.selectbox("Selecione a Disciplina", options=["-- Selecione --"] + list(subject_options.keys()), key="sel_subj_quizzes")

                        if selected_subject_name_qz != "-- Selecione --":
                            subject_id_qz = int(subject_options[selected_subject_name_qz])
                            lessons = db.get_lessons_for_subject(subject_id_qz)

                            if not lessons:
                                st.warning("Nenhuma aula cadastrada nesta disciplina para receber um quiz.")
                            else:
                                lesson_map = {lesson['title']: lesson['id'] for lesson in lessons} if lessons else {}
                                selected_lesson_title = st.selectbox("Selecione a Aula", options=["-- Selecione --"] + list(lesson_map.keys()), key="sel_lesson_quizzes")

                                if selected_lesson_title != "-- Selecione --":
                                    lesson_id = int(lesson_map[selected_lesson_title])
                                    st.divider()

                                    # Verifica se já existe quiz para esta aula
                                    quiz = db.get_quiz_for_lesson(lesson_id)

                                    if not quiz:
                                        st.info("Nenhum quiz encontrado para esta aula.")
                                        with st.form("create_quiz_form"):
                                            st.write("Criar Novo Quiz", key="quiz_create_label")
                                            quiz_title = st.text_input("Título do Quiz", key="quiz_create_title")
                                            submitted = st.form_submit_button("Criar Quiz")
                                            if submitted and quiz_title:
                                                _, error = db.create_quiz(lesson_id, quiz_title)
                                                if error:
                                                    st.error(f"Erro ao criar quiz: {error}")
                                                else:
                                                    st.success("Quiz criado com sucesso! Agora você pode adicionar questões.")
                                                    st.rerun()
                                    else:
                                        st.markdown(f"### Editando Quiz: {quiz['title']}")

                                        # Exibir questões existentes
                                        questions = db.get_quiz_questions(quiz['id'])
                                        if questions:
                                            with st.expander(f"Ver {len(questions)} questões cadastradas", expanded=False):
                                                for i, q in enumerate(questions):
                                                    col_q, col_del = st.columns([0.9, 0.1])
                                                    with col_q:
                                                        st.markdown(f"**{i+1}. {format_display_text(q['question_text'])}**")
                                                        st.caption(f"Opções: {', '.join([format_display_text(o) for o in q.get('options', [])])} | Correta: {format_display_text(q['options'][q['correct_option_index']]) if 0 <= q.get('correct_option_index', 0) < len(q.get('options', [])) else '?'}")
                                                    with col_del:
                                                        if st.button("🗑️", key=f"del_qq_{q['id']}", help="Excluir questão"):
                                                            db.delete_quiz_question(q['id'])
                                                            st.rerun()
                                                    st.divider()

                                        st.markdown("#### Adicionar Nova Questão")
                                        with st.form("add_question_form", clear_on_submit=True):
                                            question_text = st.text_input("Enunciado da Questão", key=f"quiz_new_q_text_{quiz['id']}")
                                            options_str = st.text_area("Opções (separadas por vírgula)", help="Ex: Azul, Vermelho, Verde", key=f"quiz_new_q_opts_{quiz['id']}")
                                            correct_option_index = st.number_input("Índice da Opção Correta (0 = 1ª opção)", min_value=0, step=1, key=f"quiz_new_q_idx_{quiz['id']}")

                                            submitted = st.form_submit_button("Adicionar Questão")

                                            if submitted and question_text and options_str:
                                                options = [opt.strip() for opt in options_str.split(',') if opt.strip()]
                                                if len(options) < 2:
                                                    st.error("Adicione pelo menos 2 opções.")
                                                elif correct_option_index >= len(options):
                                                    st.error(f"Índice inválido. Máximo: {len(options)-1}")
                                                else:
                                                    _, error = db.create_quiz_question(quiz['id'], question_text, options, correct_option_index)
                                                    if error:
                                                        st.error(f"Erro ao adicionar questão: {error}")
                                                    else:
                                                        st.success("Questão adicionada com sucesso!")
                                                        st.rerun()

    elif selected_tab == "Avaliações":
            st.subheader("Gerenciar Avaliações (Provas)")

            # --- Seletor de Contexto (Igual ao de Aulas) ---
            classes = db.get_classes()
            class_options = {c['name']: c['id'] for c in classes} if classes else {}
            selected_class_name_av = st.selectbox("Selecione a Turma", options=["-- Selecione --"] + list(class_options.keys()), key="sel_class_av")

            if selected_class_name_av != "-- Selecione --":
                class_id_av = int(class_options[selected_class_name_av])
                subjects = db.get_subjects_for_class(class_id_av)
                subjects = [s for s in subjects if s.get('is_active', True)]
                subject_options = {s['name']: s['id'] for s in subjects} if subjects else {}

                if not subjects:
                    st.warning("Turma sem disciplinas.")
                else:
                    # Garante que o selectbox tenha um valor padrão válido para evitar estado vazio
                    options_list_av = ["-- Selecione --"] + list(subject_options.keys())
                    selected_subject_name_av = st.selectbox(
                        "Selecione a Disciplina", 
                        options=options_list_av, 
                        key="sel_subj_av"
                    )

                    if selected_subject_name_av != "-- Selecione --":
                        subject_id_av = int(subject_options[selected_subject_name_av])

                        st.divider()

                        # --- Listagem e Criação de Avaliações ---
                        assessments = db.get_assessments_by_subject(subject_id_av)

                        col_list, col_create = st.columns([0.6, 0.4])

                        with col_create:
                            st.markdown("#### Nova Avaliação")
                            with st.form("create_assessment_form"):
                                assessment_types = [
                                    "T1_N1", "T1_N2", "T1_N3",  # Trimestre 1
                                    "T2_N1", "T2_N2", "T2_N3",  # Trimestre 2
                                    "T3_N1", "T3_N2", "T3_N3",  # Trimestre 3
                                    "RM", "Outros"
                                ]
                                av_type = st.selectbox("Tipo", assessment_types)
                                av_title = st.text_input("Título (ex: Prova de Python Básico)", key="av_new_title")
                                if st.form_submit_button("Criar Avaliação"):
                                    # Verifica se já existe esse tipo para a disciplina (opcional, mas recomendado)
                                    existing = [a for a in assessments if a['type'] == av_type]
                                    if existing and av_type != "Outros":
                                        st.warning(f"Já existe uma avaliação {av_type} para esta disciplina.")
                                    else:
                                        _, err = db.create_assessment(subject_id_av, av_type, av_title)
                                        if err: st.error(err)
                                        else: st.rerun()

                        with col_list:
                            st.markdown("#### Avaliações Existentes")
                            if not assessments:
                                st.info("Nenhuma avaliação criada.")

                            # Seletor para editar uma avaliação específica
                            assessment_map = {f"{a['type']} - {a['title']}": a for a in assessments}
                            selected_assessment_key = st.selectbox("Selecione para editar questões:", options=["-- Selecione --"] + list(assessment_map.keys()), key="sel_edit_av")

                            # --- Exclusão de Avaliação ---
                            if selected_assessment_key != "-- Selecione --":
                                target_assessment = assessment_map[selected_assessment_key]
                                target_id = target_assessment['id']
                                if st.button(f"🗑️ Excluir '{target_assessment['title']}' ({target_assessment['type']})", key=f"btn_del_av_{target_id}"):
                                    st.session_state[f"confirm_del_av_{target_id}"] = True
                                if st.session_state.get(f"confirm_del_av_{target_id}"):
                                    st.warning("A exclusão remove a avaliação, suas questões, respostas e notas dos alunos. Confirmar?")
                                    c_yes_del, c_no_del = st.columns(2)
                                    with c_yes_del:
                                        if st.button("✅ Excluir Avaliação", type="primary", key=f"btn_confirm_del_av_{target_id}", use_container_width=True):
                                            _, err = db.delete_assessment(target_id)
                                            if err:
                                                st.error(f"Erro ao excluir: {err}")
                                            else:
                                                st.success("Avaliação excluída.")
                                                st.session_state.pop(f"confirm_del_av_{target_id}", None)
                                                st.rerun()
                                    with c_no_del:
                                        if st.button("Cancelar", key=f"btn_cancel_del_av_{target_id}", use_container_width=True):
                                            st.session_state.pop(f"confirm_del_av_{target_id}", None)
                                            st.rerun()

                        # --- Gerenciamento de Questões da Avaliação Selecionada ---
                        if selected_assessment_key != "-- Selecione --":
                            assessment = assessment_map[selected_assessment_key]
                            st.divider()
                            st.markdown(f"### Editando: {assessment['title']} ({assessment['type']})")

                            # --- Edição do nome da avaliação ---
                            with st.expander("✏️ Editar nome da avaliação", expanded=False):
                                with st.form(f"edit_assessment_title_form_{assessment['id']}"):
                                    new_av_title = st.text_input(
                                        "Nome da avaliação",
                                        value=assessment.get('title') or "",
                                        key=f"edit_av_title_{assessment['id']}"
                                    )
                                    if st.form_submit_button("Salvar nome"):
                                        clean_title = (new_av_title or "").strip()
                                        if not clean_title:
                                            st.error("O nome da avaliação não pode ficar vazio.")
                                        elif clean_title == (assessment.get('title') or ""):
                                            st.info("O nome não foi alterado.")
                                        else:
                                            _, err = db.update_assessment_title(assessment['id'], clean_title)
                                            if err:
                                                st.error(f"Erro ao atualizar o nome: {err}")
                                            else:
                                                st.success("Nome da avaliação atualizado.")
                                                # Mantém a seleção após renomear (a chave do selectbox usa tipo + título)
                                                st.session_state["sel_edit_av"] = f"{assessment['type']} - {clean_title}"
                                                st.rerun()

                            # Lista questões atuais
                            questions = db.get_assessment_questions(assessment['id'])
                            st.write(f"Questões cadastradas: {len(questions)}/10")
                            for i, q in enumerate(questions):
                                col_q, col_del = st.columns([0.9, 0.1])
                                with col_q:
                                    q_type_val = q.get('question_type')
                                    q_text_fmt = format_display_text(q['question_text'])
                                    if q_type_val == 'code_web':
                                        tipo_icon = "💻"
                                        st.markdown(f"{i+1}. {tipo_icon} **[Código Web]** {q_text_fmt}")
                                        if q.get('options') and "LINK_REQUIRED" in q['options']:
                                            st.caption("   ↳ 🔗 Solicita link externo (GitHub/Vercel)")
                                    elif q_type_val == 'subjective':
                                        tipo_icon = "📝"
                                        st.markdown(f"{i+1}. {tipo_icon} {q_text_fmt}")
                                        if q.get('options') and "LINK_REQUIRED" in q['options']:
                                            st.caption("   ↳ 🔗 Solicita link externo (GitHub/Drive)")
                                    else:
                                        tipo_icon = "🔘"
                                        st.markdown(f"{i+1}. {tipo_icon} {q_text_fmt}")
                                with col_del:
                                    if st.button("🗑️", key=f"del_aq_{q['id']}", help="Excluir questão"):
                                        db.delete_assessment_question(q['id'])
                                        st.rerun()

                            st.divider()

                            # --- Importação de Questões de Quizzes ---
                            with st.expander("📂 Importar do Banco de Questões (Quizzes)", expanded=False):
                                st.caption(f"Questões disponíveis para {assessment['type']} (filtradas por conteúdo).")

                                # Lógica para sugerir o escopo
                                is_ds_class = any(term in selected_class_name_av.upper() for term in ["DS", "SIS", "DESENVOLVIMENTO"])
                                default_scope_index = 0 if is_ds_class else 1

                                scope_mode_option = st.radio(
                                    "Escopo de Busca:",
                                    ["Automático (Cursos Técnicos)", "Manual (por intervalo de aulas)"],
                                    index=default_scope_index,
                                    horizontal=True,
                                    key=f"av_scope_radio_{assessment['id']}"
                                )
                                scope_mode = "auto" if "Automático" in scope_mode_option else "manual"

                                workload_val = 80
                                start_lesson, end_lesson = None, None

                                if scope_mode == 'auto':
                                    workload_opt = st.radio("Carga Horária da Disciplina:", ["40h (8 aulas/sem)", "80h (10 aulas/sem)"], horizontal=True, key=f"av_workload_radio_{assessment['id']}", index=1 if is_ds_class else 0)
                                    workload_val = 80 if "80h" in workload_opt else 40
                                else: # Manual
                                    col_start, col_end = st.columns(2)
                                    start_lesson = col_start.number_input("Da Aula (Nº):", min_value=1, value=1, step=1, key=f"av_start_lesson_{assessment['id']}")
                                    # Garante que o valor padrão seja no mínimo igual ao start_lesson para evitar erro do Streamlit
                                    end_lesson = col_end.number_input("Até a Aula (Nº):", min_value=start_lesson, value=max(start_lesson, 5), step=1, key=f"av_end_lesson_{assessment['id']}")

                                quiz_questions = db.get_all_quiz_questions_for_subject(subject_id_av, assessment['type'], workload_val, scope_mode, start_lesson, end_lesson)                            

                                if not quiz_questions:
                                    st.info(f"Nenhuma questão encontrada nos quizzes para o escopo selecionado.")
                                else:
                                    # Mapeia questões para seleção
                                    q_options = {f"{q['id']} - {q['question_text']}": q for q in quiz_questions}
                                    all_keys = list(q_options.keys())

                                    # Chaves dependem do escopo: trocar modo/intervalo recria o sorteio e o seletor
                                    scope_sig = f"{scope_mode}_{workload_val}_{start_lesson}_{end_lesson}"
                                    session_key_rand = f"rand_q_{assessment['id']}_{scope_sig}"
                                    msel_key = f"msel_import_av_{assessment['id']}_{scope_sig}"

                                    if session_key_rand not in st.session_state or any(k not in q_options for k in st.session_state[session_key_rand]):
                                        st.session_state[session_key_rand] = random.sample(all_keys, min(10, len(all_keys)))

                                    if st.button("🎲 Sortear Novamente (10 questões)", key=f"reroll_av_{assessment['id']}"):
                                        st.session_state[session_key_rand] = random.sample(all_keys, min(10, len(all_keys)))
                                        st.session_state[msel_key] = list(st.session_state[session_key_rand])
                                        st.rerun()

                                    if msel_key not in st.session_state:
                                        st.session_state[msel_key] = [k for k in st.session_state[session_key_rand] if k in q_options]
                                    else:
                                        st.session_state[msel_key] = [k for k in st.session_state[msel_key] if k in q_options]

                                    selected_keys = st.multiselect(
                                        "Selecione as questões para importar:",
                                        options=all_keys,
                                        key=msel_key
                                    )

                                    if st.button(f"📥 Importar {len(selected_keys)} Questões Selecionadas", key=f"btn_import_av_{assessment['id']}"):
                                        count = 0
                                        for key in selected_keys:
                                            q = q_options[key]
                                            _, err = db.create_assessment_question(assessment['id'], q['question_text'], 'objective', q.get('options', []), q.get('correct_option_index', 0))
                                            if not err: count += 1
                                        st.success(f"{count} questões importadas com sucesso!")
                                        st.rerun()

                            st.markdown("#### Adicionar Questão")
                            q_type = st.radio(
                                "Tipo da Questão",
                                ["Objetiva", "Subjetiva", "Código Web (HTML/CSS/JS)"],
                                horizontal=True,
                                key=f"av_new_q_type_{assessment['id']}"
                            )

                            with st.form("add_assessment_question"):
                                q_text = st.text_area("Enunciado da Questão", key=f"av_new_q_text_{assessment['id']}")

                                options = []
                                correct_idx = 0

                                if q_type == "Objetiva":
                                    opts_str = st.text_input("Opções (separadas por vírgula)", help="Ex: A, B, C, D", key=f"av_new_q_opts_{assessment['id']}")
                                    correct_idx = st.number_input("Índice da Correta (0 = 1ª opção)", min_value=0, step=1, key=f"av_new_q_idx_{assessment['id']}")
                                    if opts_str:
                                        options = [o.strip() for o in opts_str.split(',') if o.strip()]
                                elif q_type == "Subjetiva":
                                    st.info("ℹ️ O aluno terá um campo de texto para a resposta dissertativa.")
                                    require_link = st.checkbox("Adicionar campo para envio de Link (GitHub/Drive)?", value=True, key=f"av_new_q_link_{assessment['id']}")
                                    options = ["LINK_REQUIRED"] if require_link else []
                                    correct_idx = 0
                                else: # Código Web (HTML/CSS/JS)
                                    st.info("ℹ️ O aluno terá 3 editores (HTML, CSS, JavaScript) com live preview e validação automática de sintaxe para impedir respostas em texto comum/inválido.")
                                    col_opt1, col_opt2, col_opt3 = st.columns(3)
                                    with col_opt1:
                                        req_css = st.checkbox("Exigir CSS obrigatório?", value=False, key=f"av_new_q_req_css_{assessment['id']}")
                                    with col_opt2:
                                        req_js = st.checkbox("Exigir JavaScript obrigatório?", value=False, key=f"av_new_q_req_js_{assessment['id']}")
                                    with col_opt3:
                                        req_link_web = st.checkbox("Solicitar link do projeto (GitHub/Vercel)?", value=False, key=f"av_new_q_link_web_{assessment['id']}")
                                    
                                    options = ["CODE_WEB", "REQ_HTML"]
                                    if req_css: options.append("REQ_CSS")
                                    if req_js: options.append("REQ_JS")
                                    if req_link_web: options.append("LINK_REQUIRED")
                                    correct_idx = 0

                                if st.form_submit_button("Salvar Questão"):
                                    if q_type == "Subjetiva":
                                        type_db = 'subjective'
                                    elif q_type == "Código Web (HTML/CSS/JS)":
                                        type_db = 'code_web'
                                    else:
                                        type_db = 'objective'
                                    _, err = db.create_assessment_question(assessment['id'], q_text, type_db, options, correct_idx)
                                    if err: st.error(err)
                                    else: 
                                        st.success("Questão adicionada!")
                                        st.rerun()

    elif selected_tab == "Auditoria":
            st.subheader("Auditoria de Conteudo")
            st.markdown("Analise problemas em questoes, avaliacoes e identifique aulas sem quiz.")

            audit_mode = st.radio(
                "Modo de Auditoria",
                ["Questoes de Quizzes", "Questoes de Avaliacoes", "Aulas sem Quiz"],
                horizontal=True,
                key="audit_mode_radio"
            )

            # Filtros de Contexto
            classes = db.get_classes()
            class_options_aud = {c['name']: c['id'] for c in classes} if classes else {}
            selected_class_name_aud = st.selectbox("Selecione a Turma (Opcional)", options=["-- Todas as Turmas --"] + list(class_options_aud.keys()), key="sel_class_aud")

            subject_id_aud = None
            if selected_class_name_aud != "-- Todas as Turmas --":
                class_id_aud = int(class_options_aud[selected_class_name_aud])
                subjects_aud = db.get_subjects_for_class(class_id_aud)
                subj_opt_aud = {s['name']: s['id'] for s in subjects_aud}
                selected_subject_name_aud = st.selectbox("Selecione a Disciplina", options=["-- Todas as Disciplinas --"] + list(subj_opt_aud.keys()), key="sel_subj_aud")
                if selected_subject_name_aud != "-- Todas as Disciplinas --":
                    subject_id_aud = int(subj_opt_aud[selected_subject_name_aud])

            if 'audit_results' not in st.session_state:
                st.session_state.audit_results = None

            # ====================================================================
            # MODO: AULAS SEM QUIZ
            # ====================================================================
            if audit_mode == "Aulas sem Quiz":
                if st.button("Buscar Aulas sem Quiz", key="audit_no_quiz_btn"):
                    with st.spinner("Analisando aulas..."):
                        # Busca disciplinas para analise
                        if subject_id_aud:
                            subjects_to_check = [{'id': subject_id_aud, 'name': selected_subject_name_aud}]
                        else:
                            all_subjects = db.get_subjects()
                            subjects_to_check = [s for s in all_subjects if s.get('type') != 'training']

                        lessons_without_quiz = []
                        total_lessons_checked = 0

                        for subj in subjects_to_check:
                            lessons = db.get_lessons_for_subject(subj['id'])
                            quizzes_subj = db.get_quizzes_for_subject(subj['id'])
                            lessons_with_quiz_set = set(q['lesson_id'] for q in quizzes_subj if q.get('lesson_id'))

                            for lesson in lessons:
                                total_lessons_checked += 1
                                if lesson['id'] not in lessons_with_quiz_set:
                                    # Busca nome da turma
                                    class_name = "N/A"
                                    linked_classes = db.get_classes_for_subject(subj['id'])
                                    if linked_classes:
                                        all_classes = db.get_classes()
                                        for c in all_classes:
                                            if c['id'] in linked_classes:
                                                class_name = c['name']
                                                break

                                    lessons_without_quiz.append({
                                        'Disciplina': subj['name'],
                                        'Turma': class_name,
                                        'Aula': lesson['title'],
                                        'ID': lesson['id']
                                    })

                        st.session_state.audit_results = {
                            'mode': 'no_quiz',
                            'lessons_without_quiz': lessons_without_quiz,
                            'total_checked': total_lessons_checked
                        }
                        st.rerun()

                if st.session_state.audit_results and st.session_state.audit_results.get('mode') == 'no_quiz':
                    st.divider()
                    results = st.session_state.audit_results
                    lessons_no_quiz = results['lessons_without_quiz']
                    total = results['total_checked']

                    if not lessons_no_quiz:
                        st.success(f"Todas as {total} aulas analisadas possuem quiz!")
                    else:
                        st.warning(f"{len(lessons_no_quiz)} aula(s) de {total} sem quiz ({len(lessons_no_quiz)/total*100:.0f}%)")

                        # Salva como session_state para uso posterior
                        st.session_state.lessons_no_quiz_df = lessons_no_quiz

                        df_no_quiz = pd.DataFrame(lessons_no_quiz)
                        st.dataframe(df_no_quiz[['Disciplina', 'Turma', 'Aula']], hide_index=True, width="stretch")

                        csv = df_no_quiz.to_csv(index=False).encode('utf-8')
                        st.download_button("Exportar Lista (CSV)", data=csv, file_name="aulas_sem_quiz.csv", mime="text/csv")

                st.stop()

            # ====================================================================
            # MODO: QUESTOES DE QUIZZES / AVALIACOES
            # ====================================================================
            audit_type = 'quiz' if 'Quizzes' in audit_mode else 'assessment'

            if st.button("Iniciar Analise de Questoes", key="audit_start_btn"):
                with st.spinner("Analisando o banco de questoes..."):
                    if audit_type == 'quiz':
                        if subject_id_aud:
                            all_questions = db.get_all_quiz_questions_for_subject(subject_id_aud, assessment_type=None)
                            quizzes_for_subj = db.get_quizzes_for_subject(subject_id_aud)
                            context_map = {q['id']: q['title'] for q in quizzes_for_subj}
                        else:
                            all_questions = db.get_all_quiz_questions()
                            context_map = {}
                    else:
                        if subject_id_aud:
                            assessments = db.get_assessments_by_subject(subject_id_aud)
                            context_map = {a['id']: a['title'] for a in assessments}
                            all_questions = []
                            for a in assessments:
                                all_questions.extend(db.get_assessment_questions(a['id']))
                        else:
                            all_questions = db.get_all_assessment_questions()
                            assessments = db.get_all_assessments()
                            context_map = {a['id']: a['title'] for a in assessments}

                    issues = []
                    evaluated_count = len(all_questions) if all_questions else 0

                    for q in all_questions:
                        q_issues = []
                        # 1. Verifica opções duplicadas
                        # Protege contra q['options'] nulo (caso subjetiva)
                        opts = q.get('options')
                        if opts and isinstance(opts, list) and len(opts) != len(set(opts)):
                            q_issues.append("Opções duplicadas encontradas.")

                        # 2. Verifica caracteres suspeitos nas opções
                        suspicious_pattern = r'\[x\]|\(x\)|\*$'
                        if opts and isinstance(opts, list):
                            for opt in opts:
                                if opt.strip() in ['*', '**']:
                                    continue
                                if re.search(suspicious_pattern, opt, re.IGNORECASE):
                                    q_issues.append(f"Caracteres suspeitos (ex: '[x]') na opção: '{opt}'.")
                                    break 

                        # 3. Verifica iframe/embed com erro (about:blank)
                        q_text = q.get('question_text', '')
                        if 'about:blank' in q_text:
                            q_issues.append("O texto da questão contém um erro de embed/PDF (about:blank).")
                        if opts and isinstance(opts, list):
                            for opt in opts:
                                if 'about:blank' in opt:
                                    q_issues.append("Uma das opções contém um erro de embed/PDF (about:blank).")

                        # 4. Verifica opções genéricas/vazias (ex: "Opção A")
                        if opts and isinstance(opts, list) and len(opts) > 1:
                            # Verifica se todas as opções correspondem ao padrão "Opção [Letra]"
                            is_generic = all(re.match(r'^\s*Opção\s+[A-Z]\s*$', opt, re.IGNORECASE) for opt in opts)
                            if is_generic:
                                q_issues.append("Opções parecem ser genéricas (ex: 'Opção A', 'Opção B') e podem indicar um erro de importação.")
                        
                        # 5. Verifica se a opção contém a resposta (ex: "B - Correta")
                        answer_pattern = r'^\s*[A-E][\s\W]*\b(correta|certa|resposta|gabarito)\b'
                        if opts and isinstance(opts, list):
                            for opt in opts:
                                if re.search(answer_pattern, opt, re.IGNORECASE):
                                    q_issues.append(f"Opção parece conter a resposta ou gabarito: '{opt[:50]}...'.")
                                    break
                        
                        # 6. Verifica se a questão tem menos de 4 alternativas (padrão)
                        # Aplica-se apenas a questões objetivas que possuem opções
                        if q.get('question_type') not in ['subjective', 'code_web'] and opts and isinstance(opts, list) and len(opts) < 4:
                            q_issues.append(f"Número de alternativas inferior ao padrão. Encontradas: {len(opts)}/4.")


                        if q_issues:
                            issues.append({"question": q, "problems": q_issues})

                    st.session_state.audit_results = {
                        "issues": issues,
                        "evaluated_count": evaluated_count,
                        "quiz_map": context_map,
                        "audit_type": audit_type
                    }
                    st.rerun()

            if st.session_state.audit_results is not None:
                res_dict = st.session_state.audit_results

                # Pula exibicao se ja for modo no_quiz (tratado acima)
                if res_dict.get('mode') == 'no_quiz':
                    pass
                else:
                    st.divider()

                    # Suporte para cache antigo ou o novo formato
                    if isinstance(res_dict, list):
                        results = res_dict
                        evaluated = len(results)
                        context_map = {}
                        saved_audit_type = 'quiz'
                    else:
                        results = res_dict.get("issues", [])
                        evaluated = res_dict.get("evaluated_count", 0)
                        context_map = res_dict.get("quiz_map", {})
                        saved_audit_type = res_dict.get("audit_type", "quiz")

                    st.markdown(f"### Analise Concluida: {len(results)} problemas encontrados em {evaluated} questoes avaliadas.")

                    if not results:
                        st.success("Nenhum problema encontrado nas questoes selecionadas!")
                    else:
                        prefix = "Quiz:" if saved_audit_type == "quiz" else "Avaliacao:"
                        foreign_id_key = "quiz_id" if saved_audit_type == "quiz" else "assessment_id"

                        for item in results:
                            q = item['question']
                            context_name = context_map.get(q.get(foreign_id_key), f"ID {q.get(foreign_id_key)}")
                            with st.expander(f"[{prefix} {context_name}] Questao {q['id']}: {q.get('question_text', '')[:80]}"):
                                st.error("Problemas Identificados:")
                                for prob in item['problems']:
                                    st.write(f"- {prob}")

                                curr_opts = q.get('options', [])
                                st.markdown("**Opcoes Atuais:**")
                                st.json(curr_opts)

                                if curr_opts and isinstance(curr_opts, list):
                                    st.markdown("---")
                                    st.markdown("**Sugerir Correcao:**")

                                    cleaned_options = [re.sub(r'\s*\[x\]|\s*\(x\)', '', opt).strip() for opt in curr_opts]
                                    unique_cleaned_options = list(dict.fromkeys(cleaned_options))

                                    st.info("A sugestao abaixo remove caracteres como '[x]' e opcoes duplicadas. Verifique se a opcao correta permanece valida.")

                                    new_options_str = st.text_area("Opcoes Corrigidas (separadas por virgula)",
                                                                   value=", ".join(unique_cleaned_options),
                                                                   key=f"audit_new_opts_{saved_audit_type}_{q['id']}")

                                    if st.button("Salvar Correcao", key=f"audit_save_btn_{saved_audit_type}_{q['id']}"):
                                        final_options = [opt.strip() for opt in new_options_str.split(',') if opt.strip()]

                                        if saved_audit_type == 'quiz':
                                            _, err = db.update_quiz_question_options(q['id'], final_options)
                                        else:
                                            _, err = db.update_assessment_question_options(q['id'], final_options)

                                        if err: st.error(f"Erro ao salvar: {err}")
                                        else: st.success("Opcoes da questao atualizadas! Re-analise para confirmar.")

    elif selected_tab == "Gabaritos":
            st.subheader("🔑 Revisor de Gabaritos")
            st.info("Utilize esta aba para deslizar rapidamente pelas questões e revisar/corrigir se o Gabarito (bolinha preenchida) está correto.")

            # Seletores básicos
            classes = db.get_classes()
            if not classes:
                st.warning("Nenhuma turma cadastrada.")
            else:
                class_options = {c['name']: c['id'] for c in classes}
                if 'rev_sel_class' not in st.session_state: st.session_state.rev_sel_class = list(class_options.keys())[0]
                sel_class = st.selectbox("Selecione a Turma:", list(class_options.keys()), key="reviewer_class_sel", index=list(class_options.keys()).index(st.session_state.rev_sel_class) if st.session_state.rev_sel_class in class_options else 0)
                st.session_state.rev_sel_class = sel_class

                subjects = db.get_subjects_for_class(int(class_options[sel_class]))
                if not subjects:
                    st.warning("Nenhuma disciplina vinculada.")
                else:
                    subject_options = {s['name']: s['id'] for s in subjects if s.get('is_active', True)}
                    if 'rev_sel_subject' not in st.session_state: st.session_state.rev_sel_subject = list(subject_options.keys())[0]
                    sel_subject = st.selectbox("Selecione a Disciplina:", list(subject_options.keys()), key="reviewer_subj_sel", index=list(subject_options.keys()).index(st.session_state.rev_sel_subject) if st.session_state.rev_sel_subject in subject_options else 0)
                    st.session_state.rev_sel_subject = sel_subject

                    subject_id = int(subject_options[sel_subject])

                    review_type = st.radio("Qual banco revisar?", ["Banco Mestre (Quizzes)", "Provas Geradas (Avaliações)"], horizontal=True, key="reviewer_type_radio")
                    
                    if st.button("🚀 Carregar Questões para Revisão", width="stretch"):
                        if review_type == "Banco Mestre (Quizzes)":
                            questions = db.get_all_quiz_questions_for_subject(subject_id)
                            st.session_state.rev_questions = questions
                            st.session_state.rev_type = "quiz"
                            st.rerun()
                        else:
                            assessments = db.get_assessments_by_subject(subject_id)
                            ass_ids = [a['id'] for a in assessments]
                            all_ass_q = db.get_all_assessment_questions()
                            questions = [q for q in all_ass_q if q['assessment_id'] in ass_ids]
                            st.session_state.rev_questions = questions
                            st.session_state.rev_type = "assessment"
                            st.rerun()
                            
            if 'rev_questions' in st.session_state and st.session_state.rev_questions:
                st.divider()
                st.markdown(f"**Total de Questões Carregadas:** {len(st.session_state.rev_questions)}")
                
                # --- Funcionalidade de Exportação de Gabarito ---
                export_data = []
                for idx, q in enumerate(st.session_state.rev_questions):
                    opts = q.get('options', [])
                    c_idx = q.get('correct_option_index', 0)
                    # Fallback para caso o índice esteja fora do range
                    correct_text = opts[c_idx] if 0 <= c_idx < len(opts) else "N/A"
                    correct_letter = chr(65 + c_idx) if 0 <= c_idx < len(opts) else "?"
                    
                    export_data.append({
                        "Nº": idx + 1,
                        "ID": q['id'],
                        "Enunciado": q['question_text'],
                        "Letra": correct_letter,
                        "Resposta Correta": correct_text
                    })
                
                df_export = pd.DataFrame(export_data)

                col_exp1, col_exp2 = st.columns(2)
                with col_exp1:
                    st.download_button(
                        label="📥 Exportar Gabarito (CSV)",
                        data=df_export.to_csv(index=False).encode('utf-8-sig'),
                        file_name=f"gabarito_{sel_subject.replace(' ', '_')}_{st.session_state.rev_type}.csv",
                        mime="text/csv",
                        width="stretch"
                    )
                do_print_key = False
                with col_exp2:
                    if st.button("🖨️ PDF para Impressão", width="stretch", key="reviewer_print_btn"):
                        do_print_key = True

                if do_print_key:
                    school_info = db.get_school()
                    school_name = school_info['name'] if school_info else "Escola Técnica"
                    html_print = generate_printable_answer_key_html(school_name, sel_subject, st.session_state.rev_type.upper(), export_data)
                    components.html(html_print, height=600, scrolling=True)
                    st.stop()
                
                for i, q in enumerate(st.session_state.rev_questions):
                    q_id = q['id']
                    c_txt, c_action = st.columns([0.8, 0.2])
                    
                    with c_txt:
                        # Identificador de Quiz/Avaliação se possível
                        if st.session_state.rev_type == "quiz":
                            ctx_label = f"[Quiz {q.get('quiz_id')}] "
                        else:
                            ctx_label = f"[Avaliação {q.get('assessment_id')}] "
                            
                        st.markdown(f"**{i+1}.** {ctx_label} {q['question_text']}")
                        current_idx = q.get('correct_option_index', 0)
                        opts = q.get('options', [])
                        
                        # Fallback se current_idx estiver out of bounds
                        if current_idx >= len(opts): current_idx = 0
                        
                        # st.radio precisa do index
                        new_idx = st.radio(
                            f"Opções da Questão {q_id}:", 
                            opts, 
                            index=current_idx,
                            key=f"rev_rad_{st.session_state.rev_type}_{q_id}",
                            label_visibility="collapsed"
                        )
                        
                    with c_action:
                        real_new_idx = opts.index(new_idx) if new_idx in opts else current_idx
                        if real_new_idx != current_idx:
                            st.warning("⚠️ Alterado (Não salvo)")
                            
                        if st.button("💾 Atualizar Gabarito", key=f"reviewer_save_btn_{st.session_state.rev_type}_{q_id}"):
                            if st.session_state.rev_type == "quiz":
                                _, err = db.update_quiz_question_correct_index(q_id, real_new_idx)
                            else:
                                _, err = db.update_assessment_question_correct_index(q_id, real_new_idx)
                                
                            if err: 
                                st.error(err)
                            else: 
                                # Atualiza cache local
                                q['correct_option_index'] = real_new_idx
                                st.rerun()

                    st.markdown("---")

    elif selected_tab == "Simulador":
            st.subheader("🤖 Simulador de Atividades de Aluno")
            st.info("Esta ferramenta preenche o histórico de um aluno com as aulas e quizzes (de todas as disciplinas ou de uma escolhida) para fins de teste. A ação de 'Zerar' apaga permanentemente o histórico e as provas realizadas pelo aluno.")

            users = db.get_all_users()
            students = {u['username']: u['name'] for u in users if u['role'] == 'student'}

            if not students:
                st.warning("Nenhum aluno cadastrado para simular.")
            else:
                selected_student_username = st.selectbox(
                    "Selecione o Aluno (por login/RA) para gerenciar:", 
                    options=list(students.keys()),
                    format_func=lambda username: f"{students[username]} ({username})",
                    key="sim_student_select"
                )

                if selected_student_username:
                    enrollment_sim = db.get_user_enrollment(selected_student_username)
                    subjects_sim = (db.get_subjects_for_class(enrollment_sim['class_id'])
                                    if enrollment_sim else [])
                    subjects_sim = [s for s in subjects_sim if s.get('is_active', True)]
                    if not subjects_sim:
                        subjects_sim = db.get_subjects() or []
                    opcoes_disc = {"Todas as disciplinas": None}
                    opcoes_disc.update({s['name']: s['id'] for s in subjects_sim})
                    selected_subject_name_sim = st.selectbox(
                        "Disciplina (simulação):",
                        options=list(opcoes_disc.keys()),
                        key="sim_subject_select",
                    )
                    selected_subject_id_sim = opcoes_disc[selected_subject_name_sim]

                    st.markdown("---")
                    st.markdown(f"#### Progresso Atual de **{students[selected_student_username]}**")

                    progress = db.get_user_progress_stats(selected_student_username)
                    col1, col2, col3 = st.columns(3)
                    col1.metric("Aulas Vistas", progress.get('lessons', 0))
                    col2.metric("Quizzes Feitos", progress.get('quizzes', 0))
                    col3.metric("Posts no Fórum", progress.get('forum', 0))

                    st.markdown("---")

                    col_sim, col_reset = st.columns(2)

                    with col_sim:
                        alvo_txt = ("Todas as disciplinas" if selected_subject_id_sim is None
                                    else selected_subject_name_sim)
                        st.markdown(f"#### ✅ Simular Conclusão — {alvo_txt}")
                        if st.button("🚀 Simular Atividades", width="stretch", key="sim_run_btn"):
                            with st.spinner("Simulando..."):
                                _, err = db.simulate_student_activities(
                                    selected_student_username,
                                    subject_id=selected_subject_id_sim)
                                if err: st.error(f"Erro na simulação: {err}")
                                else: st.rerun()

                    with col_reset:
                        st.markdown("#### ⚠️ Zerar Dados do Aluno")
                        st.warning("Apaga histórico e provas. Use para liberar o RA para um aluno real.")

                        confirm_reset = st.checkbox(f"Confirmo que desejo zerar todos os dados de {students[selected_student_username]}", key="sim_confirm_reset")

                        if st.button("🗑️ Zerar Dados Agora", disabled=not confirm_reset, key="sim_reset_btn"):
                            with st.spinner("Apagando dados..."):
                                _, err = db.reset_student_data(selected_student_username)
                                if err: st.error(f"Erro ao zerar dados: {err}")
                                else: st.rerun()

    elif selected_tab == "Relatórios":
            st.subheader("📊 Relatórios de Atividades")
            st.markdown("Visualize as ações recentes dos usuários na plataforma.")

            # Filtros
            users = db.get_all_users()
            user_options = ["Todos"] + [u['username'] for u in users]
            selected_user_filter = st.selectbox("Filtrar por Usuário", user_options, key="reports_user_filter")

            # Busca dados
            if selected_user_filter != "Todos":
                history_data = db.get_user_history(selected_user_filter)
            else:
                history_data = db.get_all_history(limit=500)

            if history_data:
                # Exibe tabela
                st.dataframe(history_data, width="stretch", column_config={
                    "username": "Usuário",
                    "activity": "Ação Realizada",
                    "timestamp": "Data/Hora"
                })

                # Botão de Exportação
                df = pd.DataFrame(history_data)
                csv = df.to_csv(index=False).encode('utf-8')
                st.download_button("📥 Baixar Relatório Completo (CSV)", data=csv, file_name="relatorio_atividades.csv", mime="text/csv", key="reports_download_btn")
            else:
                st.info("Nenhuma atividade registrada com os filtros atuais.")

    elif selected_tab == "IA":
            st.subheader("✨ Geração de Conteúdo com IA")
            st.info("Funcionalidade movida para a página 'Gerador' no menu principal.")