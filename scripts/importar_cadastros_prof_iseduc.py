#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Importa o pacote de cadastros do prof_iseduc no SysAva (dry-run por padrão).

Uso:
    python scripts/importar_cadastros_prof_iseduc.py --file cadastros.zip
    python scripts/importar_cadastros_prof_iseduc.py --file cadastros.zip --apply
    python scripts/importar_cadastros_prof_iseduc.py --file cadastros.zip --apply --no-professor
"""
import argparse
import json
import os
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(project_root, ".env"))

# db.py importa streamlit e lê st.secrets; fora do Streamlit usamos .env.
try:
    import streamlit as st

    class _MockSecrets(dict):
        def __getitem__(self, key):
            return os.environ.get(key)

    st.secrets = _MockSecrets()
except Exception:
    pass

from services import database as db  # noqa: E402
from services import cadastros_prof_iseduc as cad  # noqa: E402


def _imprimir_plano(plano: dict) -> None:
    print("=" * 66)
    print("  IMPORTACAO DE CADASTROS prof_iseduc -> SysAva")
    print("=" * 66)
    if not plano.get("ok"):
        for e in plano.get("erros") or []:
            print("  ERRO:", e)
        return
    esc = plano.get("escola") or {}
    print(f"  Escola      : {esc.get('nome')} ({esc.get('acao')})")
    prof = plano.get("professor") or {}
    print(f"  Professor   : {prof.get('nome') or '-'} (RA {prof.get('ra') or '-'}) -> {prof.get('acao')}")
    for a in plano.get("alertas") or []:
        print("  ALERTA:", a)
    r = plano.get("resumo") or {}
    print(f"  Turmas      : {r.get('turmas')} ({r.get('turmas_novas')} nova(s), {r.get('turmas_existentes')} existente(s))")
    print(f"  Disciplinas : {r.get('disciplinas')} ({r.get('disciplinas_novas')} nova(s), {r.get('disciplinas_existentes')} existente(s))")
    print(f"  Alunos      : {r.get('alunos')} ({r.get('alunos_novos')} novo(s), {r.get('alunos_existentes')} existente(s))")
    print(f"  Matrículas  : {r.get('matriculas_novas')} nova(s) a criar")
    print("-" * 66)
    for t in plano.get("turmas") or []:
        print(f"  Turma {t.get('codigo')}: {t.get('nome')} [{t.get('acao')}]")
    for d in plano.get("disciplinas") or []:
        extra = f" -> {d.get('nome_existente')}" if d.get("nome_existente") else ""
        print(f"    Disciplina: {d.get('nome')} [{d.get('acao')}]{extra}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa cadastros do prof_iseduc no SysAva")
    parser.add_argument("--file", required=True, help="Pacote .zip ou .json")
    parser.add_argument("--apply", action="store_true", help="Grava no banco (padrão: dry-run)")
    parser.add_argument("--no-professor", action="store_true", help="Não cria conta de professor")
    parser.add_argument("--json", action="store_true", help="Saída em JSON")
    args = parser.parse_args()

    if not db.is_db_connected():
        print("[ERRO] Banco de dados não conectado (verifique SUPABASE_URL/KEY).")
        return 1
    try:
        dados = cad.ler_pacote(args.file)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERRO] {exc}")
        return 1

    resultado = cad.importar_pacote(
        dados, aplicar=bool(args.apply), criar_professor=not args.no_professor)

    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2, default=str))
    else:
        _imprimir_plano(resultado)
        for linha in resultado.get("log") or []:
            print("  " + linha)
        if resultado.get("aplicado"):
            print("[OK] Importação aplicada." if resultado.get("ok") else "[ERRO] Importação com erros.")
        else:
            print("[DRY-RUN] Nada foi gravado. Use --apply para aplicar.")
    return 0 if resultado.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
