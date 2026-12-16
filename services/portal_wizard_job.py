# -*- coding: utf-8 -*-
"""Job do Wizard do Portal iSeduc (roda Playwright em subprocesso)."""
from __future__ import annotations

import argparse
import json
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path

import sysava_paths as SP


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _gravar(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wizard Portal iSeduc -> SysAva")
    parser.add_argument("--run-id", default=datetime.now().strftime("%Y%m%d_%H%M%S"))
    parser.add_argument("--status-file", default=str(SP.DATA_DIR / "wizard_status.json"))
    parser.add_argument("--log-file", default="")
    parser.add_argument("--result-file", default=str(SP.DATA_DIR / "wizard_portal.json"))
    parser.add_argument("--timeout-login", type=int, default=600)
    args = parser.parse_args(argv)

    SP.garantir_dirs()
    status_path = Path(args.status_file)
    result_path = Path(args.result_file)
    log_path = Path(args.log_file) if args.log_file else (Path(SP.LOGS_DIR) / f"wizard_portal_{args.run_id}.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(msg: str) -> None:
        linha = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(linha + "\n")
        except OSError:
            pass
        try:
            print(linha, flush=True)
        except Exception:
            pass

    status = {
        "run_id": args.run_id, "tipo": "wizard_portal",
        "estado": "iniciando", "mensagem": "Abrindo o portal iSeduc...",
        "iniciado_em": _agora(), "atualizado_em": _agora(),
        "log_file": str(log_path), "resultado": None, "erro": None,
    }
    _gravar(status_path, status)
    log("Wizard do Portal iSeduc iniciado.")

    try:
        def on_log(msg: str) -> None:
            log(msg)
            status["atualizado_em"] = _agora()
            if "Aguardando o professor fazer login" in msg:
                status["estado"] = "aguardando_login"
                status["mensagem"] = "Faça login no iSeduc na janela do navegador."
            elif "Login concluído" in msg or "Coletando" in msg or "Professor(a):" in msg or "Turma " in msg:
                status["estado"] = "coletando"
                status["mensagem"] = msg
            _gravar(status_path, status)

        from services import portal_wizard as wiz
        from services.portal_wizard_bot import executar_bootloader
        bruto = executar_bootloader(log=on_log, timeout_login=args.timeout_login)
        pacotes = wiz.construir_pacotes(bruto)
        resultado = {
            "extraido_em": _agora(),
            "origem": "portal_is_educ_wizard",
            "professor": bruto.get("professor") or {},
            "ano_letivo": bruto.get("ano_letivo") or "",
            "pacotes": pacotes,
            "workspaces": bruto.get("workspaces") or [],
        }
        _gravar(result_path, resultado)
        resumo = wiz.resumo_resultado(resultado)
        status.update({
            "estado": "concluido",
            "mensagem": f"Extração concluída: {resumo['escolas'] or '-'} · {resumo['turmas']} turma(s) · {resumo['alunos']} aluno(s).",
            "atualizado_em": _agora(), "resultado": resumo,
        })
        _gravar(status_path, status)
        log(status["mensagem"])
        return 0
    except Exception as exc:  # noqa: BLE001
        log(f"ERRO: {exc}")
        log(traceback.format_exc())
        status.update({"estado": "erro", "mensagem": str(exc), "erro": str(exc),
                       "atualizado_em": _agora()})
        _gravar(status_path, status)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
