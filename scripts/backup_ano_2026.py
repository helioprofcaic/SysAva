#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Backup de fechamento do ano letivo (Florestan).

Essencial (padrao):
  - banco/  -> backup limpo do SQLite (backup_clean.py: backup_clean.db + dump JSONL + manifest)
  - plugins/ -> JSONs de notas, frequencia, registros, grade, monitor (config)
  - fichas/ -> PDFs das fichas + rendimento_consolidado.json/html
  - LEIA-ME.txt + manifest.json
  - .zip final

Opcional:
  --com-turmas     inclui data/Turmas (materiais, ~600 MB)
  --com-monitor    inclui data/repo/plugins/monitor/.atividades (backups dos alunos)
  --sem-zip        nao gera o .zip

Nao inclui segredos (.env/secrets).
"""
import argparse
import glob
import importlib.util
import json
import os
import shutil
import sys
from datetime import datetime

_ROOT_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    import sysava_paths as _SP
    ROOT = str(_SP.RUNTIME_DIR)
    RESOURCES_DIR = str(_SP.RESOURCES_DIR)
except Exception:
    _SP = None
    ROOT = _ROOT_SRC
    RESOURCES_DIR = _ROOT_SRC
DEST_BASE = os.path.join(ROOT, "data", "backups")


def _achar_backup_clean():
    for base in (os.path.dirname(os.path.abspath(__file__)),
                 os.path.join(RESOURCES_DIR, "scripts"),
                 os.path.join(ROOT, "scripts")):
        p = os.path.join(base, "backup_clean.py")
        if os.path.isfile(p):
            return p
    raise FileNotFoundError("backup_clean.py nao encontrado (scripts/).")


def _carregar_backup_clean():
    p = _achar_backup_clean()
    spec = importlib.util.spec_from_file_location("_sysava_backup_clean", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copiar_json(src_dir, dst_dir, pattern="*.json"):
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in glob.glob(os.path.join(src_dir, pattern)):
        shutil.copy2(f, dst_dir)
        n += 1
    return n


def copiar_fichas(dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in glob.glob(os.path.join(ROOT, "data", "fichas", "*")):
        if os.path.isfile(f) and f.lower().endswith((".pdf", ".json", ".html")):
            shutil.copy2(f, dst_dir)
            n += 1
    return n


def tamanho_dir(p):
    total = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return total


def gerar_backup(com_turmas=False, com_monitor=False, sem_zip=False):
    ano = datetime.now().year
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    dest = os.path.join(DEST_BASE, f"Florestan_{ano}_fechamento_{stamp}")
    os.makedirs(dest, exist_ok=True)
    print(f"Destino: {dest}\n")

    source_db = os.environ.get("SYSAVA_SQLITE_PATH") or os.path.join(ROOT, "data", "escola_ativa.db")

    print("1) Banco (backup_clean)...")
    if os.path.isfile(source_db):
        mod = _carregar_backup_clean()
        mod.build_clean_backup(source_db, os.path.join(dest, "banco"))
    else:
        print(f"   AVISO: banco nao encontrado em {source_db}")

    print("2) JSONs dos plugins...")
    n = copiar_json(os.path.join(ROOT, "data", "repo", "plugins"),
                    os.path.join(dest, "plugins"))
    n += copiar_json(os.path.join(ROOT, "data", "repo", "plugins", "monitor"),
                     os.path.join(dest, "plugins", "monitor"))

    print("3) Fichas de rendimento...")
    nf = copiar_fichas(os.path.join(dest, "fichas"))
    print(f"   plugins: {n} arquivos | fichas: {nf} arquivos")

    if com_turmas:
        print("4) Turmas (materiais)...")
        origem_turmas = os.path.join(ROOT, "data", "Turmas")
        if os.path.isdir(origem_turmas):
            shutil.copytree(origem_turmas, os.path.join(dest, "Turmas"), dirs_exist_ok=True)
    if com_monitor:
        print("5) Monitor (.atividades)...")
        origem = os.path.join(ROOT, "data", "repo", "plugins", "monitor", ".atividades")
        if os.path.isdir(origem):
            shutil.copytree(origem, os.path.join(dest, "monitor_atividades"), dirs_exist_ok=True)

    arquivos = []
    for r, _, fs in os.walk(dest):
        for f in fs:
            p = os.path.join(r, f)
            arquivos.append({"arquivo": os.path.relpath(p, dest),
                             "bytes": os.path.getsize(p)})
    manifest = {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "escola": "CETI Professor Florestan Fernandes",
        "ano": ano,
        "conteudo": "banco + plugins(JSON) + fichas" + ("" if not com_turmas else " + Turmas") + ("" if not com_monitor else " + monitor_atividades"),
        "total_arquivos": len(arquivos),
        "total_bytes": tamanho_dir(dest),
        "arquivos": arquivos,
    }
    with open(os.path.join(dest, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1, ensure_ascii=False)

    leia = f"""BACKUP — FECHAMENTO DO ANO LETIVO {ano}
Escola: CETI Professor Florestan Fernandes
Gerado: {manifest['gerado_em']}

CONTEUDO
- banco/    : backup limpo do SQLite (backup_clean.db, dump/*.jsonl, manifest.json)
- plugins/  : notas, frequencia, registros, grade horaria e configs do monitor (JSON)
- fichas/   : PDFs das fichas de rendimento + rendimento_consolidado.json / .html
{'- Turmas/  : materiais das turmas (PDFs, MD, notebooks)' if com_turmas else '- (Turmas NAO incluido; rode com --com-turmas)'}
{'- monitor_atividades/: ZIPs de atividades dos alunos' if com_monitor else '- (atividades do monitor NAO incluidas; rode com --com-monitor)'}

NAO INCLUIDO
- Segredos (.env / secrets.toml) por seguranca.
- Dados em nuvem do Supabase (o SQLite local espelha a maior parte).

RESTAURAR (local): copiar banco/backup_clean.db para data/escola_ativa.db.
Manifesto completo: manifest.json
"""
    with open(os.path.join(dest, "LEIA-ME.txt"), "w", encoding="utf-8") as fh:
        fh.write(leia)

    print(f"\nManifesto: {len(arquivos)} arquivos, {manifest['total_bytes']/1024/1024:.1f} MB")

    zip_path = None
    if not sem_zip:
        print("Compactando...")
        zip_path = shutil.make_archive(dest, "zip", root_dir=dest)
        print(f"ZIP: {zip_path} ({os.path.getsize(zip_path)/1024/1024:.1f} MB)")

    print("\nOK.")
    return {"dest": dest, "zip": zip_path, "manifest": manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--com-turmas", action="store_true")
    ap.add_argument("--com-monitor", action="store_true")
    ap.add_argument("--sem-zip", action="store_true")
    args = ap.parse_args()
    gerar_backup(com_turmas=args.com_turmas, com_monitor=args.com_monitor,
                 sem_zip=args.sem_zip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
