# -*- coding: utf-8 -*-
"""Shell desktop do SysAva (Streamlit embutido + pywebview/WebView2).

No executável congelado (PyInstaller):
- app.py/assets/.streamlit/config.toml ficam em RESOURCES_DIR (sys._MEIPASS);
- dados e plugins ficam em Documentos\\SysAva (ou SYSAVA_HOME): data\\ e plugins\\(fora de data).
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

if __name__ == "__main__" and getattr(sys, "frozen", False):
    _BASE = Path(__file__).resolve().parent
    if str(_BASE) not in sys.path:
        sys.path.insert(0, str(_BASE))

import sysava_paths as SP

ROOT = SP.RESOURCES_DIR
LOGS = SP.LOGS_DIR


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _health_ok(porta: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/_stcore/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _rodar_modulo(modulo: str, argumentos: list[str]) -> int:
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)
    alvo = Path(cwd) / f"{modulo}.py"
    if alvo.is_file():
        import runpy
        sys.argv = [str(alvo), *list(argumentos or [])]
        runpy.run_path(str(alvo), run_name="__main__")
        return 0
    import importlib
    mod = importlib.import_module(modulo)
    return int(mod.main(argumentos) or 0)


def _rodar_streamlit_embutido(argumentos: list[str]) -> int:
    from streamlit.web import cli as stcli
    main_py = str(Path(ROOT) / "app.py")
    sys.argv = ["streamlit", "run", main_py, *argumentos]
    try:
        stcli.main()
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


def _iniciar_streamlit(porta: int):
    LOGS.mkdir(parents=True, exist_ok=True)
    SP.garantir_dirs()
    log_path = LOGS / "sysava_desktop.log"
    log_fh = open(log_path, "a", encoding="utf-8")
    main_py = str(Path(ROOT) / "app.py")
    comuns = [
        "--server.port", str(porta),
        "--server.address", "127.0.0.1",
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
        "--server.fileWatcherType", "none",
        "--global.developmentMode", "false",
    ]
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--streamlit-server", *comuns]
    else:
        cmd = [sys.executable, "-m", "streamlit", "run", main_py, *comuns]
    env = os.environ.copy()
    env.setdefault("SYSAVA_HOME", str(SP.RUNTIME_DIR))
    kwargs = {"cwd": str(SP.RUNTIME_DIR), "stdout": log_fh,
              "stderr": subprocess.STDOUT, "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, **kwargs)
    return proc, log_fh, log_path


def _aguardar_servidor(proc, porta: int, timeout_s: float = 120.0) -> bool:
    fim = time.time() + timeout_s
    while time.time() < fim:
        if proc.poll() is not None:
            return False
        if _health_ok(porta):
            return True
        time.sleep(0.5)
    return False


def _encerrar(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=8)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--streamlit-server":
        return _rodar_streamlit_embutido(argv[1:])
    if len(argv) >= 2 and argv[0] == "--run-module":
        return _rodar_modulo(argv[1], argv[2:])
    parser = argparse.ArgumentParser(description="Shell desktop do SysAva")
    parser.add_argument("--check", action="store_true",
                        help="Só sobe o servidor, testa /_stcore/health e encerra")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)

    SP.garantir_dirs()
    porta = args.port or _porta_livre()
    url = f"http://127.0.0.1:{porta}"
    proc = log_fh = None
    try:
        proc, log_fh, log_path = _iniciar_streamlit(porta)
        if not _aguardar_servidor(proc, porta):
            msg = f"[ERRO] O servidor Streamlit não subiu (veja {log_path})."
            try:
                print(msg, file=sys.stderr)
            except Exception:
                pass
            return 1
        if args.check:
            try:
                print(f"[OK] SysAva respondeu em {url} (porta {porta}).")
            except Exception:
                pass
            return 0
        try:
            import webview  # pywebview
            janela = webview.create_window("SysAva", url, width=1440, height=900,
                                          min_size=(1100, 700), confirm_close=False)
            try:
                janela.events.closed += lambda: _encerrar(proc)
            except Exception:
                pass
            webview.start(debug=False)
            return 0
        except ImportError:
            webbrowser.open(url)
            try:
                proc.wait()
            except KeyboardInterrupt:
                pass
            return 0
    finally:
        _encerrar(proc)
        try:
            if log_fh is not None:
                log_fh.close()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
