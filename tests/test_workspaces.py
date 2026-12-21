import os
import sqlite3

import pytest

from services import workspaces


def _db(path, valor):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE app_users (username TEXT)")
    con.execute("INSERT INTO app_users VALUES (?)", (valor,))
    con.commit()
    con.close()


@pytest.fixture
def ws_root(tmp_path, monkeypatch):
    root = tmp_path / "workspaces"
    monkeypatch.setattr(workspaces, "ROOT", str(root))
    for k in workspaces._ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    yield root
    for k in workspaces._ENV_KEYS:
        os.environ.pop(k, None)


def test_criar_ativar_voltar_e_remover(ws_root, tmp_path, monkeypatch):
    d2026 = tmp_path / "backup_2026.db"
    d2027 = tmp_path / "atual_2027.db"
    _db(d2026, "u2026")
    _db(d2027, "u2027")

    m26 = workspaces.criar("Ano 2026", ano=2026, origem_db=str(d2026))
    m27 = workspaces.criar("Ano 2027", ano=2027, origem_db=str(d2027))
    assert m26["id"] != m27["id"]
    assert {w["nome"] for w in workspaces.listar()} == {"Ano 2026", "Ano 2027"}

    workspaces.ativar(m26["id"])
    assert workspaces.ativo() == m26["id"]
    assert os.environ["SYSAVA_DB_MODE"] == "local"
    assert os.environ["SYSAVA_SQLITE_PATH"].endswith(m26["id"] + "\\escola_ativa.db")

    workspaces.ativar(m27["id"])
    assert workspaces.ativo() == m27["id"]
    assert os.environ["SYSAVA_SQLITE_PATH"].endswith(m27["id"] + "\\escola_ativa.db")

    workspaces.ativar(None)
    assert workspaces.ativo() is None
    assert "SYSAVA_SQLITE_PATH" not in os.environ
    assert "SYSAVA_DB_MODE" not in os.environ

    workspaces.ativar(m26["id"])
    workspaces.remover(m26["id"])
    assert workspaces.ativo() is None
    assert not (ws_root / m26["id"]).exists()


def test_aplicar_ativo_reaplica_no_boot(ws_root, tmp_path, monkeypatch):
    db = tmp_path / "ano.db"
    _db(db, "x")
    meta = workspaces.criar("2026", ano=2026, origem_db=str(db))
    workspaces.ativar(meta["id"])
    os.environ.pop("SYSAVA_SQLITE_PATH", None)
    os.environ.pop("SYSAVA_DB_MODE", None)

    workspaces.aplicar_ativo()
    assert os.environ["SYSAVA_DB_MODE"] == "local"
    assert workspaces.ativo() == meta["id"]
    assert os.environ["SYSAVA_SQLITE_PATH"].endswith(meta["id"] + "\\escola_ativa.db")



def test_contexto_drive_e_supabase_por_workspace(ws_root, tmp_path):
    db = tmp_path / "ano.db"
    _db(db, "x")
    sa = '{"client_email": "prof@proj.iam.gserviceaccount.com", "private_key": "k"}'
    meta = workspaces.criar(
        "Prof A", ano=2027, origem_db=str(db),
        drive_folder_id="pastaA", drive_sa_json=sa,
        supabase_url="https://a.supabase.co", supabase_key="keyA")
    assert meta["db_mode"] == "auto"
    workspaces.ativar(meta["id"])
    assert os.environ["SYSAVA_DB_MODE"] == "auto"
    assert os.environ["SYSAVA_DRIVE_FOLDER_ID"] == "pastaA"
    assert os.environ["SYSAVA_SUPABASE_URL"] == "https://a.supabase.co"
    assert os.environ["SYSAVA_SUPABASE_KEY"] == "keyA"
    assert os.path.isfile(os.environ["SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE"])

    from services import drive_storage
    assert drive_storage.get_folder_id() == "pastaA"
    assert drive_storage.load_service_account_info()["client_email"].startswith("prof@")

    workspaces.atualizar_contexto(
        meta["id"], drive_folder_id="pastaB", drive_sa_json=None,
        supabase_url="", supabase_key="", db_mode="local")
    assert os.environ["SYSAVA_DB_MODE"] == "local"
    assert os.environ["SYSAVA_DRIVE_FOLDER_ID"] == "pastaB"
    assert "SYSAVA_SUPABASE_URL" not in os.environ
    assert "SYSAVA_SUPABASE_KEY" not in os.environ
    assert os.path.isfile(os.environ["SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE"])

    workspaces.atualizar_contexto(
        meta["id"], drive_folder_id="pastaB", drive_sa_json="",
        supabase_url="", supabase_key="", db_mode="local")
    assert "SYSAVA_DRIVE_SERVICE_ACCOUNT_FILE" not in os.environ

    workspaces.ativar(None)
    for k in workspaces._ENV_KEYS:
        assert k not in os.environ
