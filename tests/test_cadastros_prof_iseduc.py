# -*- coding: utf-8 -*-
import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services import cadastros_prof_iseduc as cad  # noqa: E402


def _pacote():
    return {
        "schema_version": 1,
        "tipo": cad.TIPO,
        "ano_letivo": 2026,
        "professor": {"nome": "PROFESSOR TESTE", "ra": "89776542387", "perfil": "Professor(a)"},
        "escola": {"nome": "ESCOLA TESTE", "inep": "22139923", "entidade_id": "541", "gre": "21"},
        "portal": {},
        "turmas": [
            {
                "codigo": "309197",
                "nome": "TURMA A",
                "portal_name": "TURMA A",
                "disciplinas": ["DISC A", "DISC B"],
                "alunos": [{"ra": "111", "nome": "ALUNO A"}, {"ra": "222", "nome": "ALUNO B"}],
            }
        ],
    }


def test_validar_pacote_e_resumo():
    p = _pacote()
    assert cad.validar_pacote(p) == []
    assert cad.resumo_pacote(p) == {"turmas": 1, "disciplinas": 2, "alunos": 2}
    assert cad.validar_pacote({})


def test_zip_roundtrip():
    p = _pacote()
    data = cad._empacotar(p)
    assert data[:2] == b"PK"
    lido = cad.ler_pacote(data)
    assert lido["escola"]["nome"] == "ESCOLA TESTE"
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert "cadastros.json" in zf.namelist()
        assert "alunos.csv" in zf.namelist()
    assert cad.ler_pacote(json.dumps(p).encode("utf-8"))["turmas"][0]["codigo"] == "309197"


class _Query:
    def select(self, *a, **k): return self
    def eq(self, *a, **k): return self
    def execute(self):
        return SimpleNamespace(data=[])


class _Supabase:
    def table(self, nome):
        return _Query()


class _FakeDB:
    supabase = _Supabase()

    def is_db_connected(self): return True
    def get_school(self): return None
    def get_classes(self): return []
    def get_all_users(self): return []
    def get_subjects(self): return []
    def get_subject_by_name(self, nome): return None


def test_planejar_dry_run_sem_gravar(monkeypatch):
    fake = _FakeDB()
    monkeypatch.setattr(cad, "db", fake)
    plano = cad.planejar_importacao(_pacote())
    assert plano["ok"] is True
    assert plano["escola"]["acao"] == "nova"
    assert plano["resumo"]["turmas_novas"] == 1
    assert plano["resumo"]["disciplinas_novas"] == 2
    assert plano["resumo"]["alunos_novos"] == 2
    sim = cad.importar_pacote(_pacote(), aplicar=False)
    assert sim["aplicado"] is False
    assert sim["ok"] is True


def test_email_no_pacote_roundtrip():
    p = _pacote()
    p["professor"]["email"] = "prof@professor.edu.pi.gov.br"
    p["turmas"][0]["alunos"][0]["email"] = "aluno.a@aluno.edu.pi.gov.br"
    lido = cad.ler_pacote(json.dumps(p).encode("utf-8"))
    t = cad._turmas_normalizadas(lido["turmas"])[0]
    assert t["alunos"][0]["email"] == "aluno.a@aluno.edu.pi.gov.br"
    assert cad._empacotar(lido)[:2] == b"PK"


def test_norm_nome_ignora_acentos():
    from services.portal_wizard_bot import _norm_nome
    assert _norm_nome("André  Silva ") == _norm_nome("ANDRE SILVA")
