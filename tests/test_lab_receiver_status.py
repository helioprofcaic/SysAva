"""Testes da leitura/merge do lab_status.json do receiver (IS-209).

Extrai apenas as funcoes necessarias do `lab_receiver.py` (via AST), para nao
subir Flask/threads do modulo inteiro.
"""

import ast
import json
import os
import tempfile
import time
from pathlib import Path

RECEIVER = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "repo"
    / "plugins"
    / "monitor"
    / "lab_receiver.py"
)

FUNCOES = {"_read_status_unlocked", "_local_machines"}


def _carregar_funcoes():
    src = RECEIVER.read_text(encoding="utf-8")
    tree = ast.parse(src)
    corpo = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in FUNCOES]
    assert {n.name for n in corpo} == FUNCOES, "funcoes do receiver mudaram de nome"

    eventos = []
    ns = {
        "os": os,
        "json": json,
        "time": time,
        "log_event": eventos.append,
        "LIVE_CACHE": {},
        "load_data": lambda: {},
    }
    exec(compile(ast.Module(body=corpo, type_ignores=[]), str(RECEIVER), "exec"), ns)
    ns["_eventos"] = eventos
    return ns


def _temp_status(ns):
    pasta = tempfile.mkdtemp()
    ns["STATUS_FILE"] = os.path.join(pasta, "lab_status.json")
    return pasta


def test_read_status_recupera_json_corrompido():
    ns = _carregar_funcoes()
    pasta = _temp_status(ns)
    with open(ns["STATUS_FILE"], "w", encoding="utf-8") as f:
        f.write("{corrompido")

    assert ns["_read_status_unlocked"]() == {}
    assert not os.path.exists(ns["STATUS_FILE"])
    backups = [f for f in os.listdir(pasta) if f.startswith("lab_status.json.corrupt-")]
    assert len(backups) == 1
    assert any("corrompido" in e for e in ns["_eventos"])


def test_read_status_valido_e_nao_objeto():
    ns = _carregar_funcoes()
    _temp_status(ns)

    original = {"PC-1": {"timestamp": 1}}
    with open(ns["STATUS_FILE"], "w", encoding="utf-8") as f:
        json.dump(original, f)
    assert ns["_read_status_unlocked"]() == original

    with open(ns["STATUS_FILE"], "w", encoding="utf-8") as f:
        json.dump([1, 2, 3], f)
    assert ns["_read_status_unlocked"]() == {}


def test_local_machines_usa_ram_quando_arquivo_esta_vazio():
    ns = _carregar_funcoes()
    _temp_status(ns)
    ns["load_data"] = lambda: {"PC-1": {"maquina": "PC-1", "timestamp": 100, "pending_queue": []}}

    ns["LIVE_CACHE"]["PC-1"] = {"maquina": "PC-1", "timestamp": 200, "category": "Produtivo"}
    ns["LIVE_CACHE"]["PC-2"] = {"maquina": "PC-2", "timestamp": 150, "category": "Produtivo"}

    dados = ns["_local_machines"]()
    assert set(dados) == {"PC-1", "PC-2"}
    assert dados["PC-1"]["timestamp"] == 200
    assert dados["PC-1"]["pending_queue"] == []
