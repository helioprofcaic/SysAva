import warnings
import streamlit as st
from services import database as db
import os
import re
import sys
import subprocess
import base64
import importlib.util

try:
    import sysava_paths as SP
except Exception:
    SP = None

# Tenta importar o visualizador de PDF, se não existir, a funcionalidade ficará desabilitada.
try:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        from streamlit_pdf_viewer import pdf_viewer
    PDF_VIEWER_AVAILABLE = True
except ImportError:
    PDF_VIEWER_AVAILABLE = False

def find_local_pdfs():
    """Encontra todos os arquivos PDF nos diretórios de dados."""
    pdf_files = {}
    search_paths = [os.path.join("data", "repo", "ebooks"), os.path.join("data", "Turmas")]
    
    for path in search_paths:
        if os.path.exists(path):
            for root, _, files in os.walk(path):
                for file in files:
                    if file.lower().endswith(".pdf"):
                        # Usa o caminho relativo como chave para evitar nomes duplicados
                        relative_path = os.path.relpath(os.path.join(root, file), "data")
                        pdf_files[relative_path] = os.path.join(root, file)
    return pdf_files



def _entrada_plugin(pid, arquivo, legados=None):
    try:
        if SP is not None:
            p = SP.entrada_plugin(pid, arquivo, legados)
            if p is not None:
                return str(p)
    except Exception:
        pass
    for leg in legados or []:
        try:
            if os.path.exists(str(leg)):
                return str(leg)
        except Exception:
            pass
    return None

def render_plugin_integrated(plugin_path):
    """
    Importa e executa um plugin dentro do contexto atual do Streamlit.
    Garante recarregamento fresco do arquivo em disco.
    """
    try:
        module_name = os.path.basename(plugin_path).replace(".py", "")
        sys.modules.pop(module_name, None)
        spec = importlib.util.spec_from_file_location(module_name, plugin_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        
        # Procura por pontos de entrada conhecidos no plugin
        if hasattr(module, "show_planos_plugin"):
            module.show_planos_plugin()
        elif hasattr(module, "show_agenda"):
            module.show_agenda()
        elif hasattr(module, "show_class_registry"):
            module.show_class_registry()
        elif hasattr(module, "show_student_scores"):
            module.show_student_scores()
        elif hasattr(module, "show_attendance_plugin"):
            module.show_attendance_plugin()
        elif hasattr(module, "show_daily_activities"):
            module.show_daily_activities()
        elif hasattr(module, "show_lab_monitor"):
            module.show_lab_monitor()
        elif hasattr(module, "show_grade_semanal"):
            module.show_grade_semanal()
        elif hasattr(module, "show_page"):
            module.show_page()
        elif hasattr(module, "render"):
            module.render()
        elif hasattr(module, "main"):
            module.main()
    except Exception as e:
        st.error(f"Erro ao integrar plugin: {e}")

def show_page():
    st.header("🧩 Extensões e Plugins")

    # Verificação de permissão
    if st.session_state.get('role') not in ['admin', 'teacher']:
        st.error("Acesso negado. Esta área é restrita a professores e administradores.")
        return

    st.markdown("""
    Esta seção permite executar funcionalidades nativas e scripts Python externos para estender as capacidades do SysAva.
    """)

    # Substituímos st.tabs por um seletor de rádio horizontal para controle de execução.
    # O Streamlit avalia o conteúdo de todas as abas no st.tabs, o que causava a poluição do sidebar.
    # Com o if/elif, apenas o código (e o sidebar) do plugin selecionado é processado.
    menu_options = ["Nativos", "Externos", "Planos", "Monitor", "Agenda", "Registro", "Atividades", "Notas", "Frequência", "Grade", "Drive"]
    icons = {
        "Nativos": "🔌", 
        "Externos": "📂", 
        "Planos": "📄",
        "Agenda": "📅", 
        "Registro": "📋",
        "Atividades": "🎯",
        "Notas": "📊", 
        "Frequência": "📝",
        "Grade": "🗓️",
        "Monitor": "🖥️",
        "Drive": "☁️"
    }
    
    selected_tab = st.radio(
        "Menu de Plugins",
        options=menu_options,
        format_func=lambda x: f"{icons[x]} {x}",
        horizontal=True,
        label_visibility="collapsed"
    )
    st.divider()

    # --- Aba de Plugins Nativos ---
    if selected_tab == "Nativos":
        with st.expander("🎓 Gerador de Certificados (Exemplo)"):
            st.info("Exemplo de integração de um componente para gerar certificados de conclusão.")

            # Lógica para selecionar aluno e curso para gerar certificado
            classes_cert = db.get_classes()
            if not classes_cert:
                st.warning("Nenhuma turma cadastrada para emitir certificados.")
            else:
                class_options_cert = {c['name']: c['id'] for c in classes_cert}
                selected_class_name_cert = st.selectbox("Selecione a Turma para emitir certificados", options=["-- Selecione --"] + list(class_options_cert.keys()), key="cert_class")

                if selected_class_name_cert != "-- Selecione --":
                    class_id_cert = class_options_cert[selected_class_name_cert]
                    students_cert = db.get_students_by_class(class_id_cert)
                    student_options_cert = {s['name']: s['username'] for s in students_cert}
                    
                    selected_student_name_cert = st.selectbox("Selecione o Aluno", options=["-- Selecione --"] + list(student_options_cert.keys()), key="cert_student")

                    if selected_student_name_cert != "-- Selecione --":
                        st.success(f"Pronto para gerar o certificado para **{selected_student_name_cert}** da turma **{selected_class_name_cert}**.")
                        if st.button("📄 Gerar Certificado (Exemplo)"):
                            st.balloons()
                            st.success("Certificado gerado! (Esta é uma demonstração da funcionalidade).")
        
        st.divider()
        st.markdown("### 📚 Leitor de E-books (PDF)")

        if not PDF_VIEWER_AVAILABLE:
            st.error("O componente de visualização de PDF não está instalado. Execute `pip install streamlit-pdf-viewer` no seu terminal.")
        else:
            pdf_files_map = find_local_pdfs()
            if not pdf_files_map:
                st.warning("Nenhum arquivo PDF encontrado nas pastas `data/repo/ebooks` ou `data/Turmas`.")
            else:
                # Exibe os nomes dos arquivos de forma mais amigável
                display_names = sorted(list(pdf_files_map.keys()))
                selected_pdf_key = st.selectbox("Selecione um e-book para ler:", ["-- Selecione --"] + display_names)

                if selected_pdf_key != "-- Selecione --":
                    pdf_path = pdf_files_map[selected_pdf_key]
                    try:
                        with open(pdf_path, "rb") as f:
                            pdf_data = f.read()
                        pdf_viewer(pdf_data)
                    except Exception as e:
                        st.error(f"Não foi possível abrir o PDF: {e}")

    # --- Aba de Plugins Externos ---
    elif selected_tab == "Externos":
        st.markdown("### ?? Plugins instalados")
        st.caption("Os plugins ficam na pasta `plugins/` (fora de `data`) e são instalados pelo SysAva_Plugins_Setup.exe.")
        try:
            manifests = SP.manifests_plugins() if SP is not None else []
        except Exception:
            manifests = []
        if not manifests:
            st.info("Nenhum plugin com `manifest.json` encontrado na pasta `plugins/`.")
        else:
            st.success(f"{len(manifests)} plugin(s) instalado(s):")
            for man in manifests:
                with st.expander(f"**{man.get('nome') or man.get('id')}** — v{man.get('versao', '?')} ({man.get('aba') or '-'})"):
                    st.caption(man.get("descricao") or "Sem descrição.")
                    st.caption(f"Pasta: `{man.get('_dir')}` · entrada: `{man.get('entrypoint')}`")
                    if st.button("Executar no Terminal", key=f"run_{man.get('id')}"):
                        try:
                            from pathlib import Path as _P
                            alvo = str(_P(man.get('_dir') or '') / str(man.get('entrypoint') or ''))
                            result = subprocess.run([sys.executable, alvo], capture_output=True, text=True, encoding='utf-8')
                            st.code(result.stdout if result.stdout else "Executado sem saída.")
                        except Exception as exc:
                            st.error(str(exc))

    # --- Aba de Planos de Aula (TXT) ---
    elif selected_tab == "Planos":
        planos_path = _entrada_plugin("planos", "gerar_planos_txt.py",
            [os.path.join("data", "repo", "plugins", "gerar_planos_txt.py")])
        if planos_path:
            render_plugin_integrated(planos_path)
        else:
            st.info("Plugin de Planos de Aula não instalado (instale em `plugins/planos` pelo setup de plugins).")

    # --- Aba de Monitoramento de Laboratório ---
    elif selected_tab == "Monitor":
        monitor_path = _entrada_plugin("monitor_rede", "lab_monitor.py",
            [os.path.join("plugins", "monitor_rede", "lab_monitor.py"),
             os.path.join("data", "repo", "plugins", "monitor", "lab_monitor.py"),
             os.path.join("data", "repo", "plugins", "lab_monitor.py")])
        if monitor_path:
            render_plugin_integrated(monitor_path)
        else:
            st.info("Plugin Monitor Rede não instalado (instale em `plugins/monitor_rede` pelo setup de plugins).")

    # --- Aba de Agenda (Dedicada) ---
    elif selected_tab == "Agenda":
        agenda_path = _entrada_plugin("agenda", "agenda.py",
            [os.path.join("data", "repo", "plugins", "agenda.py")])
        if agenda_path:
            render_plugin_integrated(agenda_path)
        else:
            st.info("Plugin Agenda não instalado (instale em `plugins/agenda` pelo setup de plugins).")

    # --- Aba de Registro de Aula ---
    elif selected_tab == "Registro":
        registry_path = _entrada_plugin("registro", "class_registry.py",
            [os.path.join("data", "repo", "plugins", "class_registry.py")])
        if registry_path:
            render_plugin_integrated(registry_path)
        else:
            st.info("Plugin Registro de Aula não instalado (instale em `plugins/registro` pelo setup de plugins).")

    # --- Aba de Atividades Diárias ---
    elif selected_tab == "Atividades":
        activities_path = _entrada_plugin("atividades", "daily_activities.py",
            [os.path.join("data", "repo", "plugins", "daily_activities.py")])
        if activities_path:
            render_plugin_integrated(activities_path)
        else:
            st.info("Plugin Atividades não instalado (instale em `plugins/atividades` pelo setup de plugins).")

    # --- Aba de Gestão de Notas ---
    elif selected_tab == "Notas":
        scores_path = _entrada_plugin("notas", "student_scores.py",
            [os.path.join("data", "repo", "plugins", "student_scores.py")])
        if scores_path:
            render_plugin_integrated(scores_path)
        else:
            st.info("Plugin Gestão de Notas não instalado (instale em `plugins/notas` pelo setup de plugins).")

    # --- Aba de Frequência ---
    elif selected_tab == "Frequência":
        attendance_path = _entrada_plugin("frequencia", "student_attendance.py",
            [os.path.join("data", "repo", "plugins", "student_attendance.py")])
        if attendance_path:
            render_plugin_integrated(attendance_path)
        else:
            st.info("Plugin Frequência não instalado (instale em `plugins/frequencia` pelo setup de plugins).")

    # --- Aba de Grade Semanal ---
    elif selected_tab == "Grade":
        grade_path = _entrada_plugin("grade", "grade_semanal.py",
            [os.path.join("data", "repo", "plugins", "grade_semanal.py")])
        if grade_path:
            render_plugin_integrated(grade_path)
        else:
            st.info("Plugin Grade Semanal não instalado (instale em `plugins/grade` pelo setup de plugins).")

    # --- Aba do Google Drive (service account) ---
    elif selected_tab == "Drive":
        st.markdown("### ☁️ Google Drive (service account)")
        from services import drive_storage
        disponivel = drive_storage.credentials_available()
        with st.expander("⚙️ Configurar credenciais e pasta do Drive",
                         expanded=not disponivel):
            st.caption("Cole o JSON completo da service account (Google Cloud → IAM → Service Accounts → Chaves) "
                       "e o ID da pasta do Drive. Fica salvo localmente em `data/`.")
            with st.form("drive_config_form"):
                json_txt = st.text_area("JSON da service account", height=180,
                                        placeholder='{"type": "service_account", "client_email": ...}')
                folder_txt = st.text_input("ID da pasta do Drive",
                                           value=drive_storage.get_folder_id())
                if st.form_submit_button("💾 Salvar configuração", type="primary"):
                    salvos = []
                    try:
                        if json_txt.strip():
                            drive_storage.save_service_account_json(json_txt.strip())
                            salvos.append("credenciais")
                        if folder_txt.strip() and folder_txt.strip() != drive_storage.get_folder_id():
                            drive_storage.save_folder_id(folder_txt.strip())
                            salvos.append("pasta")
                        if salvos:
                            st.success("Configuração salva: " + ", ".join(salvos) + ".")
                            st.rerun()
                        else:
                            st.info("Nada para salvar (cole o JSON ou altere o ID da pasta).")
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Não foi possível salvar: {exc}")
        if not disponivel:
            st.error("Drive indisponível: credenciais da service account não configuradas. "
                     "Use o painel acima para colar o JSON e o ID da pasta.")
        else:
            info = drive_storage.load_service_account_info()
            st.caption(f"Bot: `{info.get('client_email')}` • Pasta: `{drive_storage.get_folder_id()}`")

            st.caption("O bot baixa arquivos normalmente. Para **criar** arquivos "
                       "novos no Meu Drive ele não tem cota — envie uma vez pelo Drive "
                       "web; atualizações de um arquivo existente podem funcionar.")

            c1, c2, c3 = st.columns(3)
            with c1:
                if st.button("🔄 Testar conexão", width="stretch", key="drive_test"):
                    try:
                        itens = drive_storage.list_files()
                        st.success(f"{len(itens)} item(ns) na raiz do Drive.")
                        st.dataframe(
                            [{"Nome": i["name"],
                              "Tipo": "pasta" if i["mimeType"] == "application/vnd.google-apps.folder" else i["mimeType"],
                              "Modificado": i.get("modifiedTime", "")} for i in itens],
                            width="stretch", hide_index=True)
                    except Exception as e:
                        st.error(f"Falha no teste: {e}")
            with c2:
                if st.button("⬇️ Baixar repo/plugins", width="stretch", key="drive_pull_repo"):
                    try:
                        with st.spinner("Baixando do Drive..."):
                            baixados = drive_storage.sync_repo_down()
                        st.success(f"{len(baixados)} arquivo(s) sincronizado(s) em `data/repo`.")
                    except Exception as e:
                        st.error(f"Falha ao baixar: {e}")
            with c3:
                if st.button("⬆️ Enviar banco local", width="stretch", key="drive_push_db"):
                    try:
                        with st.spinner("Enviando o SQLite..."):
                            res = drive_storage.sync_db_up()
                        st.success(f"Banco enviado: `{res.get('name')}` ({res.get('modifiedTime', '')}).")
                    except Exception as e:
                        st.warning(f"Não foi possível enviar: {e}")

            st.divider()
            st.markdown("#### Banco de dados")
            st.caption("O SQLite é baixado para `data/` e usado localmente; nunca é aberto direto do Drive.")
            conf_db = st.checkbox("Confirmo substituir o banco local pelo do Drive",
                                  key="drive_db_conf")
            if st.button("⬇️ Baixar banco do Drive", disabled=not conf_db, key="drive_pull_db"):
                try:
                    with st.spinner("Baixando o banco..."):
                        caminho = drive_storage.sync_db_down(force=True)
                    if caminho:
                        st.success(f"Banco atualizado em `{caminho}`.")
                    else:
                        st.warning("Não encontrei `escola_ativa.db` na pasta do Drive.")
                except Exception as e:
                    st.error(f"Falha ao baixar o banco: {e}")