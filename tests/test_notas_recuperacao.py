import json
import sqlite3
from pathlib import Path

from services import notas_recuperacao as rec


def _assess(aid, sid, tipo, titulo):
    return {"id": aid, "subject_id": sid, "type": tipo, "title": titulo}


def _sub(aid, ra, score, when="2026-12-16T10:00:00+00:00"):
    return {"assessment_id": aid, "user_username": ra, "score": score,
            "status": "submitted", "submitted_at": when}


def _scores_base():
    return {
        "students_data": {
            "111": {
                "name": "ANA",
                "subjects": {
                    "10": {
                        "T1": {"N1": 0.0, "N2": 7.0, "N3": 0.0},
                        "T2": {"N1": 0.0, "N2": 0.0, "N3": 0.0},
                    }
                },
            }
        }
    }


def test_detecta_recuperacao_e_trimestres():
    assert rec.eh_recuperacao(_assess(1, 10, "RM", "RECUPERAÇÃO_T1"))
    assert rec.eh_recuperacao(_assess(2, 10, "Outros", "RECUPERA??O TRIMESTRAL (T1/T2/T3)"))
    assert not rec.eh_recuperacao(_assess(3, 10, "T1_N1", "AV1"))
    assert rec.trimestres_detectados(_assess(1, 10, "RM", "RECUPERAÇÃO_T1")) == [1]
    assert rec.trimestres_detectados(_assess(2, 10, "Outros", "RECUPERAÇÃO TRIMESTRAL (T1/T2/T3)")) == [1, 2, 3]
    assert rec.trimestres_detectados(_assess(4, 10, "RM", "RECUPERAÇÃO_POO")) == []
    assert rec.trimestres_detectados(_assess(5, 10, "RM", "RECUPERAÇÃO TRIMESTRAL")) == [1, 2, 3]


def test_nota_minima_e_melhor_tentativa():
    assert rec.nota_recuperacao(5.9) is None
    assert rec.nota_recuperacao(6.0) == 6.0
    assert rec.nota_recuperacao("9,5") == 9.5
    assert rec.nota_recuperacao(10.1) is None
    sug = rec.montar_sugestao_recuperacao(
        _assess(92, 7, "Outros", "RECUPERAÇÃO TRIMESTRAL (T1/T2/T3)"),
        [_sub(92, "111", 4.0, "2026-12-16T10:00:00+00:00"),
         _sub(92, "111", 9.0, "2026-12-16T10:39:00+00:00"),
         _sub(92, "222", 5.5, "2026-12-16T10:40:00+00:00")],
    )
    assert sug["alunos"]["111"]["nota"] == 9.0
    assert sug["alunos"]["111"]["tentativas"] == 2
    assert sug["descartados"]["222"] == 5.5
    assert sug["requer_confirmacao"] is True
    assert sug["trimestres_detectados"] == [1, 2, 3]


def test_recuperacao_nao_sobrescreve_e_pede_confirmacao():
    data = _scores_base()
    data["students_data"]["111"]["subjects"]["10"]["T1"]["RPT"] = 8.0
    sug = rec.montar_sugestao_recuperacao(
        _assess(91, 10, "RM", "RECUPERAÇÃO_T1"),
        [_sub(91, "111", 9.0)],
    )
    pendente = rec.montar_sugestao_recuperacao(
        _assess(92, 10, "Outros", "RECUPERAÇÃO TRIMESTRAL (T1/T2/T3)"),
        [_sub(92, "111", 10.0)],
    )
    rel = rec.aplicar_recuperacoes(data, [sug, pendente])
    assert rel["pendentes"] and rel["pendentes"][0]["assessment_id"] == 92
    assert data["students_data"]["111"]["subjects"]["10"]["T1"]["RPT"] == 8.0
    assert "RPT" not in data["students_data"]["111"]["subjects"]["10"]["T2"]

    rel2 = rec.aplicar_recuperacoes(
        data, [pendente],
        trimestres_por_avaliacao={"92": [1, 2, 3]},
    )
    assert rel2["pendentes"] == []
    assert data["students_data"]["111"]["subjects"]["10"]["T1"]["RPT"] == 8.0
    assert data["students_data"]["111"]["subjects"]["10"]["T2"]["RPT"] == 10.0
    assert data["students_data"]["111"]["subjects"]["10"]["T3"]["RPT"] == 10.0
    assert rel2["preservadas"] == 1
    assert rel2["aplicadas"] == 2


def test_notas_regulares_mapeiam_e_preservam_existentes():
    data = _scores_base()
    assessments = [
        _assess(1, 10, "T1_N1", "AV1"),
        _assess(2, 10, "T1_N2", "AV2"),
        _assess(3, 10, "T2_N3", "AV3"),
        _assess(4, 10, "Seminário", "Seminário"),
    ]
    submissions = [
        _sub(1, "111", 9.0), _sub(1, "111", 8.0, "2026-12-16T11:00:00+00:00"),
        _sub(2, "111", 10.0), _sub(3, "111", 6.5), _sub(4, "111", 10.0),
    ]
    rel = rec.sincronizar_scores(data, assessments, submissions)
    subj = data["students_data"]["111"]["subjects"]["10"]
    assert subj["T1"]["N1"] == 9.0
    assert subj["T1"]["N2"] == 7.0  # existente preservado
    assert subj["T2"]["N3"] == 6.5
    assert rel["notas"]["preservadas"] == 1
    assert rel["notas"]["aplicadas"] == 2


def test_espelho_sqlite_e_backup_json(tmp_path):
    data = _scores_base()
    data["students_data"]["111"]["subjects"]["10"]["T1"]["RPT"] = 9.0
    db_path = tmp_path / "escola_ativa.db"
    linhas = rec.espelhar_sqlite(data, db_path)
    assert linhas == 2
    con = sqlite3.connect(db_path)
    row = con.execute(
        "select n1, n2, rpt from student_scores_mirror "
        "where username='111' and subject_id='10' and trimestre='T1'"
    ).fetchone()
    con.close()
    assert row == (0.0, 7.0, 9.0)

    scores_path = tmp_path / "student_scores.json"
    scores_path.write_text('{"students_data": {}}', encoding="utf-8")
    backup = rec.salvar_scores_json(scores_path, data)
    assert backup and Path(backup).exists()
    assert json.loads(scores_path.read_text(encoding="utf-8"))["students_data"]["111"]["subjects"]["10"]["T1"]["RPT"] == 9.0

    snap = tmp_path / "avaliacoes_sysava.json"
    rec.salvar_snapshot_avaliacoes(snap, [_assess(91, 10, "RM", "RECUPERAÇÃO_T1")], [_sub(91, "111", 9.0)])
    payload = json.loads(snap.read_text(encoding="utf-8"))
    assert payload["assessments"][0]["id"] == 91
    assert payload["student_assessments"][0]["score"] == 9.0
