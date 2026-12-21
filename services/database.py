# services/database.py
from supabase import create_client, Client
import streamlit as st
import json
import os
import re
import time
import unicodedata
import requests

try:
    from services import db_sqlite
except Exception:
    db_sqlite = None
try:
    from services import local_cache
except Exception:
    # Fallback seguro: se o cache não puder ser importado, vira no-op.
    class _NoopCache:
        TTL_BASE = 21600
        TTL_MEDIUM = 3600
        TTL_FORUM = 300
        def cache_enabled(self): return False
        def get_or_fetch(self, cache_key, fetch_fn, ttl=TTL_BASE, force=False): return fetch_fn()
        def invalidate(self, cache_key=None): return None
        def invalidate_prefix(self, prefix): return None
        def status(self): return {"enabled": False, "entries": []}
    local_cache = _NoopCache()

_SUPABASE_CLIENT = None
_SUPABASE_URL = None
_SUPABASE_KEY = None
# Backend efetivo do processo: cliente Supabase ou adaptador SQLite local.
# E escolhido uma vez (auto/online/local) para evitar trocar de banco no meio
# da sessao e misturar dados. Reinicie o app (ou use reset_backend) para mudar.
_BACKEND = None
_BACKEND_NAME = None

# --- Escopo por professor (IS-066): turmas visiveis conforme o docente logado ---
# Mapa local username -> [codigos de turma]. Opcional: turmas sem o professor
# continuam visiveis para ele nao "sumir" com a UI.
try:
    import sysava_paths as _SP
    _TEACHER_MAP_FILE = os.path.join(str(_SP.DATA_DIR), "professores_turmas.json")
except Exception:
    _TEACHER_MAP_FILE = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "professores_turmas.json"
    )

def _load_teacher_map():
    try:
        if os.path.exists(_TEACHER_MAP_FILE):
            with open(_TEACHER_MAP_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def _current_teacher_scope():
    """Username do professor logado (fora do Streamlit -> None)."""
    try:
        if st.session_state.get("role") == "teacher":
            return st.session_state.get("username")
    except Exception:
        pass
    return None

def _db_mode() -> str:
    """Modo do banco: auto (padrao), online (forca Supabase) ou local (forca SQLite)."""
    mode = str(os.environ.get("SYSAVA_DB_MODE") or "").strip().lower()
    if not mode:
        try:
            mode = str(st.secrets.get("SYSAVA_DB_MODE") or "").strip().lower()
        except Exception:
            pass
    return mode if mode in ("auto", "online", "local") else "auto"


def _supabase_credentials():
    global _SUPABASE_URL, _SUPABASE_KEY
    # Workspace ativo tem prioridade sobre secrets/.env.
    ws_url = os.environ.get("SYSAVA_SUPABASE_URL")
    ws_key = os.environ.get("SYSAVA_SUPABASE_KEY")
    if ws_url or ws_key:
        _SUPABASE_URL = ws_url or None
        _SUPABASE_KEY = ws_key or None
        return _SUPABASE_URL, _SUPABASE_KEY
    if not _SUPABASE_URL or not _SUPABASE_KEY:
        try:
            _SUPABASE_URL = _SUPABASE_URL or st.secrets.get("SUPABASE_URL")
            _SUPABASE_KEY = (_SUPABASE_KEY or st.secrets.get("SUPABASE_KEY")
                             or st.secrets.get("SUPABASE_PUBLISHABLE_KEY"))
        except Exception:
            pass
        if not _SUPABASE_URL:
            _SUPABASE_URL = os.environ.get("SUPABASE_URL")
        if not _SUPABASE_KEY:
            _SUPABASE_KEY = (os.environ.get("SUPABASE_KEY")
                             or os.environ.get("SUPABASE_PUBLISHABLE_KEY"))
    return _SUPABASE_URL, _SUPABASE_KEY


def _supabase_reachable(url: str, key: str, timeout: int = 3) -> bool:
    """Testa o endpoint REST do Supabase. Qualquer resposta < 500 conta como online."""
    if not url or not key:
        return False
    try:
        r = requests.get(url.rstrip("/") + "/rest/v1/",
                         headers={"apikey": key}, timeout=timeout)
        return r.status_code < 500
    except Exception:
        return False


def _new_supabase_client():
    global _SUPABASE_CLIENT
    url, key = _supabase_credentials()
    if not url or not key:
        return None
    try:
        _SUPABASE_CLIENT = create_client(url, key)
        return _SUPABASE_CLIENT
    except Exception as e:
        print(f"[Supabase] Erro ao conectar: {e}")
        return None


def _resolve_backend():
    """Escolhe o backend do processo (Supabase online ou SQLite local)."""
    mode = _db_mode()
    local_ok = bool(db_sqlite and db_sqlite.available())

    if mode == "local":
        return (db_sqlite.SQLiteClient(), "sqlite") if local_ok else (None, "offline")

    client = _new_supabase_client()
    url, key = _supabase_credentials()
    if client is not None and _supabase_reachable(url, key):
        return client, "supabase"

    # Sem internet/Supabase fora: cai para o espelho SQLite, se existir.
    if local_ok:
        # Evita servir no modo local uma leitura antiga cacheada do Supabase.
        try:
            local_cache.invalidate()
            local_cache.invalidate_scores()
        except Exception:
            pass
        return db_sqlite.SQLiteClient(), "sqlite"
    return None, "offline"


def get_supabase(force_reconnect: bool = False) -> Client:
    """Devolve o backend escolhido (Supabase ou SQLite local).

    Em ``auto`` tenta o Supabase uma vez no inicio e, se nao responder, usa o
    SQLite local pelo resto da sessao. ``force_reconnect`` recria apenas o
    cliente Supabase (nao troca de banco no meio da sessao).
    """
    global _BACKEND, _BACKEND_NAME, _SUPABASE_CLIENT
    if _BACKEND is not None:
        if force_reconnect and _BACKEND_NAME == "supabase":
            _SUPABASE_CLIENT = None
            novo = _new_supabase_client()
            if novo is not None:
                _BACKEND = novo
        return _BACKEND

    _BACKEND, _BACKEND_NAME = _resolve_backend()
    return _BACKEND


def reset_backend():
    """Limpa a escolha (usado ao trocar de modo; exige novo rerun)."""
    global _BACKEND, _BACKEND_NAME, _SUPABASE_URL, _SUPABASE_KEY
    _BACKEND = None
    _BACKEND_NAME = None
    _SUPABASE_URL = None
    _SUPABASE_KEY = None
    return get_backend_name()


def get_backend_name() -> str:
    if _BACKEND is None:
        get_supabase()
    return _BACKEND_NAME or "offline"


def get_backend_label() -> str:
    return {
        "supabase": "Supabase (nuvem)",
        "sqlite": "SQLite local (offline)",
        "offline": "offline",
    }.get(get_backend_name(), get_backend_name())


def safe_execute(func, default=None, max_retries: int = 3):
    """
    Executa uma consulta/operação com retry automático e reconexão
    caso ocorra 'Server disconnected', timeout ou oscilação de rede.
    """
    for attempt in range(1, max_retries + 1):
        try:
            client = get_supabase(force_reconnect=(attempt > 1))
            if not client:
                return default
            return func(client)
        except Exception as e:
            err_msg = str(e).lower()
            is_conn_error = any(term in err_msg for term in [
                "server disconnected", "connection", "remote", "reset", "timeout", "closed", "pipe", "protocol"
            ])
            if is_conn_error and attempt < max_retries:
                time.sleep(0.3 * attempt)
                continue
            return default


class SupabaseProxy:
    """Proxy transparente para o cliente Supabase com auto-recuperação de conexão."""
    def __getattr__(self, name):
        client = get_supabase()
        if client is None:
            raise RuntimeError("Banco de dados Supabase não conectado.")
        return getattr(client, name)


supabase = SupabaseProxy()


def is_db_connected():
    """Verifica se a conexão com o banco de dados foi estabelecida."""
    client = get_supabase()
    return client is not None


def _sanitize_text(value):
    """Remove imagens Base64 antes de persistir qualquer texto (ver AGENTS.md).

    Barreira única: nenhum conteúdo com `data:image/...;base64,...` deve chegar
    ao banco, sob pena de estourar a cota de egress do Supabase.
    """
    if not isinstance(value, str) or "base64" not in value.lower():
        return value
    try:
        from services.pdf_extractor import strip_base64_images
        return strip_base64_images(value)
    except Exception:
        return value


def check_db_structure():
    """Verifica se a estrutura básica do banco (tabela app_users) existe."""
    if not is_db_connected():
        return False
    try:
        res = safe_execute(lambda sb: sb.table("app_users").select("username", head=True).execute())
        return res is not None
    except Exception:
        return False

# --- Funções de Usuário ---
def is_user_blocked(user) -> bool:
    """Conta com acesso bloqueado pelo professor (status='blocked')."""
    if not isinstance(user, dict):
        return False
    return str(user.get("status") or "").strip().lower() == "blocked"

def _consulta_usuario(coluna: str, valor: str, ci: bool = False):
    """Busca um usuario com status (acesso) e fallback para bancos antigos."""
    try:
        q = supabase.table("app_users").select(
            "username, password, name, role, is_active, status")
        q = q.ilike(coluna, valor) if ci else q.eq(coluna, valor)
        response = q.execute()
        return response.data[0] if response.data else None
    except Exception:
        try:
            q = supabase.table("app_users").select(
                "username, password, name, role, is_active")
            q = q.ilike(coluna, valor) if ci else q.eq(coluna, valor)
            response = q.execute()
            data = response.data[0] if response.data else None
            if data:
                data.setdefault('status', 'active')
            return data
        except Exception as e:
            print(f"[_consulta_usuario:{coluna}] falha ao consultar app_users: {e}")
            return None

def get_user(username: str):
    if not is_db_connected(): return None
    return _consulta_usuario("username", username)

def get_user_by_ra(ra: str):
    """Busca usuário pelo RA (permite login por RA/CPF, além do username)."""
    if not is_db_connected(): return None
    return _consulta_usuario("ra", ra)

def get_user_ci(username: str):
    """Busca usuário pelo login ignorando maiúsculas/minúsculas."""
    if not is_db_connected(): return None
    return _consulta_usuario("username", username, ci=True)

def get_all_users():
    if not is_db_connected(): return []

    def _fetch():
        try:
            # Nunca baixa o hash de senha para listagens
            response = supabase.table("app_users").select("username, name, ra, email, role, is_active, is_portal, status").execute()
            return response.data
        except Exception:
            try:
                # Compatibilidade com bancos que ainda nǜo tǦm a coluna email.
                response = supabase.table("app_users").select("username, name, ra, role, is_active, is_portal, status").execute()
                for u in response.data:
                    u.setdefault('email', '')
                return response.data
            except Exception:
                try:
                    # Compatibilidade com bancos que ainda nǜo tǦm status.
                    response = supabase.table("app_users").select("username, name, ra, role, is_active, is_portal").execute()
                    for u in response.data:
                        u.setdefault('status', 'active')
                        u.setdefault('email', '')
                    return response.data
                except Exception:
                    try:
                        # Compatibilidade com bancos que ainda nǜo tǦm is_portal.
                        response = supabase.table("app_users").select("username, name, ra, role, is_active, status").execute()
                        for u in response.data:
                            u['is_portal'] = True
                            u.setdefault('email', '')
                        return response.data
                    except Exception:
                        try:
                            # Sem status nem is_portal (bancos antigos).
                            response = supabase.table("app_users").select("username, name, ra, role, is_active").execute()
                            for u in response.data:
                                u['is_portal'] = True
                                u.setdefault('status', 'active')
                                u.setdefault('email', '')
                            return response.data
                        except Exception:
                            try:
                                # Fallback para bancos antigos sem as colunas novas.
                                response = supabase.table("app_users").select("username, name, ra, role").execute()
                                for u in response.data:
                                    u['is_active'] = True
                                    u['is_portal'] = True
                                    u['status'] = 'active'
                                    u.setdefault('email', '')
                                return response.data
                            except Exception as e:
                                print(f"DEBUG: Erro em get_all_users: {e}")
                                return []

    return local_cache.get_or_fetch("app_users:v2", _fetch, ttl=local_cache.TTL_MEDIUM)

def create_user(username: str, hashed_password: str, name: str, ra: str, role: str = 'student',
                email: str = None):
    if not is_db_connected(): return None, "Banco de dados nǜo conectado"
    payload = {
        "username": username, "password": hashed_password, "name": name,
        "ra": ra, "role": role, "status": "active"
    }
    if email:
        payload["email"] = email
    try:
        response = supabase.table("app_users").insert(payload).execute()
        local_cache.invalidate("app_users:v2")
        local_cache.invalidate("app_users_flags:v1")
        local_cache.invalidate_prefix("students_by_class:")
        return response.data, None
    except Exception as e:
        if email:
            # Banco antigo sem a coluna email: cria a conta mesmo assim.
            payload.pop("email", None)
            try:
                response = supabase.table("app_users").insert(payload).execute()
                local_cache.invalidate("app_users:v2")
                local_cache.invalidate("app_users_flags:v1")
                local_cache.invalidate_prefix("students_by_class:")
                return response.data, None
            except Exception as e2:
                return None, str(e2)
        return None, str(e)


def update_user_email(username: str, email: str):
    """Atualiza o e-mail de um usuário (coluna app_users.email)."""
    if not is_db_connected(): return None, "Banco de dados nǜo conectado"
    try:
        response = supabase.table("app_users").update(
            {"email": str(email or "").strip() or None}).eq("username", username).execute()
        local_cache.invalidate("app_users:v2")
        local_cache.invalidate_prefix("students_by_class:")
        return response.data, None
    except Exception as e:
        return None, str(e)

def delete_user(username: str):
    """Remove um usuário do banco de dados."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("app_users").delete().eq("username", username).execute()
        local_cache.invalidate("app_users:v2")
        local_cache.invalidate("app_users_flags:v1")
        local_cache.invalidate(f"enrollment:{username}")
        local_cache.invalidate_prefix("students_by_class:")
        return response.data, None
    except Exception as e:
        return None, str(e)

def toggle_user_active(username: str, is_active: bool):
    """Ativa ou desativa uma conta de usuario."""
    if not is_db_connected(): return None, "Banco de dados nao conectado"
    try:
        response = supabase.table("app_users").update({"is_active": is_active}).eq("username", username).execute()
        _invalidate_frequency_caches()
        return response.data, None
    except Exception as e:
        return None, str(e)

def set_user_access_blocked(username: str, blocked: bool):
    """Bloqueia/libera o login sem mexer nos flags de frequencia.

    Usa app_users.status: 'blocked' barra o login; ao liberar volta para
    'active'. is_active/is_portal continuam controlando a chamada (Falta/
    Inativo), por isso um aluno 'Falta' continua entrando no portal.
    """
    if not is_db_connected(): return None, "Banco de dados não conectado"
    novo = "blocked" if blocked else "active"
    try:
        response = supabase.table("app_users").update({"status": novo}).eq("username", username).execute()
        local_cache.invalidate("app_users:v2")
        _invalidate_frequency_caches()
        local_cache.invalidate_prefix("students_by_class:")
        return response.data, None
    except Exception as e:
        return None, str(e)

def update_user_password(username: str, hashed_password: str):
    """Troca a senha de um usuario (hash bcrypt)."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("app_users").update(
            {"password": hashed_password}).eq("username", username).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

# --- Mecanismo de inativos da frequencia (IS-040) ---
FREQUENCIA_STATUS_VALIDOS = ("normal", "falta", "inativo")


def _derive_frequencia_status(is_active, is_portal):
    """Status de frequencia derivado dos flags de app_users (fonte de verdade).

    is_active=False -> 'falta'   (fica na chamada, comeca como Falta)
    is_portal=False -> 'inativo' (excluido da lista de chamada)
    """
    if is_portal is False:
        return "inativo"
    if is_active is False:
        return "falta"
    return "normal"


def _invalidate_frequency_caches():
    local_cache.invalidate("app_users:v2")
    local_cache.invalidate("app_users_flags:v1")
    local_cache.invalidate_prefix("students_by_class:")


def get_frequency_flags():
    """Flags de frequencia por aluno, com cache local.

    Combina app_users (is_active / is_portal / status) com user_profiles
    (motivo e frequencia_status, quando as colunas novas existirem — ver
    docs/ADD_USER_PROFILES_FREQUENCIA.sql). Sem as colunas o status ainda e
    derivado dos flags, entao o recurso funciona antes do DDL.

    Retorna {username: {ra, name, is_active, is_portal, status,
                        frequencia_status, motivo}}.
    """
    if not is_db_connected(): return {}

    def _fetch():
        users = supabase.table("app_users").select(
            "username, ra, name, is_active, is_portal, status"
        ).eq("role", "student").execute().data

        try:
            profs = supabase.table("user_profiles").select(
                "username, frequencia_status, motivo"
            ).execute().data
            prof_map = {p.get("username"): p for p in profs}
        except Exception:
            # Colunas ainda nao criadas no Supabase.
            prof_map = {}

        flags = {}
        for u in users:
            prof = prof_map.get(u.get("username")) or {}
            is_active = u.get("is_active", True)
            is_portal = u.get("is_portal", True)
            flags[u.get("username")] = {
                "ra": u.get("ra"),
                "name": u.get("name"),
                "is_active": is_active,
                "is_portal": is_portal,
                "status": u.get("status") or "active",
                "frequencia_status": _derive_frequencia_status(is_active, is_portal),
                "motivo": prof.get("motivo") or "",
            }
        return flags

    try:
        return local_cache.get_or_fetch("app_users_flags:v1", _fetch, ttl=local_cache.TTL_MEDIUM)
    except Exception as e:
        print(f"[get_frequency_flags] falha ao consultar flags: {e}")
        return {}


def set_frequency_flag(username: str, frequencia_status: str, motivo: str = ""):
    """Grava o status de frequencia de um aluno (unico caminho de escrita).

    'normal'  -> is_active=true,  is_portal=true,  status=active
    'falta'   -> is_active=false, is_portal=true,  status=active
    'inativo' -> is_active=false, is_portal=false, status=inactive
    """
    if not is_db_connected(): return None, "Banco de dados nao conectado"
    if frequencia_status not in FREQUENCIA_STATUS_VALIDOS:
        return None, f"Status de frequencia invalido: {frequencia_status}"

    if frequencia_status == "normal":
        user_update = {"is_active": True, "is_portal": True, "status": "active"}
    elif frequencia_status == "falta":
        user_update = {"is_active": False, "is_portal": True, "status": "active"}
    else:
        user_update = {"is_active": False, "is_portal": False, "status": "inactive"}

    # Nao desbloqueia uma conta cujo acesso foi barrado pelo professor.
    try:
        atual = supabase.table("app_users").select("status").eq(
            "username", username).limit(1).execute()
        if atual.data and is_user_blocked(atual.data[0]):
            user_update.pop("status", None)
    except Exception:
        pass

    try:
        response = supabase.table("app_users").update(user_update).eq("username", username).execute()
    except Exception as e:
        return None, str(e)

    # Espelho em user_profiles (frequencia_status + motivo). Se o DDL ainda nao
    # foi executado, apenas segue: app_users continua sendo a fonte de verdade.
    profile_row = {
        "username": username,
        "frequencia_status": frequencia_status,
        "motivo": motivo or "",
        "atualizado_em": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    saved_profile = False
    try:
        res = supabase.table("user_profiles").update(profile_row).eq("username", username).execute()
        saved_profile = bool(res.data)
    except Exception:
        saved_profile = False
    if not saved_profile:
        try:
            supabase.table("user_profiles").upsert(profile_row, on_conflict="username").execute()
        except Exception:
            pass

    _invalidate_frequency_caches()
    return response.data, None


def sync_blacklist_json_mirror():
    """Regrava data/excecoes_alunos.json a partir do banco (espelho local).

    Os robos em apps/ leem apenas o JSON; o portal e os plugins leem o banco.
    Chaves extras do arquivo (ex.: ignored_names) sao preservadas. No Streamlit
    Cloud a funcao apenas devolve erro: o banco e a fonte de verdade.

    Retorna (ok, mensagem).
    """
    if not is_db_connected(): return False, "banco offline"

    flags = get_frequency_flags()
    if not flags: return False, "sem flags de frequencia"

    blacklist, blacklist_names, dropouts = [], [], []
    for username in sorted(flags):
        f = flags[username]
        ra = str(f.get("ra") or username or "").strip()
        nome = str(f.get("name") or "").strip().upper()
        if not ra: continue
        if f.get("frequencia_status") == "inativo":
            dropouts.append(ra)
        elif f.get("frequencia_status") == "falta":
            blacklist.append(ra)
            if nome and nome not in blacklist_names:
                blacklist_names.append(nome)

    try:
        import sysava_paths as _SP
        folder = str(_SP.DATA_DIR)
    except Exception:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        folder = os.path.join(project_root, "data")
    path = os.path.join(folder, "excecoes_alunos.json")
    try:
        data = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh) or {}
        elif not os.path.isdir(folder):
            return False, "pasta data/ inexistente (ambiente efemero)"
        data["blacklist"] = blacklist
        data["blacklist_names"] = blacklist_names
        data["dropouts"] = dropouts
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return True, f"espelho gravado ({len(blacklist)} falta, {len(dropouts)} inativo)"
    except Exception as e:
        return False, str(e)


# --- Funções de Histórico do Usuário ---
def add_user_history(username: str, activity: str):
    """Adiciona uma entrada ao histórico do usuário."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("user_history").insert({
            "username": username, "activity": activity
        }).execute()
        # Invalida caches derivados do histórico para refletir imediatamente
        local_cache.invalidate(f"user_history:{username}")
        local_cache.invalidate_prefix(f"student_score:{username}:")
        local_cache.invalidate_prefix(f"completion_stats:{username}:")
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_user_history(username: str):
    """Busca o histórico de um usuário (cacheado por TTL curto)."""
    if not is_db_connected(): return []

    def _fetch():
        try:
            response = supabase.table("user_history").select("username, activity, timestamp").eq("username", username).order("timestamp", desc=True).execute()
            return response.data
        except Exception:
            return []

    return local_cache.get_or_fetch(f"user_history:{username}", _fetch, ttl=local_cache.TTL_SHORT)

def get_all_history(limit: int = 200):
    """Busca o histórico global de atividades (para relatórios)."""
    if not is_db_connected(): return []
    try:
        response = supabase.table("user_history").select("username, activity, timestamp").order("timestamp", desc=True).limit(limit).execute()
        return response.data
    except Exception as e:
        return []

def upsert_user(username: str, hashed_password: str, name: str, ra: str):
    """Cria ou atualiza um usuário (útil para scripts de importação em massa)."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("app_users").upsert({
            "username": username, "password": hashed_password, "name": name, "ra": ra, "role": "student"
        }).execute()
        local_cache.invalidate("app_users:v2")
        return response.data, None
    except Exception as e:
        return None, str(e)

# --- Funções de Score e Pontuação ---
def get_user_forum_lessons_by_subject(user_name: str):
    """
    Conta a participação do usuário no fórum por disciplina.
    Retorna um dicionário {subject_id: count_de_aulas_unicas_com_post}.
    """
    if not is_db_connected(): return {}

    def _fetch():
        try:
            # 1. Pega todos os posts do usuário que estão em um fórum de aula
            res = supabase.table("forum_posts").select("lesson_id").eq("user_name", user_name).not_.is_("lesson_id", "null").execute()
            if not res.data: return {}

            # 2. Pega os IDs únicos das aulas onde o usuário postou
            lesson_ids = list({r['lesson_id'] for r in res.data})

            # 3. Busca a qual disciplina cada uma dessas aulas pertence
            lessons_res = supabase.table("lessons").select("id, subject_id").in_("id", lesson_ids).execute()
            if not lessons_res.data: return {}

            # 4. Conta quantas aulas únicas por disciplina
            subject_counts = {}
            for lesson in lessons_res.data:
                sid = lesson['subject_id']
                subject_counts[sid] = subject_counts.get(sid, 0) + 1
            return subject_counts
        except Exception:
            return {}

    return local_cache.get_or_fetch(f"forum_lessons:{user_name}", _fetch, ttl=local_cache.TTL_FORUM)

def get_student_score(username: str, filter_subject_id: int = None):
    """Calcula o score detalhado do aluno (cacheado por TTL curto)."""
    if not is_db_connected(): return {"quiz": 0, "lesson": 0, "forum": 0, "total": 0}
    key = f"student_score:{username}:{filter_subject_id if filter_subject_id is not None else 'all'}"
    return local_cache.get_or_fetch(
        key, lambda: _compute_student_score(username, filter_subject_id), ttl=local_cache.TTL_SHORT
    )


def _compute_student_score(username: str, filter_subject_id: int = None):
    """Calcula o score detalhado do aluno, considerando apenas a melhor tentativa de cada quiz."""
    if not is_db_connected(): return {"quiz": 0, "lesson": 0, "forum": 0, "total": 0}

    # Estrutura: {subject_id: {quiz_title: max_points}}
    best_quiz_scores_by_subject = {}
    viewed_lessons_by_subject = {} # {subject_id: set_of_lesson_activities}
    
    history = get_user_history(username)

    # --- Mapas auxiliares para fallback em logs antigos ---
    all_lessons = get_lessons()
    lesson_title_map = {l['title']: l['subject_id'] for l in all_lessons}
    try:
        all_quizzes = get_all_quizzes_summary()
        lesson_id_map = {l['id']: l['subject_id'] for l in all_lessons}
        quiz_title_map = {q['title']: lesson_id_map.get(q['lesson_id']) for q in all_quizzes if q.get('lesson_id') in lesson_id_map}
        quiz_id_map = {q['id']: lesson_id_map.get(q['lesson_id']) for q in all_quizzes if q.get('lesson_id') in lesson_id_map}
        # Título -> id, apenas quando o título identifica um único quiz (títulos são únicos por aula)
        _title_count = {}
        for q in all_quizzes:
            _title_count[q['title']] = _title_count.get(q['title'], 0) + 1
        quiz_title_to_id = {q['title']: q['id'] for q in all_quizzes if _title_count.get(q['title']) == 1}
    except Exception:
        quiz_title_map = {}
        quiz_id_map = {}
        quiz_title_to_id = {}

    for h in history:
        act = h.get('activity', '')
        subject_id = None
        
        # 1. Tenta extrair subject_id dos logs novos
        match_sid = re.search(r'\| subject_id:(\d+)', act)
        if match_sid:
            subject_id = int(match_sid.group(1))
        
        clean_act = act.split('|')[0].strip()

        # 2. Fallback para logs antigos
        if not subject_id:
            if clean_act.startswith("Acessou a aula:"):
                title = clean_act.replace("Acessou a aula:", "").strip()
                subject_id = lesson_title_map.get(title)
            elif clean_act.startswith("Concluiu Quiz:"):
                try:
                    match_qid = re.search(r'\| quiz_id:(\d+)', act)
                    if match_qid:
                        subject_id = quiz_id_map.get(int(match_qid.group(1)))
                    else:
                        title_part = clean_act.replace("Concluiu Quiz:", "").strip()
                        title = title_part.rsplit('(', 1)[0].strip()
                        subject_id = quiz_title_map.get(title)
                except:
                    pass

        if not subject_id: continue

        # Contabiliza Aulas (únicas por título)
        if clean_act.startswith("Acessou a aula:"):
            if subject_id not in viewed_lessons_by_subject:
                viewed_lessons_by_subject[subject_id] = set()
            viewed_lessons_by_subject[subject_id].add(clean_act)
            
        # Contabiliza Quizzes (apenas a melhor nota de cada quiz)
        elif clean_act.startswith("Concluiu Quiz:"):
            try:
                title_part = clean_act.replace("Concluiu Quiz:", "").strip()
                score_part = title_part.rsplit('(', 1)[-1].split(')')[0]
                if '/' not in score_part:
                    continue

                # Identifica o quiz preferencialmente pelo quiz_id gravado no log.
                # Logs sem quiz_id (ex.: tentativas feitas com o app antigo) usam o
                # título — agora único por aula — para achar o mesmo quiz, evitando
                # perder pontos ou contar em dobro.
                match_qid = re.search(r'\| quiz_id:(\d+)', act)
                if match_qid:
                    quiz_key = f"id:{match_qid.group(1)}"
                else:
                    quiz_name = title_part.rsplit('(', 1)[0].strip()
                    mapped_id = quiz_title_to_id.get(quiz_name)
                    if mapped_id is None:
                        continue
                    quiz_key = f"id:{mapped_id}"

                points = int(score_part.split('/')[0])

                if subject_id not in best_quiz_scores_by_subject:
                    best_quiz_scores_by_subject[subject_id] = {}

                # Guarda apenas a maior pontuação para este quiz específico
                current_best = best_quiz_scores_by_subject[subject_id].get(quiz_key, 0)
                if points > current_best:
                    best_quiz_scores_by_subject[subject_id][quiz_key] = points
            except:
                pass
    user_data = get_user(username)
    forum_points_by_subject = {}
    if user_data and user_data.get('name'):
        forum_points_by_subject = get_user_forum_lessons_by_subject(user_data['name'])
        # Chaves vindas do cache JSON podem estar como string; normaliza para int
        forum_points_by_subject = {
            (int(k) if str(k).lstrip('-').isdigit() else k): v
            for k, v in (forum_points_by_subject or {}).items()
        }

    # 3. Consolida e calcula o score final
    enrollment = get_user_enrollment(username)
    class_name = ""
    if enrollment:
        classes = get_classes()
        class_info = next((c for c in classes if c['id'] == enrollment['class_id']), None)
        if class_info:
            class_name = class_info.get('name', '').lower()
            replacements = {'á': 'a', 'à': 'a', 'ã': 'a', 'â': 'a', 'é': 'e', 'ê': 'e', 'í': 'i', 'ó': 'o', 'ô': 'o', 'õ': 'o', 'ú': 'u', 'ç': 'c', 'º': '', 'ª': ''}
            for k, v in replacements.items():
                class_name = class_name.replace(k, v)
            class_name = re.sub(r'[-\s]+', '', class_name)

    all_subjects = {s['id']: s['name'] for s in get_subjects()}
    workload_3ds = { "ATIVIDADES INTEGRADORAS - INTELIGÊNCIA ARTIFICIAL": 40, "TESTE DE SISTEMAS E SEGURANÇA DE DADOS": 80, "INTELIGÊNCIA ARTIFICIAL APLICADA A AUTOMAÇÃO": 80, "INTERNET DAS COISAS - IOT": 80, "ORIENTAÇÃO PROFISSIONAL E EMPREENDEDORISMO": 40, "PROJETO INTEGRADOR": 120 }

    total_score, total_quiz_points, total_lesson_points, total_forum_points = 0, 0, 0, 0
    all_subject_ids = set(best_quiz_scores_by_subject.keys()) | set(viewed_lessons_by_subject.keys()) | set(forum_points_by_subject.keys())

    if filter_subject_id:
        all_subject_ids = {sid for sid in all_subject_ids if sid == filter_subject_id}

    for sid in all_subject_ids:
        l_points = len(viewed_lessons_by_subject.get(sid, set()))
        
        # Soma as melhores notas de cada quiz desta disciplina
        q_points = sum(best_quiz_scores_by_subject.get(sid, {}).values())
        
        f_points = forum_points_by_subject.get(sid, 0)
        raw_subject_score = l_points + q_points + f_points
        
        total_lesson_points += l_points
        total_quiz_points += q_points
        total_forum_points += f_points

        final_subject_score = raw_subject_score
        is_3ano_ds = ("3ano" in class_name or "3serie" in class_name) and ("ds" in class_name or "sis" in class_name or "des" in class_name)
        
        if is_3ano_ds:
            subject_name = all_subjects.get(sid, "").upper().strip()
            workload = workload_3ds.get(subject_name, 40)
            divisor = (workload / 40.0) * 32.0
            if divisor > 0:
                final_subject_score = raw_subject_score / divisor
        else:
            final_subject_score = raw_subject_score / 32.0
            
        total_score += final_subject_score

    return {
        "quiz": total_quiz_points,
        "lesson": total_lesson_points,
        "forum": total_forum_points,
        "total": round(total_score, 2)
    }

# --- Funções do Fórum ---
@st.cache_data(ttl=120, show_spinner=False)
def get_forum_posts(lesson_id: int = None):
    if not is_db_connected(): return []
    try:
        query = supabase.table("forum_posts").select("id, user_name, message, created_at, lesson_id").order("created_at", desc=True)
        if lesson_id:
            query = query.eq("lesson_id", lesson_id)
        # Se lesson_id for None, não aplica o filtro de 'null', permitindo ver todo o histórico no Fórum Geral
        response = query.execute()
        return response.data
    except Exception as e:
        print(f"Erro ao buscar posts do fórum: {e}")
        return []

def add_forum_post(user_name: str, message: str, lesson_id: int = None):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        post_data = {"user_name": user_name, "message": _sanitize_text(message)}
        if lesson_id:
            post_data['lesson_id'] = lesson_id
        response = supabase.table("forum_posts").insert(post_data).execute()
        try:
            get_forum_posts.clear()
        except Exception:
            pass
        local_cache.invalidate(f"forum_lessons:{user_name}")
        local_cache.invalidate_prefix("completion_stats:")
        return response.data, None
    except Exception as e:
        return None, str(e)

def has_bot_post(lesson_id: int, bot_name: str = "EduBot") -> bool:
    """True se a aula já tem um post do bot (evita repostar a cada save/seed)."""
    if not is_db_connected() or not lesson_id:
        return False
    try:
        res = (
            supabase.table("forum_posts")
            .select("id")
            .eq("lesson_id", lesson_id)
            .ilike("user_name", f"{bot_name}%")
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        return False


def delete_forum_post(post_id: int):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    response, error = supabase.table("forum_posts").delete().eq("id", post_id).execute()
    try:
        get_forum_posts.clear()
    except Exception:
        pass
    # Operação rara: invalida o cache de participação no fórum de todos
    local_cache.invalidate_prefix("forum_lessons:")
    return response, error

# --- Funções da Estrutura Acadêmica ---

def get_school():
    if not is_db_connected(): return None

    def _fetch():
        try:
            response = supabase.table("schools").select("id, name, gre").limit(1).execute()
            return response.data[0] if response.data else None
        except Exception:
            return None

    return local_cache.get_or_fetch("school", _fetch, ttl=local_cache.TTL_BASE)

def upsert_school(name: str, gre: str):
    """Insere ou atualiza uma escola. Retorna o ID da escola."""
    if not is_db_connected(): return None
    try:
        res = supabase.table("schools").select("id").eq("name", name).execute()
        if res.data:
            return res.data[0]['id']
        res = supabase.table("schools").insert({"name": name, "gre": gre}).execute()
        local_cache.invalidate("school")
        return res.data[0]['id']
    except Exception as e:
        print(f"Erro ao acessar tabela 'schools': {e}")
        return None

def upsert_class(name: str, code: str, school_id: int):
    """Insere ou atualiza uma turma. Retorna o ID da turma."""
    if not is_db_connected(): return None
    res = supabase.table("classes").select("id").eq("code", code).execute()
    if res.data:
        return res.data[0]['id']
    res = supabase.table("classes").insert({"name": name, "code": code, "school_id": school_id}).execute()
    local_cache.invalidate("classes")
    return res.data[0]['id']

def get_classes():
    """Busca as turmas cadastradas (filtra pelas do professor logado, se houver mapa)."""
    if not is_db_connected(): return []

    def _fetch():
        # A excecao sobe de proposito: get_or_fetch cai no cache antigo em vez
        # de gravar uma lista vazia como se fosse fresca (IS-128).
        response = supabase.table("classes").select("*").order("name").execute()
        return response.data or []

    try:
        turmas = local_cache.get_or_fetch(
            "classes", _fetch, ttl=local_cache.TTL_BASE, cache_empty=False
        )
    except Exception as e:
        print(f"Erro ao buscar turmas: {e}")
        return []

    scope = _current_teacher_scope()
    if scope:
        tmap = _load_teacher_map()
        if scope in tmap:
            codes = {str(c) for c in tmap[scope]}
            turmas = [c for c in turmas if str(c.get("code")) in codes]
    return turmas

def get_class_by_code(code: str):
    if not is_db_connected(): return None
    res = supabase.table("classes").select("id").eq("code", code).execute()
    return res.data[0] if res.data else None

def upsert_subject(name: str, type: str = 'regular'):
    """Insere ou atualiza uma disciplina. Retorna o ID da disciplina."""
    if not is_db_connected(): return None
    res = supabase.table("subjects").select("id").eq("name", name).eq("type", type).execute()
    if res.data:
        return res.data[0]['id']
    res = supabase.table("subjects").insert({"name": name, "type": type}).execute()
    local_cache.invalidate("subjects")
    return res.data[0]['id']

def link_subject_to_class(class_id: int, subject_id: int):
    """Associa uma disciplina a uma turma, ignorando se já existir."""
    if not is_db_connected(): return
    res = supabase.table("class_subjects").select("*").eq("class_id", class_id).eq("subject_id", subject_id).execute()
    if not res.data:
        supabase.table("class_subjects").insert({"class_id": class_id, "subject_id": subject_id}).execute()
        local_cache.invalidate(f"subjects_for_class:{class_id}")

def get_subjects():
    """Busca todas as disciplinas."""
    if not is_db_connected(): return []

    def _fetch():
        # Mesma regra de get_classes: falha de rede não pode virar lista vazia
        # cacheada por horas (IS-128).
        response = supabase.table("subjects").select("*").execute()
        return response.data or []

    try:
        return local_cache.get_or_fetch(
            "subjects", _fetch, ttl=local_cache.TTL_BASE, cache_empty=False
        )
    except Exception as e:
        print(f"Erro ao buscar disciplinas: {e}")
        return []

def enroll_student(username: str, class_id: int):
    """Matricula um aluno em uma turma."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("student_enrollments").upsert({
            "user_username": username, "class_id": class_id
        }).execute()
        local_cache.invalidate(f"students_by_class:{class_id}")
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_subject_by_name(name: str):
    if not is_db_connected(): return None
    # 1. Tenta busca exata (mais rápido)
    res = supabase.table("subjects").select("id, name").eq("name", name).execute()
    if res.data:
        return res.data[0]

    # 2. Tenta busca case-insensitive (ignora maiúsculas/minúsculas)
    res = supabase.table("subjects").select("id, name").ilike("name", name).execute()
    if res.data:
        return res.data[0]

    # 3. Aliases cadastrados no banco (coluna subjects.aliases), via RPC central.
    #    Só roda quando exato/ilike falham, portanto não há regressão de performance.
    try:
        res_alias = supabase.rpc('resolver_subject_exato', {'p_nome': name}).execute()
        alias_id = _extrair_id_scalar(res_alias.data, 'resolver_subject_exato')
        if alias_id is not None:
            res_row = supabase.table("subjects").select("id, name").eq("id", int(alias_id)).limit(1).execute()
            if res_row.data:
                return res_row.data[0]
    except Exception:
        pass

    # 4. Fallback: Busca "fuzzy" que ignora acentos, espaços e diferenças mínimas.
    #    A função retorna linhas de subjects (não é encadeável no query builder).
    try:
        res = supabase.rpc('f_fuzzy_match', {'p_name': name}).execute()
        if res.data:
            row = res.data[0]
            if isinstance(row, dict) and row.get('id') is not None:
                return {'id': row.get('id'), 'name': row.get('name')}
    except Exception:
        pass

    return None


def _extrair_id_scalar(data, chave: str = None):
    """Normaliza o retorno de um RPC que devolve um inteiro escalar."""
    if data is None:
        return None
    if isinstance(data, list):
        if not data:
            return None
        data = data[0]
    if isinstance(data, dict):
        if chave and chave in data:
            return data[chave]
        # PostgREST às vezes devolve {"nome_da_funcao": valor}
        return next(iter(data.values()), None)
    return data


def get_subject_raiz(subject_id):
    """Resolve uma disciplina (possivelmente filha, com sufixo) para a sua raiz/mãe.

    A raiz é a dona do historico_aulas. Ordem:
      1. RPC resolver_subject_raiz (se a migração já foi aplicada);
      2. fallback em Python: caminha a coluna aliases_id;
      3. fallback final: devolve o próprio id.
    """
    if not is_db_connected() or subject_id is None:
        return subject_id

    # 1. RPC
    try:
        res = supabase.rpc('resolver_subject_raiz', {'p_id': int(subject_id)}).execute()
        raiz = _extrair_id_scalar(res.data, 'resolver_subject_raiz')
        if raiz is not None:
            return int(raiz)
    except Exception:
        pass

    # 2. Fallback: caminha aliases_id (tolera a coluna ainda não existir)
    try:
        atual = int(subject_id)
        for _ in range(10):
            res = supabase.table("subjects").select("aliases_id").eq("id", atual).limit(1).execute()
            if not res.data:
                break
            parent = res.data[0].get('aliases_id')
            if parent is None:
                break
            atual = int(parent)
        return atual
    except Exception:
        return subject_id

def get_subject_by_id(subject_id: int):
    """Busca uma disciplina pelo ID."""
    if not is_db_connected(): return None
    try:
        res = supabase.table("subjects").select("*").eq("id", subject_id).execute()
        return res.data[0] if res.data else None
    except Exception:
        return None

def get_user_enrollment(username: str):
    """Busca a matrícula (turma) de um usuário (cacheada)."""
    if not is_db_connected(): return None

    def _fetch():
        try:
            response = supabase.table("student_enrollments").select("class_id").eq("user_username", username).limit(1).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Erro ao buscar matrícula do usuário '{username}': {e}")
            return None

    return local_cache.get_or_fetch(f"enrollment:{username}", _fetch, ttl=local_cache.TTL_MEDIUM)

def get_subjects_for_class(class_id: int):
    """Busca todas as disciplinas associadas a uma turma."""
    if not is_db_connected(): return []

    def _fetch():
        # A excecao sobe de proposito: get_or_fetch usa o erro para cair no cache
        # antigo em vez de gravar uma lista vazia como se fosse fresca.
        # Busca usando join para trazer o status is_active da tabela de ligacao class_subjects
        response = supabase.table("class_subjects").select("is_active, subjects(*)").eq("class_id", class_id).execute()
        if not response.data:
            return []

        # Achata a estrutura para que o objeto disciplina contenha o campo is_active
        processed = []
        for item in response.data:
            if item.get('subjects'):
                subj = item['subjects']
                subj['is_active'] = item.get('is_active', True)
                processed.append(subj)

        # Retorna a lista ordenada por nome
        return sorted(processed, key=lambda x: x['name'])

    try:
        return local_cache.get_or_fetch(f"subjects_for_class:{class_id}", _fetch, ttl=local_cache.TTL_BASE)
    except Exception as e:
        print(f"Erro ao buscar disciplinas da turma {class_id}: {e}")
        return []

def enroll_student_in_class(username: str, class_id: int):
    if not is_db_connected(): return None, "Offline"
    try:
        supabase.table("student_enrollments").delete().eq("user_username", username).execute()
        response = supabase.table("student_enrollments").insert({"user_username": username, "class_id": class_id}).execute()
        local_cache.invalidate_prefix("students_by_class:")
        local_cache.invalidate(f"enrollment:{username}")
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_students_by_class(class_id: int):
    """Busca todos os alunos matriculados em uma turma específica."""
    if not is_db_connected(): return []

    def _fetch():
        # A excecao sobe de proposito (nao envenena o cache com lista vazia).
        enrollments_res = supabase.table("student_enrollments").select("user_username").eq("class_id", class_id).execute()
        if not enrollments_res.data:
            return []
        usernames = [e['user_username'] for e in enrollments_res.data]
        try:
            # Listagem leve: nunca baixa senha/hash para o cache (regra de egress).
            users_res = supabase.table("app_users").select(
                "username, name, ra, email, role, status, is_active, is_portal"
            ).in_("username", usernames).execute()
        except Exception:
            # Compatibilidade com bancos sem email/status/is_portal.
            users_res = supabase.table("app_users").select(
                "username, name, ra, role, is_active"
            ).in_("username", usernames).execute()
            for u in users_res.data:
                u.setdefault('is_portal', True)
                u.setdefault('status', 'active')
                u.setdefault('email', '')
        return users_res.data

    try:
        return local_cache.get_or_fetch(f"students_by_class:v4:{class_id}", _fetch, ttl=local_cache.TTL_MEDIUM)
    except Exception as e:
        print(f"Erro ao buscar alunos da turma {class_id}: {e}")
        return []

def get_classes_for_subject(subject_id: int):
    if not is_db_connected(): return []
    try:
        response = supabase.table("class_subjects").select("class_id").eq("subject_id", subject_id).execute()
        return [item['class_id'] for item in response.data] if response.data else []
    except Exception:
        return []

def unenroll_student(username: str):
    if not is_db_connected(): return None, "Offline"
    resp = supabase.table("student_enrollments").delete().eq("user_username", username).execute()
    local_cache.invalidate_prefix("students_by_class:")
    return resp

def get_unassigned_students():
    all_students = [u for u in get_all_users() if u.get('role') == 'student']
    all_enrollments = supabase.table("student_enrollments").select("user_username").execute().data or []
    enrolled_usernames = {e['user_username'] for e in all_enrollments}
    return [s for s in all_students if s['username'] not in enrolled_usernames]

def update_training_links(subject_id: int, new_class_ids: list):
    if not is_db_connected(): return
    try:
        supabase.table("class_subjects").delete().eq("subject_id", subject_id).execute()
        if new_class_ids:
            links_to_insert = [{"subject_id": subject_id, "class_id": cid} for cid in new_class_ids]
            supabase.table("class_subjects").insert(links_to_insert).execute()
        local_cache.invalidate_prefix("subjects_for_class:")
    except Exception as e:
        print(f"Erro ao atualizar vínculos do treinamento: {e}")

# --- Funções de Aulas e Conteúdo ---
# Listagem leve: metadados usados em menus, contagens e mapas (não baixa textos longos).
_LESSON_LIST_COLUMNS = "id, title, week, subject_id, video_url, status"
# Conteúdo completo: inclui campos de texto maciços (description/full_content). Use apenas
# quando a aula for aberta.
_LESSON_FULL_COLUMNS = "id, title, week, subject_id, video_url, description, objective, resources, full_content, status"

def get_lessons():
    if not is_db_connected(): return []

    def _fetch():
        res = safe_execute(lambda sb: sb.table("lessons").select("id, title, subject_id, week").order("id").execute())
        return res.data if res and res.data else []

    return local_cache.get_or_fetch("lessons_light", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def get_lessons_for_subject(subject_id: int):
    """Listagem leve das aulas de uma disciplina (apenas metadados, sem conteúdo)."""
    if not is_db_connected(): return []

    def _fetch():
        res = safe_execute(lambda sb: sb.table("lessons").select(_LESSON_LIST_COLUMNS).eq("subject_id", subject_id).order("id").execute())
        data = res.data if res and res.data else []
        # Aulas com status 'arquivada' são duplicatas ocultadas da listagem (IS-159).
        return [l for l in data if str(l.get("status") or "").strip().lower() != "arquivada"]

    return local_cache.get_or_fetch(f"lessons_subject:{subject_id}", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def get_lessons_for_subject_full(subject_id: int):
    """Listagem completa das aulas (com description/full_content/objective/resources).
    Use apenas em ferramentas admin/plugins que precisam do conteúdo integral."""
    if not is_db_connected(): return []

    def _fetch():
        res = safe_execute(lambda sb: sb.table("lessons").select(_LESSON_FULL_COLUMNS).eq("subject_id", subject_id).order("id").execute())
        data = res.data if res and res.data else []
        return [l for l in data if str(l.get("status") or "").strip().lower() != "arquivada"]

    return local_cache.get_or_fetch(f"lessons_full:{subject_id}", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def get_lesson_by_id(lesson_id: int):
    if not is_db_connected(): return None

    def _fetch():
        res = safe_execute(lambda sb: sb.table("lessons").select(_LESSON_FULL_COLUMNS).eq("id", lesson_id).execute())
        return res.data[0] if res and res.data else None

    return local_cache.get_or_fetch(f"lesson_full:{lesson_id}", _fetch, ttl=local_cache.TTL_MEDIUM)

def get_quiz_for_lesson(lesson_id: int):
    if not is_db_connected(): return None

    def _fetch():
        res = safe_execute(lambda sb: sb.table("quizzes").select("id, title").eq("lesson_id", lesson_id).order("id").limit(1).execute())
        return res.data[0] if res and res.data else None

    return local_cache.get_or_fetch(f"quiz_for_lesson:{lesson_id}", _fetch, ttl=local_cache.TTL_MEDIUM)

def _invalidate_quizzes_cache():
    """Limpa os caches de quizzes (listas, quiz individual e questões)."""
    local_cache.invalidate("quizzes_summary")
    local_cache.invalidate_prefix("quizzes_subject:")
    local_cache.invalidate_prefix("quiz_by_id:")
    local_cache.invalidate_prefix("quiz_questions:")
    local_cache.invalidate_prefix("quiz_for_lesson:")

def get_all_quizzes_summary():
    """Busca a lista de todos os quizzes para contagem rápida em lote sem N+1 queries."""
    if not is_db_connected(): return []

    def _fetch():
        res = safe_execute(lambda sb: sb.table("quizzes").select("id, lesson_id, title").execute())
        return res.data if res and res.data else []

    return local_cache.get_or_fetch("quizzes_summary", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def get_quizzes_for_subject(subject_id: int):
    if not is_db_connected(): return []

    def _fetch():
        try:
            lessons_res = safe_execute(lambda sb: sb.table("lessons").select("id").eq("subject_id", subject_id).execute())
            if not lessons_res or not lessons_res.data: return []
            lesson_ids = [l['id'] for l in lessons_res.data]
            if not lesson_ids: return []
            quizzes_res = safe_execute(lambda sb: sb.table("quizzes").select("id, title, lesson_id").in_("lesson_id", lesson_ids).execute())
            return quizzes_res.data if quizzes_res and quizzes_res.data else []
        except Exception as e:
            print(f"Erro ao buscar quizzes da disciplina {subject_id}: {e}")
            return []

    return local_cache.get_or_fetch(f"quizzes_subject:{subject_id}", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def get_quiz_by_id(quiz_id: int):
    if not is_db_connected(): return None

    def _fetch():
        try:
            response = supabase.table("quizzes").select("id, lesson_id, title").eq("id", quiz_id).limit(1).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Erro ao buscar quiz por ID {quiz_id}: {e}")
            return None

    return local_cache.get_or_fetch(f"quiz_by_id:{quiz_id}", _fetch, ttl=local_cache.TTL_MEDIUM)

def get_quiz_questions(quiz_id: int):
    if not is_db_connected(): return []

    def _fetch():
        try:
            response = supabase.table("quiz_questions").select("id, quiz_id, question_text, options, correct_option_index").eq("quiz_id", quiz_id).execute()
            return response.data
        except Exception as e:
            print(f"Erro ao buscar questões do quiz {quiz_id}: {e}")
            return []

    return local_cache.get_or_fetch(f"quiz_questions:{quiz_id}", _fetch, ttl=local_cache.TTL_MEDIUM, cache_empty=False)

def create_lesson(title: str, subject_id: int, description: str, video_url: str, week: str = None, full_content: str = None, objective: str = None, resources: str = None):
    """Cria uma nova aula no banco."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        data = {
            "title": title, "subject_id": subject_id,
            "description": _sanitize_text(description), "video_url": video_url
        }
        if week: data["week"] = week
        if full_content: data["full_content"] = _sanitize_text(full_content)
        if objective: data["objective"] = _sanitize_text(objective)
        if resources: data["resources"] = _sanitize_text(resources)
        
        response = safe_execute(lambda sb: sb.table("lessons").insert(data).execute())
        local_cache.invalidate("lessons_light")
        local_cache.invalidate_prefix("lessons_subject:")
        local_cache.invalidate_prefix("lessons_full:")
        local_cache.invalidate_prefix("lesson_full:")
        return response.data if response else None, None
    except Exception as e:
        return None, str(e)

def upsert_lesson(title: str, subject_id: int, description: str, video_url: str, week: str = None, full_content: str = None, objective: str = None, resources: str = None):
    """Cria ou atualiza uma aula. Retorna o ID da aula."""
    if not is_db_connected(): return None
    try:
        lesson_data = {
            "title": title,
            "subject_id": subject_id,
            "description": _sanitize_text(description),
            "video_url": video_url
        }
        if week: lesson_data["week"] = week
        if full_content: lesson_data["full_content"] = _sanitize_text(full_content)
        if objective: lesson_data["objective"] = _sanitize_text(objective)
        if resources: lesson_data["resources"] = _sanitize_text(resources)

        # on_conflict usa as colunas com a constraint UNIQUE para fazer o upsert
        response = safe_execute(lambda sb: sb.table("lessons").upsert(lesson_data, on_conflict="subject_id,title").execute())
        local_cache.invalidate("lessons_light")
        local_cache.invalidate_prefix("lessons_subject:")
        local_cache.invalidate_prefix("lessons_full:")
        local_cache.invalidate_prefix("lesson_full:")
        return response.data[0]['id'] if response and response.data else None
    except Exception as e:
        print(f"Erro ao fazer upsert da aula '{title}': {e}")
        return None

def update_lesson_plan_fields(lesson_id: int, objective: str = None, resources: str = None, full_content: str = None, week: str = None):
    """Atualiza as colunas de plano da aula (objective, resources, full_content, week)."""
    if not is_db_connected(): return None, "Offline"
    try:
        update_data = {}
        if objective is not None: update_data["objective"] = _sanitize_text(objective)
        if resources is not None: update_data["resources"] = _sanitize_text(resources)
        if full_content is not None: update_data["full_content"] = _sanitize_text(full_content)
        if week is not None: update_data["week"] = week

        if not update_data:
            return True, None

        res = safe_execute(lambda sb: sb.table("lessons").update(update_data).eq("id", lesson_id).execute())
        local_cache.invalidate("lessons_light")
        local_cache.invalidate_prefix("lessons_subject:")
        local_cache.invalidate_prefix("lessons_full:")
        local_cache.invalidate_prefix("lesson_full:")
        return True, None
    except Exception as e:
        return None, str(e)

def delete_lesson(lesson_id: int):
    """Remove uma aula do banco de dados."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        # Remove dependências manualmente para evitar erro de Foreign Key (caso falte CASCADE)
        supabase.table("forum_posts").delete().eq("lesson_id", lesson_id).execute()
        
        quizzes_res = supabase.table("quizzes").select("id").eq("lesson_id", lesson_id).execute()
        if quizzes_res.data:
            quiz_ids = [q['id'] for q in quizzes_res.data]
            if quiz_ids:
                supabase.table("quiz_questions").delete().in_("quiz_id", quiz_ids).execute()
                supabase.table("quizzes").delete().in_("id", quiz_ids).execute()
        response = supabase.table("lessons").delete().eq("id", lesson_id).execute()
        local_cache.invalidate("lessons_light")
        local_cache.invalidate_prefix("lessons_subject:")
        local_cache.invalidate_prefix("lessons_full:")
        local_cache.invalidate_prefix("lesson_full:")
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def is_generic_quiz_title(title: str) -> bool:
    """
    Detecta títulos genéricos de quiz gerados pelo template da IA (não identificam a aula).
    Necessário porque o gerador antigo produzia títulos idênticos para todas as aulas,
    o que fazia um único quiz respondido marcar todos os outros como concluídos.
    """
    if not title:
        return True
    norm = unicodedata.normalize('NFKD', str(title)).encode('ascii', 'ignore').decode('ascii').lower()
    norm = re.sub(r'[^a-z0-9]', '', norm)
    if norm in ("quiz", "quiztesteseuconhecimento", "quizquiztesteseuconhecimento"):
        return True
    if "testeseuconhecimento" in norm:
        return True
    if "perguntasmultiplaescolha" in norm:
        return True
    if "quiz" in norm and "perguntas" in norm and "escolha" in norm:
        return True
    return False

def delete_quizzes_for_lesson(lesson_id: int):
    """Remove todos os quizzes (e suas questões) vinculados a uma aula."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        quizzes_res = supabase.table("quizzes").select("id").eq("lesson_id", lesson_id).execute()
        quiz_ids = [q['id'] for q in (quizzes_res.data or [])]
        if quiz_ids:
            supabase.table("quiz_questions").delete().in_("quiz_id", quiz_ids).execute()
            supabase.table("quizzes").delete().in_("id", quiz_ids).execute()
            _invalidate_quizzes_cache()
        return quiz_ids, None
    except Exception as e:
        return None, str(e)

def update_quiz_title(quiz_id: int, title: str):
    """Atualiza o título de um quiz existente."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quizzes").update({"title": title}).eq("id", quiz_id).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def create_quiz(lesson_id: int, title: str):
    """Cria um novo quiz associado a uma aula."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quizzes").insert({"lesson_id": lesson_id, "title": title}).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def create_quiz_question(quiz_id: int, question_text: str, options: list, correct_index: int):
    """Cria uma nova questão para um quiz."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quiz_questions").insert({
            "quiz_id": quiz_id, "question_text": question_text, "options": options, "correct_option_index": correct_index
        }).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def delete_quiz_question(question_id: int):
    """Remove uma questão de quiz do banco de dados."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quiz_questions").delete().eq("id", question_id).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_all_quiz_questions():
    if not is_db_connected(): return []
    try:
        response = supabase.table('quiz_questions').select('*').execute()
        return response.data if response.data else []
    except Exception as e:
        print(f"Erro ao buscar todas as questões de quiz: {e}")
        return []

def update_quiz_question_options(question_id: int, new_options: list):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quiz_questions").update({"options": new_options}).eq("id", question_id).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

def update_quiz_question_correct_index(question_id: int, correct_index: int):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("quiz_questions").update({"correct_option_index": correct_index}).eq("id", question_id).execute()
        _invalidate_quizzes_cache()
        return response.data, None
    except Exception as e:
        return None, str(e)

# --- Funções de Avaliações (MN1, MN2, MN3, RM) ---

def get_assessments_by_subject(subject_id: int):
    """Busca todas as avaliações de uma disciplina."""
    if not is_db_connected(): return []
    try:
        response = supabase.table("assessments").select("*").eq("subject_id", subject_id).order("type").execute()
        return response.data
    except Exception as e:
        print(f"Erro ao buscar avaliações: {e}")
        return []

def create_assessment(subject_id: int, type: str, title: str):
    """Cria uma nova avaliação (MN1, MN2, MN3, RM)."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("assessments").insert({
            "subject_id": subject_id, "type": type, "title": title
        }).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def update_assessment_title(assessment_id: int, new_title: str):
    """Atualiza o título (nome) de uma avaliação existente."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("assessments").update({"title": new_title}).eq("id", assessment_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_assessment_questions(assessment_id: int):
    """Busca as questões de uma avaliação."""
    if not is_db_connected(): return []
    try:
        response = supabase.table("assessment_questions").select("*").eq("assessment_id", assessment_id).order("id").execute()
        return response.data
    except Exception:
        return []

def create_assessment_question(assessment_id: int, question_text: str, question_type: str, options: list, correct_index: int):
    """Cria uma questão para avaliação (Objetiva ou Subjetiva)."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        data = {
            "assessment_id": assessment_id,
            "question_text": question_text,
            "question_type": question_type, # 'objective' ou 'subjective'
            "options": options,
            "correct_option_index": correct_index
        }

        response = supabase.table("assessment_questions").insert(data).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def delete_assessment_question(question_id: int):
    """Remove uma questão de avaliação do banco de dados."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("assessment_questions").delete().eq("id", question_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def delete_assessment(assessment_id: int):
    """Remove uma avaliação e tudo que depende dela (questões, respostas e notas dos alunos).
    Sem ON DELETE CASCADE em student_assessments/answers, a exclusão é feita na ordem:
    respostas -> submissões -> questões -> avaliação."""
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        submissions = supabase.table("student_assessments").select("id").eq("assessment_id", assessment_id).execute()
        sub_ids = [s['id'] for s in submissions.data] if submissions.data else []
        if sub_ids:
            supabase.table("student_assessment_answers").delete().in_("submission_id", sub_ids).execute()
            supabase.table("student_assessments").delete().in_("id", sub_ids).execute()
        supabase.table("assessment_questions").delete().eq("assessment_id", assessment_id).execute()
        response = supabase.table("assessments").delete().eq("id", assessment_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_all_assessments():
    if not is_db_connected(): return []
    try:
        response = supabase.table("assessments").select("*").execute()
        return response.data if response.data else []
    except Exception as e:
        return []

def get_all_assessment_questions():
    if not is_db_connected(): return []
    try:
        response = supabase.table("assessment_questions").select("*").execute()
        return response.data if response.data else []
    except Exception as e:
        return []

def update_assessment_question_options(question_id: int, new_options: list):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("assessment_questions").update({"options": new_options}).eq("id", question_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def update_assessment_question_correct_index(question_id: int, correct_index: int):
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        response = supabase.table("assessment_questions").update({"correct_option_index": correct_index}).eq("id", question_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_all_quiz_questions_for_subject(subject_id: int, assessment_type: str = None, workload: int = 40, scope_mode: str = 'auto', start_lesson: int = None, end_lesson: int = None):
    """Busca questões de quizzes filtradas pelo tipo de avaliação (MN1, MN2, etc)."""
    if not is_db_connected(): return []
    try:
        lessons_res = supabase.table("lessons").select("id, title").eq("subject_id", subject_id).order("id").execute()
        all_lessons = lessons_res.data
        
        if not all_lessons: return []

        target_lessons = []
        if scope_mode == 'manual' and start_lesson is not None and end_lesson is not None:
            for lesson in all_lessons:
                title = lesson.get('title', '')
                match = re.search(r'Aula\s*(\d+)', title, re.IGNORECASE)
                if match:
                    lesson_num = int(match.group(1))
                    if start_lesson <= lesson_num <= end_lesson:
                        target_lessons.append(lesson)
        else:
            lessons_per_week = 10 if workload == 80 else 8
            mn1_limit = lessons_per_week * 2
            mn2_start = mn1_limit
            mn2_limit = mn2_start + (lessons_per_week * 2)
            if assessment_type == 'MN1':
                target_lessons = all_lessons[:mn1_limit]
            elif assessment_type == 'MN2':
                target_lessons = all_lessons[mn2_start:mn2_limit]
            else:
                target_lessons = all_lessons

        if not target_lessons: target_lessons = all_lessons
        if not target_lessons: return []
        lesson_ids = [l['id'] for l in target_lessons]
        quizzes_res = supabase.table("quizzes").select("id").in_("lesson_id", lesson_ids).execute()
        quiz_ids = [q['id'] for q in quizzes_res.data] if quizzes_res.data else []
        if not quiz_ids: return []
        questions_res = supabase.table("quiz_questions").select("*").in_("quiz_id", quiz_ids).execute()
        return questions_res.data
    except Exception as e:
        print(f"Erro ao buscar banco de questões: {e}")
        return []

# --- Funções de Submissão e Controle de Avaliações ---
def get_user_progress_stats(username: str):
    if not is_db_connected(): return {"lessons": 0, "quizzes": 0, "forum": 0}
    history = get_user_history(username)

    # Título -> id, para logs de quiz sem quiz_id (títulos são únicos por aula)
    try:
        all_quizzes = get_all_quizzes_summary()
        _counts = {}
        for q in all_quizzes:
            _counts[q['title']] = _counts.get(q['title'], 0) + 1
        title_to_id = {q['title']: q['id'] for q in all_quizzes if _counts.get(q['title']) == 1}
    except Exception:
        title_to_id = {}

    unique_lessons = set()
    unique_quizzes = set()
    forum_posts = 0
    for item in history:
        act = item.get('activity', '')
        if act.startswith("Acessou a aula:"):
            unique_lessons.add(act)
        elif act.startswith("Concluiu Quiz:"):
            match_qid = re.search(r'\| quiz_id:(\d+)', act)
            if match_qid:
                unique_quizzes.add(f"id:{match_qid.group(1)}")
            else:
                title = act.split('|')[0].replace("Concluiu Quiz:", "").rsplit('(', 1)[0].strip()
                mapped = title_to_id.get(title)
                if mapped is not None:
                    unique_quizzes.add(f"id:{mapped}")
        elif "mensagem no fórum" in act:
            forum_posts += 1
    return {"lessons": len(unique_lessons), "quizzes": len(unique_quizzes), "forum": forum_posts}

def get_student_completion_stats(username: str, subject_id: int = None):
    """Contagens e percentuais de quizzes e fóruns concluídos pelo aluno."""
    if not is_db_connected():
        return {"quiz_done": 0, "quiz_total": 0, "quiz_pct": 0, "forum_done": 0, "forum_total": 0, "forum_pct": 0}

    key = f"completion_stats:{username}:{subject_id if subject_id is not None else 'all'}"
    return local_cache.get_or_fetch(
        key, lambda: _compute_completion_stats(username, subject_id), ttl=local_cache.TTL_SHORT
    )

def _compute_completion_stats(username: str, subject_id: int = None):
    empty = {"quiz_done": 0, "quiz_total": 0, "quiz_pct": 0, "forum_done": 0, "forum_total": 0, "forum_pct": 0}
    if not is_db_connected():
        return empty

    if subject_id:
        subject_ids = [int(subject_id)]
    else:
        enrollment = get_user_enrollment(username)
        if not enrollment:
            return empty
        subjects = get_subjects_for_class(enrollment['class_id'])
        subject_ids = [s['id'] for s in subjects if s.get('is_active', True)]
    if not subject_ids:
        return empty

    total_lessons = 0
    quiz_lesson_ids = set()
    quiz_id_to_lesson = {}
    for sid in subject_ids:
        total_lessons += len(get_lessons_for_subject(sid))
        for quiz in get_quizzes_for_subject(sid):
            lesson_id = quiz.get('lesson_id')
            if lesson_id is None:
                continue
            quiz_id_to_lesson[quiz['id']] = lesson_id
            quiz_lesson_ids.add(lesson_id)

    completed_quiz_ids = set()
    for item in get_user_history(username):
        act = item.get('activity', '')
        if not act.startswith("Concluiu Quiz:"):
            continue
        match_sid = re.search(r'\| subject_id:(\d+)', act)
        if match_sid and int(match_sid.group(1)) not in subject_ids:
            continue
        match_qid = re.search(r'\| quiz_id:(\d+)', act)
        if match_qid:
            qid = int(match_qid.group(1))
            if qid in quiz_id_to_lesson:
                completed_quiz_ids.add(qid)

    completed_lessons = {quiz_id_to_lesson[qid] for qid in completed_quiz_ids}
    quiz_total = len(quiz_lesson_ids)
    quiz_done = min(len(completed_lessons), quiz_total)

    user_data = get_user(username)
    user_name = (user_data or {}).get('name') or username
    forum_by_subject = get_user_forum_lessons_by_subject(user_name) or {}
    forum_done = 0
    for sid in subject_ids:
        try:
            forum_done += int(forum_by_subject.get(sid, forum_by_subject.get(str(sid), 0)) or 0)
        except (TypeError, ValueError):
            pass
    forum_total = total_lessons
    forum_done = min(forum_done, forum_total)

    return {
        "quiz_done": quiz_done,
        "quiz_total": quiz_total,
        "quiz_pct": round(100 * quiz_done / quiz_total) if quiz_total else 0,
        "forum_done": forum_done,
        "forum_total": forum_total,
        "forum_pct": round(100 * forum_done / forum_total) if forum_total else 0,
    }

def get_student_submission(username: str, assessment_id: int):
    """Verifica se o aluno já realizou a avaliação."""
    if not is_db_connected(): return None
    try:
        res = supabase.table("student_assessments").select("id, assessment_id, user_username, score, status, submitted_at").eq("user_username", username).eq("assessment_id", assessment_id).execute()
        return res.data[0] if res.data else None
    except Exception:
        return None

def get_student_submissions(username: str, assessment_id: int):
    if not is_db_connected(): return []
    try:
        res = supabase.table("student_assessments").select("id, assessment_id, user_username, score, status, submitted_at").eq("user_username", username).eq("assessment_id", assessment_id).order("submitted_at", desc=True).execute()
        return res.data
    except Exception as e:
        print(f"Erro ao buscar submissoes do aluno: {e}")
        return []

def get_student_assessment_results(username: str, subject_ids: list):
    """Busca todas as avaliacoes e submissoes do aluno para um conjunto de disciplinas."""
    if not is_db_connected(): return []
    try:
        # Busca todas as avaliacoes das disciplinas
        assessments_res = supabase.table("assessments").select("*").in_("subject_id", subject_ids).order("type").execute()
        if not assessments_res.data: return []

        # Busca todas as submissoes do aluno
        submissions_res = supabase.table("student_assessments").select("assessment_id, score, status, submitted_at").eq("user_username", username).execute()
        submissions = {s['assessment_id']: s for s in (submissions_res.data or [])}

        # Monta o resultado
        results = []
        for a in assessments_res.data:
            sub = submissions.get(a['id'])
            results.append({
                'assessment_id': a['id'],
                'subject_id': a['subject_id'],
                'type': a['type'],
                'title': a.get('title', a['type']),
                'score': sub.get('score') if sub else None,
                'status': sub.get('status') if sub else 'pending',
                'submitted_at': sub.get('submitted_at') if sub else None
            })
        return results
    except Exception as e:
        print(f"Erro ao buscar resultados: {e}")
        return []

def submit_assessment(username: str, assessment_id: int, answers: list, final_score: float = None):
    """
    Salva a submissão da prova.
    answers: lista de dicts {'question_id': int, 'type': str, 'value': ...}
    """
    if not is_db_connected(): return None, "Offline"
    try:
        # 1. Criar a submissão pai
        sub_res = supabase.table("student_assessments").insert({
            "user_username": username,
            "assessment_id": assessment_id,
            "status": "submitted",
            "score": final_score # Adiciona a nota final aqui
        }).execute()
        
        if not sub_res.data:
            return None, "Erro ao criar registro de submissão."
            
        submission_id = sub_res.data[0]['id']
        
        # 2. Inserir as respostas
        answers_data = []
        for ans in answers:
            entry = {
                "submission_id": submission_id,
                "question_id": ans['question_id'],
                "selected_option_index": ans.get('value'), # Para objetivas
                "answer_text": ans.get('text'),            # Para subjetivas
                "answer_link": ans.get('link')             # Para subjetivas
            }
            answers_data.append(entry)
            
        supabase.table("student_assessment_answers").insert(answers_data).execute()
        return True, None
    except Exception as e:
        return None, str(e)

def simulate_student_activities(username: str, subject_id: int = None):
    """Simula a conclusão das aulas e quizzes (todas ou de uma disciplina)."""
    if not is_db_connected(): return None, "Offline"
    try:
        if subject_id is not None:
            lessons = get_lessons_for_subject(subject_id)
        else:
            lessons = get_lessons()
        if not lessons:
            return None, "Nenhuma aula encontrada para simular."
        history_entries = []
        # Simula acesso às aulas e quizzes (com subject_id/quiz_id no log)
        for lesson in lessons:
            sid = lesson.get('subject_id')
            sufixo = f" | subject_id:{sid}" if sid is not None else ""
            history_entries.append({"username": username, "activity": f"Acessou a aula: {lesson['title']}{sufixo}"})
            quiz = get_quiz_for_lesson(lesson['id'])
            if quiz:
                sufixo_q = sufixo + f" | quiz_id:{quiz['id']}"
                history_entries.append({"username": username, "activity": f"Concluiu Quiz: {quiz['title']} (2/2){sufixo_q}"})
        # Simula 15 posts no fórum para garantir liberação
        for _ in range(15):
            history_entries.append({"username": username, "activity": "Enviou mensagem no fórum"})

        supabase.table("user_history").insert(history_entries).execute()
        local_cache.invalidate(f"user_history:{username}")
        local_cache.invalidate_prefix(f"student_score:{username}:")
        local_cache.invalidate_prefix(f"completion_stats:{username}:")
        return True, None
    except Exception as e:
        return None, str(e)

def reset_student_data(username: str):
    """Zera o histórico, submissões e respostas de avaliações de um aluno."""
    if not is_db_connected(): return None, "Offline"
    try:
        supabase.table("user_history").delete().eq("username", username).execute()
        local_cache.invalidate(f"user_history:{username}")
        local_cache.invalidate_prefix(f"student_score:{username}:")

        submissions_res = supabase.table("student_assessments").select("id").eq("user_username", username).execute()
        if submissions_res.data:
            submission_ids = [s['id'] for s in submissions_res.data]
            supabase.table("student_assessment_answers").delete().in_("submission_id", submission_ids).execute()
            supabase.table("student_assessments").delete().in_("id", submission_ids).execute()
        return True, None
    except Exception as e:
        return None, str(e)

def get_assessment_submissions_with_users(assessment_id: int):
    if not is_db_connected(): return []
    try:
        # Supabase permite join na query se as chaves estrangeiras estiverem certas
        # Sintaxe: tabela!fk(colunas)
        response = supabase.table("student_assessments")\
            .select("*, app_users!inner(name, ra)")\
            .eq("assessment_id", assessment_id)\
            .execute()
        return response.data
    except Exception as e:
        print(f"Erro ao buscar submissões: {e}")
        return []

def get_submission_answers(submission_id: int):
    """Busca as respostas de uma submissão específica."""
    if not is_db_connected(): return []
    try:
        response = supabase.table("student_assessment_answers").select("*").eq("submission_id", submission_id).execute()
        return response.data
    except Exception:
        return []

def update_submission_score(submission_id: int, new_score: float):
    """Atualiza a nota final de uma submissão."""
    if not is_db_connected(): return None, "Offline"
    try:
        response = supabase.table("student_assessments").update({"score": new_score}).eq("id", submission_id).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def upsert_assessment_score(username: str, assessment_id: int, score: float):
    """Cria ou atualiza a nota de um aluno em uma avaliação.

    Usado pela pontuação de seminário: se o aluno ainda não tiver submissão,
    cria uma com status 'graded'; se já tiver, atualiza a mais recente.
    """
    if not is_db_connected(): return None, "Banco de dados não conectado"
    try:
        existing = supabase.table("student_assessments")\
            .select("id")\
            .eq("user_username", username)\
            .eq("assessment_id", assessment_id)\
            .order("submitted_at", desc=True)\
            .limit(1)\
            .execute()
        if existing.data:
            sub_id = existing.data[0]['id']
            response = supabase.table("student_assessments").update({"score": score}).eq("id", sub_id).execute()
            return response.data, None
        response = supabase.table("student_assessments").insert({
            "user_username": username,
            "assessment_id": assessment_id,
            "status": "graded",
            "score": score,
        }).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

# --- Funções de Cronogramas (Gerador de Aulas) ---
def create_schedule(subject_id: int, content: str):
    """Salva um texto de cronograma para uma disciplina."""
    if not is_db_connected(): return None, "Offline"
    try:
        response = supabase.table("schedules").insert({"subject_id": subject_id, "content": content}).execute()
        return response.data, None
    except Exception as e:
        return None, str(e)

def get_latest_schedule(subject_id: int):
    """Busca o último cronograma salvo para a disciplina."""
    if not is_db_connected(): return None
    try:
        response = supabase.table("schedules").select("content").eq("subject_id", subject_id).order("created_at", desc=True).limit(1).execute()
        return response.data[0]['content'] if response.data else None
    except Exception:
        return None

def import_school_structure(text: str):
    """Processa um texto no formato Escola.txt e popula o banco."""
    if not is_db_connected(): return False, "Banco de dados não conectado"
    
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    if len(lines) < 2:
        return False, "Formato inválido. Mínimo necessário: Nome da Escola e GRE."

    logs = []
    try:
        # 1. Processar a Escola
        school_name = lines[0]
        school_gre = lines[1].split(':')[1].strip() if ':' in lines[1] else lines[1]
        
        school_id = upsert_school(name=school_name, gre=school_gre)
        if not school_id:
            return False, "Falha ao criar/atualizar escola."
        logs.append(f"✅ Escola processada: {school_name}")

        # 2. Processar Turmas e Disciplinas
        i = 2
        while i < len(lines):
            if (i + 1 < len(lines)) and lines[i+1].startswith("Código da Turma:"):
                class_name = lines[i]
                class_code = lines[i+1].split(":")[1].strip()
                class_id = upsert_class(name=class_name, code=class_code, school_id=school_id)
                if class_id:
                    logs.append(f"  🏫 Turma: {class_name}")
                    j = i + 2
                    while j < len(lines):
                        if (j + 1 >= len(lines)) or not lines[j+1].startswith("Código da Turma:"):
                            subject_name = lines[j]
                            subject_id = upsert_subject(name=subject_name)
                            if subject_id:
                                link_subject_to_class(class_id=class_id, subject_id=subject_id)
                                logs.append(f"    📘 Disciplina: {subject_name}")
                            j += 1
                        else: break
                    i = j
                else: i += 1
            else: i += 1
        return True, "\n".join(logs)
    except Exception as e:
        return False, str(e)


# --- Funcoes de Email ---

def send_email_with_attachment(to_email: str, subject: str, html_content: str, filename: str = None):
    """
    Envia um email com conteudo HTML e opcionalmente um anexo.
    Requer configuracao SMTP via variaveis de ambiente:
    - SMTP_HOST: servidor SMTP (ex: smtp.gmail.com)
    - SMTP_PORT: porta (ex: 587)
    - SMTP_USER: usuario/email remetente
    - SMTP_PASS: senha ou App Password
    """
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    smtp_host = os.environ.get("SMTP_HOST", "")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER", "")
    smtp_pass = os.environ.get("SMTP_PASS", "")

    if not all([smtp_host, smtp_user, smtp_pass]):
        return False, "Configuracao SMTP nao encontrada. Defina SMTP_HOST, SMTP_USER e SMTP_PASS."

    try:
        msg = MIMEMultipart()
        msg['From'] = smtp_user
        msg['To'] = to_email
        msg['Subject'] = subject

        # Corpo do email em HTML
        msg.attach(MIMEText(html_content, 'html', 'utf-8'))

        # Anexo (HTML da prova)
        if filename and html_content:
            attachment = MIMEText(html_content, 'html', 'utf-8')
            attachment.add_header('Content-Disposition', f'attachment; filename="{filename}"')
            msg.attach(attachment)

        # Conexao SMTP
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

        return True, None
    except Exception as e:
        return False, str(e)
