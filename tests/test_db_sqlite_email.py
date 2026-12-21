import sqlite3

from services.db_sqlite import SQLiteClient


def test_email_criado_sob_demanda_e_lido(tmp_path):
    db_file = tmp_path / "antigo.db"
    con = sqlite3.connect(db_file)
    con.execute("CREATE TABLE app_users (username TEXT PRIMARY KEY, name TEXT, ra TEXT, role TEXT, status TEXT, is_active TEXT, is_portal TEXT)")
    con.execute("INSERT INTO app_users VALUES ('111', 'Aluno', '111', 'student', 'active', '1', '1')")
    con.commit()
    con.close()

    cli = SQLiteClient(str(db_file))
    cli.table("app_users").update({"email": "a@aluno.edu.pi.gov.br"}).eq("username", "111").execute()
    res = cli.table("app_users").select("username, name, ra, email, role, status, is_active, is_portal").eq("username", "111").execute()
    assert res.data[0]["email"] == "a@aluno.edu.pi.gov.br"
