import json

import pytest

import sysava_paths as SP


def _criar_plugin(base, pid):
    d = base / pid
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        json.dumps({"id": pid, "nome": pid, "entrypoint": "main.py"}),
        encoding="utf-8")
    (d / "main.py").write_text("def render():\n    pass\n", encoding="utf-8")
    return d


def test_desativar_reativar_e_remover(tmp_path, monkeypatch):
    monkeypatch.setattr(SP, "PLUGINS_DIR", tmp_path)
    _criar_plugin(tmp_path, "alpha")

    assert SP.plugin_ativo("alpha")
    assert SP.manifests_plugins()[0]["_ativo"] is True
    assert SP.entrada_plugin("alpha", "main.py") is not None

    SP.set_plugin_ativo("alpha", False)
    assert not SP.plugin_ativo("alpha")
    assert SP.manifests_plugins()[0]["_ativo"] is False
    assert SP.entrada_plugin("alpha", "main.py") is None

    SP.set_plugin_ativo("alpha", True)
    assert SP.entrada_plugin("alpha", "main.py") is not None

    SP.remover_plugin("alpha")
    assert not (tmp_path / "alpha").exists()
    assert SP.manifests_plugins() == []


def test_remover_recusa_caminho_fora_de_plugins(tmp_path, monkeypatch):
    monkeypatch.setattr(SP, "PLUGINS_DIR", tmp_path / "plugins")
    (tmp_path / "plugins").mkdir()
    (tmp_path / "fora").mkdir()
    with pytest.raises(ValueError):
        SP.remover_plugin("..\\fora")


def test_contar_tabelas_sqlite(tmp_path):
    import sqlite3
    from views.backup_anual import contar_tabelas

    db = tmp_path / "b.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE app_users (id TEXT)")
    con.executemany("INSERT INTO app_users VALUES (?)", [("a",), ("b",)])
    con.execute("CREATE TABLE lessons (id TEXT)")
    con.commit()
    con.close()

    dados = contar_tabelas(str(db))
    assert dados == [{"Tabela": "Usuários", "Registros": 2},
                     {"Tabela": "Aulas", "Registros": 0}]
