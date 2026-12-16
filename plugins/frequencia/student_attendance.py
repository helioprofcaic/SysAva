"""
Plugin de Gerenciamento de Frequência (SysAva)

Este plugin permite registrar a presença diária dos alunos por turma,
salvando os dados em um arquivo JSON local.
"""

import streamlit as st
import json
import os
import sys
import unicodedata
import pandas as pd
from datetime import datetime

# --- Configurações de Caminho ---
try:
    import sysava_paths as _SP
    PLUGIN_DIR = str(_SP.LEGACY_PLUGINS_DIR)
    project_root = str(_SP.RUNTIME_DIR)
except Exception:
    PLUGIN_DIR = os.path.dirname(__file__)
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
ATTENDANCE_FILE = os.path.join(PLUGIN_DIR, "student_attendance.json")

try:
    import sysava_paths as _SP
    project_root = str(_SP.RUNTIME_DIR)
    PLUGIN_DIR = str(_SP.LEGACY_PLUGINS_DIR)
except Exception:
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
    PLUGIN_DIR = os.path.dirname(__file__)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
BACKUP_DIR = os.path.join(project_root, "data", "frequencia")
# Lista negra de faltosos (RAs/nomes) usada para iniciar a chamada como "Falta"
BLACKLIST_FILE = os.path.join(project_root, "data", "excecoes_alunos.json")

try:
    from services import database as db
except ImportError:
    db = None

def load_json(file_path):
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_json(file_path, data):
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        st.error(f"Erro ao salvar: {e}")

def _write_local_attendance(db_records):
    """Grava a chamada também na tabela `attendance` do banco local (escola_ativa.db).

    Terceira fonte de persistência: JSON + Supabase + banco local.
    A tabela local (restaurada do Supabase) não tem UNIQUE, então o upsert é
    manual: casa por (student_name, class_name, subject_id, date).
    """
    try:
        import sqlite3
        local_path = os.path.join(project_root, "data", "escola_ativa.db")
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        conn = sqlite3.connect(local_path, timeout=10)
        conn.execute("""CREATE TABLE IF NOT EXISTS attendance (
            id TEXT,
            student_name TEXT NOT NULL,
            student_number TEXT,
            is_present TEXT,
            class_name TEXT NOT NULL,
            subject_id TEXT,
            date TEXT NOT NULL,
            professor_name TEXT,
            created_at TEXT DEFAULT (datetime('now')))""")
        for r in db_records:
            sid = str(r["subject_id"]) if r["subject_id"] is not None else None
            existing = conn.execute(
                "SELECT id FROM attendance WHERE student_name=? AND class_name=? AND subject_id=? AND date=?",
                (r["student_name"], r["class_name"], sid, r["date"]),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE attendance SET is_present=? WHERE id=?",
                    (1 if r["is_present"] else 0, existing[0]),
                )
            else:
                conn.execute(
                    "INSERT INTO attendance (student_name, student_number, is_present, class_name, subject_id, date, professor_name) VALUES (?,?,?,?,?,?,?)",
                    (r["student_name"], str(r["student_number"]), 1 if r["is_present"] else 0,
                     r["class_name"], sid, r["date"], r.get("professor_name", "Professor")),
                )
        conn.commit()
        conn.close()
        return len(db_records)
    except Exception as e:
        st.warning(f"Não foi possível gravar a chamada no banco local (escola_ativa.db): {e}")
        return 0

def _normalize_name(name):
    """Remove acentos e caixa para comparar nomes de forma resiliente."""
    n = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode('ascii')
    return n.strip().upper()

def load_blacklist():
    """Lê a lista negra de faltosos (RAs e nomes) do arquivo local."""
    data = load_json(BLACKLIST_FILE)
    ras = {str(x).strip() for x in data.get("blacklist", []) if str(x).strip()}
    names = {_normalize_name(x) for x in data.get("blacklist_names", []) if str(x).strip()}
    return ras, names

def load_frequency_flags():
    """Flags de frequência do banco (IS-040). {} se indisponível."""
    if db is None or not hasattr(db, "get_frequency_flags"):
        return {}
    try:
        return db.get_frequency_flags() or {}
    except Exception:
        return {}

def _previsao_frequencia(class_name, subject_id):
    """Previsão de semanas/dias para cumprir a carga usando a grade técnica
    (slots 'Disc.Tec.' da turma). Retorna dict ou None se não houver grade."""
    import math
    import sqlite3
    try:
        conn = sqlite3.connect(os.path.join(project_root, "data", "escola_ativa.db"), timeout=5)
        try:
            load = 40
            r = conn.execute(
                "SELECT carga_horaria, max_hours FROM subjects WHERE id = ?",
                (str(subject_id),),
            ).fetchone()
            if r:
                for v in r:
                    try:
                        if v:
                            load = int(v)
                            break
                    except Exception:
                        pass
            rows = conn.execute(
                "SELECT day_of_week, COUNT(*) FROM weekly_schedule "
                "WHERE class_name = ? "
                "AND REPLACE(REPLACE(UPPER(subject_name), ' ', ''), '.', '') = 'DISCTEC' "
                "GROUP BY day_of_week",
                (class_name,),
            ).fetchall()
        finally:
            conn.close()
    except Exception:
        return None

    per = {str(d): int(n) for d, n in rows}
    weekly = sum(per.values())
    if weekly <= 0:
        return None
    ndays = len([d for d, n in per.items() if n > 0])
    weeks = math.ceil(load / weekly)
    ordem = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]
    grade = "/".join(str(per[d]) for d in ordem if per.get(d))
    per_label = " · ".join(f"{d[:3]} {per[d]}" for d in ordem if per.get(d))
    return {
        "load": load,
        "per": per,
        "weekly": weekly,
        "ndays": ndays,
        "weeks": weeks,
        "class_days": weeks * ndays,
        "grade": grade,
        "per_label": per_label,
    }


def show_attendance_plugin():
    st.title("📅 Diário de Frequência")

    if db is None:
        st.error("Serviço de banco de dados não disponível.")
        return

    # 1. Seleção de Turma e Data na Sidebar
    with st.sidebar:
        st.header("Configurações")
        classes = db.get_classes()
        class_options = {c['name']: c['id'] for c in classes}
        class_display = {c['name']: f"{c['name']} ({c.get('official_name', 'S/N')})" for c in classes}
        
        selected_class_name = st.selectbox(
            "Selecione a Turma", 
            ["-- Selecione --"] + list(class_options.keys()),
            format_func=lambda x: class_display.get(x, x)
        )

        selected_subject_id = None
        selected_subject_name = ""

        if selected_class_name != "-- Selecione --":
            class_id = class_options[selected_class_name]
            subjects = db.get_subjects_for_class(class_id)
            subjects = [s for s in subjects if s.get('is_active', True)]
            subject_options = {}
            for s in subjects:
                s_name = s['name'].strip()
                if s_name not in subject_options:
                    subject_options[s_name] = s['id']
            selected_subject_name = st.selectbox("Selecione a Disciplina", list(subject_options.keys()))
            selected_subject_id = subject_options.get(selected_subject_name)

        selected_date = st.date_input("Data da Aula", datetime.now())
        date_key = selected_date.isoformat()

    if selected_class_name == "-- Selecione --":
        st.info("Selecione uma turma na barra lateral para iniciar a chamada.")
        return

    if not selected_subject_name:
        st.info("Selecione uma disciplina para registrar a frequência.")
        return

    subject_key = str(selected_subject_id)
    class_id = class_options[selected_class_name]
    students = db.get_students_by_class(class_id)
    students_todos = students
    students = [
        student for student in students
        if str(student.get('is_portal', True)).strip().lower() not in {'false', '0', 'nao', 'não', 'no'}
    ]
    excluidos = [
        s['name'] for s in students_todos
        if s not in students
    ]
    
    if not students:
        st.warning(f"Nenhum aluno encontrado na turma {selected_class_name}.")
        return

    # Previsão de fechamento da carga usando a grade técnica (2/5/1 = 8/semana)
    prev = _previsao_frequencia(selected_class_name, selected_subject_id)
    if prev:
        st.markdown("#### 📈 Previsão de Frequência (disciplinas técnicas)")
        pc1, pc2, pc3 = st.columns(3)
        pc1.metric(
            "Grade semanal",
            f"{prev['weekly']} aulas",
            help=f"Pesos por dia (grade vigente): {prev['per_label']}",
        )
        pc2.metric(
            "Previsão p/ carga",
            f"{prev['weeks']} semanas",
            help=f"{prev['load']} aulas ÷ {prev['weekly']} por semana",
        )
        pc3.metric(
            "Dias com aula",
            f"{prev['class_days']}",
            help=f"{prev['ndays']} dias com aula por semana",
        )
        st.caption(
            f"Cálculo: **{prev['load']} aulas ÷ {prev['weekly']} por semana = "
            f"{prev['weeks']} semanas** (grade {prev['grade']} = {prev['weekly']}/semana; "
            f"{prev['per_label']}). "
            f"4 semanas = 20 dias úteis, mas só **{4 * prev['ndays']} dias com aula** "
            f"({4 * prev['weekly']} aulas)."
        )
        st.caption(
            "⚠️ Pesos calculados da **grade semanal vigente** (`weekly_schedule`), não fixos. "
            "Se houver novo professor/remanejamento de horário ou dia, este cálculo se atualiza "
            "automaticamente e os planos futuros devem ser regerados."
        )

    # Ordenar alunos por nome para definir o número na lista (Nº)
    students = sorted(students, key=lambda x: x['name'])

    # Status de frequência: banco (fonte de verdade, IS-040) com fallback ao JSON.
    blacklist_ras, blacklist_names = load_blacklist()
    freq_flags = load_frequency_flags()

    def status_inicio(student):
        """'normal' | 'falta' | 'inativo' para este aluno."""
        username = str(student.get('username', '')).strip()
        ra = str(student.get('ra', '') or username).strip()
        flag = freq_flags.get(username) or freq_flags.get(ra)
        if flag:
            return flag.get('frequencia_status') or 'normal'
        # Banco indisponível: cai para o espelho local (JSON).
        if (username in blacklist_ras or ra in blacklist_ras
                or _normalize_name(student.get('name')) in blacklist_names):
            return 'falta'
        return 'normal'

    def is_blacklisted(student):
        return status_inicio(student) == 'falta'


    # 2. Carregar Dados de Frequência
    attendance_data = load_json(ATTENDANCE_FILE)
    class_key = str(class_id)

    # Mapeamento auxiliar para converter Nome em Username (necessário para banco e backups)
    name_to_user = {s['name']: s['username'] for s in students}

    # --- Sincronização Cloud: Carregar do Banco de Dados ---
    if db and hasattr(db, 'supabase'):
        try:
            # Busca registros existentes para esta turma e disciplina no banco
            res = db.supabase.table("attendance")\
                .select("*")\
                .eq("class_name", selected_class_name)\
                .eq("subject_name", selected_subject_name)\
                .execute()
            if res.data:
                if class_key not in attendance_data: attendance_data[class_key] = {}
                if subject_key not in attendance_data[class_key]: attendance_data[class_key][subject_key] = {}
                
                for rec in res.data:
                    dt = rec['date']
                    u_name = name_to_user.get(rec['student_name'])
                    if u_name:
                        if dt not in attendance_data[class_key][subject_key]: attendance_data[class_key][subject_key][dt] = {}
                        attendance_data[class_key][subject_key][dt][u_name] = "Presente" if rec['is_present'] else "Falta"
        except Exception:
            pass # Falha silenciosa: se o banco falhar, usa o cache local/backups

    # Procurar outras datas anteriores em backups json na pasta data/frequencia
    if os.path.exists(BACKUP_DIR):
        for file in os.listdir(BACKUP_DIR):
            if file.endswith(".json"):
                backup_json = load_json(os.path.join(BACKUP_DIR, file))
                
                # Caso 1: Formato Legado (Lista)
                if isinstance(backup_json, list):
                    for entry in backup_json:
                        # Filtra pela turma selecionada no backup
                        if entry.get("Turma") == selected_class_name:
                            d_k = entry.get("Data")
                            u_name = name_to_user.get(entry.get("Nome do Aluno"))
                            
                            if u_name and d_k:
                                if class_key not in attendance_data: attendance_data[class_key] = {}
                                if subject_key not in attendance_data[class_key]: attendance_data[class_key][subject_key] = {}
                                if d_k not in attendance_data[class_key][subject_key]: attendance_data[class_key][subject_key][d_k] = {}
                                # Prioriza o dado do arquivo principal se já existir
                                if u_name not in attendance_data[class_key][subject_key][d_k]:
                                    status = "Presente" if entry.get("Presença") else "Falta"
                                    attendance_data[class_key][subject_key][d_k][u_name] = status
                
                # Caso 2: Formato Novo (Dicionário)
                elif isinstance(backup_json, dict):
                    for c_k, dates in backup_json.items():
                        if c_k not in attendance_data: attendance_data[c_k] = {}
                        attendance_data[c_k].update(dates)

    if class_key not in attendance_data:
        attendance_data[class_key] = {}
    if subject_key not in attendance_data[class_key]:
        attendance_data[class_key][subject_key] = {}
    if date_key not in attendance_data[class_key][subject_key]:
        attendance_data[class_key][subject_key][date_key] = {}

    day_attendance = attendance_data[class_key][subject_key][date_key]

    st.subheader(f"Lista de Presença: {selected_class_name} - {selected_subject_name}")
    st.caption(f"Registro para o dia {selected_date.strftime('%d/%m/%Y')}")
    if excluidos:
        st.caption(
            f"🚫 **{len(excluidos)} aluno(s) inativo(s) fora desta lista** "
            f"(is_portal = false): {', '.join(excluidos)}"
        )

    # 3. Interface da Chamada (Tabela Condensada)
    # Preparamos um DataFrame para o editor
    df_attendance = pd.DataFrame([
        {
            "Nº": i + 1,
            "Username": s['username'], 
            "Nome": s['name'], 
            "Status": day_attendance.get(
                s['username'],
                "Falta" if is_blacklisted(s) else "Presente"
            )
        }
        for i, s in enumerate(students)
    ])

    # Aviso dos alunos que iniciam a chamada como Falta (lista negra / inativos)
    bl_in_class = [s for s in students if is_blacklisted(s)]
    if bl_in_class:
        nomes = ", ".join(s['name'] for s in bl_in_class)
        st.caption(f"⚠️ **Iniciam como Falta** ({len(bl_in_class)}): {nomes}")

    # O data_editor permite editar o status como um dropdown em uma tabela compacta
    edited_df = st.data_editor(
        df_attendance,
        column_config={
            "Nº": st.column_config.NumberColumn("Nº", disabled=True, width="small"),
            "Username": None, # Oculta a coluna de ID técnico
            "Nome": st.column_config.TextColumn("Estudante", disabled=True, width="large"),
            "Status": st.column_config.SelectboxColumn(
                "Presença",
                options=["Presente", "Falta", "Atraso"],
                required=True,
                width="medium"
            )
        },
        hide_index=True,
        use_container_width=True,
        key=f"editor_{class_key}_{date_key}"
    )

    new_entries = {row['Username']: row['Status'] for _, row in edited_df.iterrows()}

    if st.button("💾 Salvar Chamada do Dia", use_container_width=True, type="primary"):
        attendance_data[class_key][subject_key][date_key] = new_entries
        
        # 1. Atualiza o JSON de origem (student_attendance.json) com todos os dados mesclados
        save_json(ATTENDANCE_FILE, attendance_data)

        # 2. Popula as TRÊS fontes: JSON (feito acima), banco local e Supabase
        professor = st.session_state.get('usuario', 'Professor')
        db_records = []

        # Mapeamento auxiliar para recuperar nome e número rapidamente
        user_info_map = {s['username']: {"name": s['name'], "n": i+1} for i, s in enumerate(students)}

        # Percorre todas as datas desta turma e disciplina
        for d_key, entries in attendance_data[class_key][subject_key].items():
            for u_name, status in entries.items():
                if u_name in user_info_map:
                    db_records.append({
                        "student_name": user_info_map[u_name]["name"],
                        "student_number": user_info_map[u_name]["n"],
                        "is_present": status in ["Presente", "Atraso"],
                        "class_name": selected_class_name,
                        "subject_id": selected_subject_id,
                        "subject_name": selected_subject_name,
                        "date": d_key,
                        "professor_name": professor
                    })

        if db_records:
            # 2a. Banco local (escola_ativa.db) — redundância local p/ o gerador de planos
            _write_local_attendance(db_records)

            # 2b. Supabase (nuvem) — se disponível
            if db and hasattr(db, 'supabase'):
                try:
                    # O parâmetro on_conflict usa subject_id conforme constraint do banco
                    db.supabase.table("attendance").upsert(
                        db_records,
                        on_conflict="student_name, class_name, subject_id, date"
                    ).execute()
                    st.info(f"Sincronizados {len(db_records)} registros (incluindo backups) com o servidor.")
                except Exception as e:
                    st.error(f"Erro ao sincronizar com o banco de dados: {e}")

        st.success(f"Chamada de {selected_date.strftime('%d/%m/%Y')} salva com sucesso!")
        st.rerun()

    # 4. Resumo rápido
    presencas = list(new_entries.values()).count("Presente")
    faltas = list(new_entries.values()).count("Falta")
    atrasos = list(new_entries.values()).count("Atraso")

    c1, c2, c3 = st.columns(3)
    c1.metric("Presenças", presencas)
    c2.metric("Faltas", faltas)
    c3.metric("Atrasos", atrasos)

    # 5. Tabela Geral de Histórico (Acumulado)
    st.divider()
    st.subheader(f"📊 Relatório de Faltas e Presenças: {selected_subject_name}")
    
    subject_history = attendance_data.get(class_key, {}).get(subject_key, {})
    if not subject_history:
        st.info(f"Nenhum histórico acumulado para {selected_subject_name} nesta turma.")
    else:
        summary_list = []
        all_dates = subject_history.keys()
        
        for s in students:
            u = s['username']
            p_count = 0
            f_count = 0
            a_count = 0
            for d_key in all_dates:
                stat = subject_history[d_key].get(u)
                if stat == "Presente": p_count += 1
                elif stat == "Falta": f_count += 1
                elif stat == "Atraso": a_count += 1
            
            total_days = p_count + f_count + a_count
            freq_val = (p_count + a_count) / total_days * 100 if total_days > 0 else 0
            
            summary_list.append({
                "Nome": s['name'],
                "Presenças ✅": p_count,
                "Faltas ❌": f_count,
                "Atrasos 🕒": a_count,
                "% Freq.": f"{freq_val:.1f}%"
            })
        
        # Ordenamos por quem tem mais faltas para facilitar a atenção do professor
        df_summary = pd.DataFrame(summary_list).sort_values(by="Faltas ❌", ascending=False)
        st.dataframe(df_summary, hide_index=True, use_container_width=True)

        # 6. Seção de Exportação para Relatórios Externos
        st.markdown("### 📥 Exportar Registros")
        c_exp1, c_exp2 = st.columns(2)

        # Exportar Resumo da Disciplina Atual (Cálculo acumulado)
        csv_summary = df_summary.to_csv(index=False).encode('utf-8')
        c_exp1.download_button(
            label=f"📊 Baixar Resumo ({selected_subject_name})",
            data=csv_summary,
            file_name=f"resumo_frequencia_{selected_class_name}_{selected_subject_name}_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            use_container_width=True,
            help="Exporta a tabela de porcentagem de frequência da disciplina selecionada."
        )

        # Exportar Histórico Detalhado (Todas as datas e disciplinas da turma)
        full_log = []
        class_history_all = attendance_data.get(class_key, {})
        user_to_name = {v: k for k, v in name_to_user.items()}
        
        # Mapeia IDs para nomes de disciplinas para o relatório geral
        all_subjects_class = db.get_subjects_for_class(class_id)
        sub_map = {str(s['id']): s['name'] for s in all_subjects_class}

        for key, value in class_history_all.items():
            if not isinstance(value, dict): continue
            
            # Verifica se o valor é um dicionário de datas (Formato Novo) 
            # ou um dicionário de alunos (Formato Antigo/Legado)
            first_inner = next(iter(value.values()), None)
            
            if isinstance(first_inner, dict):
                # Formato Novo: key=subject_id, value={data: {user: status}}
                s_name_full = sub_map.get(key, f"Cod:{key}")
                for dk, entries in value.items():
                    if isinstance(entries, dict):
                        for un, st_val in entries.items():
                            full_log.append({
                                "Data": dk, "Disciplina": s_name_full,
                                "Estudante": user_to_name.get(un, un), "Status": st_val
                            })
            else:
                # Formato Legado: key=data, value={user: status}
                for un, st_val in value.items():
                    full_log.append({
                        "Data": key, "Disciplina": "Histórico Legado",
                        "Estudante": user_to_name.get(un, un), "Status": st_val
                    })
        
        if full_log:
            df_full = pd.DataFrame(full_log).sort_values(by=["Data", "Disciplina", "Estudante"])
            csv_full = df_full.to_csv(index=False).encode('utf-8')
            c_exp2.download_button(
                label="📁 Baixar Histórico Geral (Turma)",
                data=csv_full,
                file_name=f"historico_completo_{selected_class_name}_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True,
                help="Exporta um log detalhado de todas as chamadas realizadas para esta turma em todas as matérias."
            )

if __name__ == "__main__":
    is_streamlit = False
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        if get_script_run_ctx(): is_streamlit = True
    except: pass

    if is_streamlit:
        show_attendance_plugin()
    else:
        print("Este plugin deve ser executado dentro do SysAva.")
