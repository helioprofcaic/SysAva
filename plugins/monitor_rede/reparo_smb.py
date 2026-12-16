import argparse
import getpass
import hashlib
import json
import locale
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib import request

try:
    import colorama

    colorama.just_fix_windows_console()
except Exception:
    pass

if os.name == "nt":
    try:
        os.system("")
    except Exception:
        pass

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "data" / "repo" / "plugins" / "monitor" / "lab_receiver.py"
W = 64
USE_COLOR = True

ACCENT = "\033[38;2;77;163;255m"
TEXT = "\033[38;2;230;237;243m"
MUTED = "\033[38;2;139;148;158m"
DIM = "\033[38;2;90;99;110m"
GREEN = "\033[38;2;63;185;80m"
RED = "\033[38;2;248;81;73m"
YELLOW = "\033[38;2;210;153;34m"
CYAN = "\033[38;2;57;197;207m"
BOLD = "\033[1m"
RESET = "\033[0m"


def paint(value, color):
    return f"{color}{value}{RESET}" if USE_COLOR else str(value)


def clip(value, width, tail=False):
    value = str(value)
    if len(value) <= width:
        return value.ljust(width)
    if tail:
        return "…" + value[-(width - 1):]
    return value[: width - 1] + "…"


def box_top(color=ACCENT):
    print("  " + paint("╭" + "─" * W + "╮", color))


def box_bottom(color=ACCENT):
    print("  " + paint("╰" + "─" * W + "╯", color))


def box_row(text, color=TEXT, border=ACCENT, tail=False):
    content = clip(text, W, tail=tail)
    print("  " + paint("│", border) + paint(content, color) + paint("│", border))


def box_kv(label, value, color=TEXT, border=ACCENT):
    left = f" {label:<18}"
    value = clip(value, max(1, W - len(left) - 1), tail=True).rstrip()
    spaces = " " * max(0, W - len(left) - len(value))
    print(
        "  "
        + paint("│", border)
        + paint(left, MUTED)
        + paint(value, color)
        + spaces
        + paint("│", border)
    )


def box_path(label, value, color=MUTED, border=ACCENT):
    left = f" {label:<9}"
    value = clip(value, max(1, W - len(left) - 1), tail=True).rstrip()
    spaces = " " * max(0, W - len(left) - len(value))
    print(
        "  "
        + paint("│", border)
        + paint(left, MUTED)
        + paint(value, color)
        + spaces
        + paint("│", border)
    )


def header(host, dest, source, mode=""):
    print()
    box_top()
    box_row(" SysAva  ›  Reparo remoto via SMB", BOLD + ACCENT)
    box_row(f" host     {host}", TEXT)
    box_path("destino", dest, MUTED)
    box_path("origem", source, DIM)
    if mode:
        box_row(f" modo     {mode}", YELLOW)
    box_bottom()


def section(title):
    global STEP
    STEP += 1
    print()
    print(f"  {paint(f'{STEP:>2}', ACCENT)}  {paint(title, BOLD)}")


def ok(text, detail=""):
    line = paint("✓", GREEN) + " " + paint(text, TEXT)
    if detail:
        line += paint(f"  {detail}", MUTED)
    print("     " + line)


def info(text):
    print("     " + paint("· " + text, MUTED))


def warn(text, detail=""):
    line = paint("!", YELLOW) + " " + paint(text, YELLOW)
    if detail:
        line += paint(f"  {detail}", MUTED)
    print("     " + line)


def bad(text, detail=""):
    line = paint("✗", RED) + " " + paint(text, RED)
    if detail:
        line += paint(f"  {detail}", MUTED)
    print("     " + line)


def panel(title, lines, color=RED):
    print()
    print("  " + paint("▌ " + title, color + BOLD))
    for line in lines:
        print("  " + paint("▌ ", color) + paint(line, MUTED))


class SmbError(Exception):
    def __init__(self, output):
        super().__init__(output)
        self.output = output
        self.code = win_error(output)


def win_error(output):
    match = re.search(r"(?:erro de sistema|system error)\s+(\d+)", output or "", re.I)
    if match:
        return int(match.group(1))
    for code in (1326, 1219, 86, 67, 64, 53, 5):
        if re.search(rf"\b{code}\b", output or ""):
            return code
    return None


def run_cmd(args, timeout=25):
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.decode(
            locale.getpreferredencoding(False) or "cp850", errors="replace"
        )
    except subprocess.TimeoutExpired as exc:
        raw = exc.stdout or b""
        return 124, raw.decode(errors="replace")


def wait_port(host, port, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def health_host(host, override):
    if override:
        return override
    try:
        return socket.gethostbyname(host)
    except OSError:
        return host


def fetch_health(host, timeout=3.0):
    with request.urlopen(f"http://{host}:5000/health", timeout=timeout) as resp:
        return json.load(resp)


def _clear_spinner():
    if sys.stdout.isatty():
        sys.stdout.write("\r" + " " * 92 + "\r")
        sys.stdout.flush()


def wait_health(host, timeout):
    frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    deadline = time.time() + max(1, timeout)
    last = None
    index = 0
    while time.time() < deadline:
        try:
            last = fetch_health(host)
        except Exception:
            last = None
        try:
            count = int((last or {}).get("machines_connected") or 0)
        except (TypeError, ValueError):
            count = 0
        if count > 0:
            _clear_spinner()
            return last
        if sys.stdout.isatty():
            text = "aguardando o receiver recriar o lab_status.json…"
            frame = paint(frames[index % len(frames)], ACCENT)
            sys.stdout.write(f"\r     {frame} {paint(text, MUTED)}   ")
            sys.stdout.flush()
            index += 1
            time.sleep(0.1)
        else:
            time.sleep(0.5)
    _clear_spinner()
    return last


def map_unc(host, dest):
    if dest.startswith("\\\\"):
        parts = [part for part in dest.strip("\\").split("\\") if part]
        if len(parts) < 2:
            raise ValueError("O destino UNC precisa de host e compartilhamento")
        unc = "\\\\" + parts[0] + "\\" + parts[1]
        rest = "\\" + "\\".join(parts[2:]) if len(parts) > 2 else ""
        return unc, unc + rest
    drive, rest = os.path.splitdrive(dest)
    if not drive:
        raise ValueError("O destino precisa ter unidade, ex.: C:\\Local\\servidor_sysava")
    unc = f"\\\\{host}\\{drive.rstrip(':')}$"
    return unc, unc + rest


def smb_connect(host, unc, user, password):
    run_cmd(["net", "use", unc, "/delete", "/y"], timeout=10)
    rc, output = run_cmd(
        ["net", "use", unc, f"/user:{user}", password, "/persistent:no"], timeout=20
    )
    if rc != 0:
        raise SmbError(output)


def smb_disconnect(unc):
    run_cmd(["net", "use", unc, "/delete", "/y"], timeout=10)


def smb_hint(error, host):
    code = error.code
    if code in (1326, 86):
        return [
            "Usuário ou senha inválidos para o SMB.",
            f"Confira o usuário (ex.: {host}\\Suporte) e a senha.",
            "Se a senha tiver sido trocada, atualize e tente de novo.",
        ]
    if code == 5:
        return [
            "Credenciais aceitas, mas o PC01 negou acesso administrativo remoto.",
            "No PC01, logado como administrador, rode uma vez:",
            r'reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v LocalAccountTokenFilterPolicy /t REG_DWORD /d 1 /f',
            "net stop LanmanServer /y && net start LanmanServer",
        ]
    if code == 53:
        return [
            "O PC não foi encontrado ou o SMB (porta 445) está bloqueado.",
            "Confira o nome/IP do PC01 e o firewall.",
        ]
    if code == 1219:
        return [
            "Já existe uma conexão SMB aberta com outro usuário.",
            "No notebook, rode: net use * /delete /y",
            "Depois execute este script novamente.",
        ]
    if code == 67:
        return ["Compartilhamento não encontrado. Confira se o C$ está habilitado."]
    return [
        "Falha ao abrir a sessão SMB.",
        "Saída do Windows:",
        (error.output or "").strip()[:400] or "(sem saída)",
    ]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def human_uptime(seconds):
    try:
        seconds = int(seconds or 0)
    except (TypeError, ValueError):
        return "?"
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}min"
    if minutes:
        return f"{minutes}min {secs:02d}s"
    return f"{secs}s"


def show_summary(health, backup, copied):
    print()
    border = GREEN
    box_top(border)
    box_row(" Resultado", BOLD + GREEN, border=border)
    if not health:
        box_row(" /health não respondeu", RED, border=border)
    else:
        box_kv("máquinas", health.get("machines_connected", "?"), border=border)
        box_kv("papel", health.get("role", "?"), border=border)
        box_kv("peers", health.get("peers", "?"), border=border)
        box_kv("uptime", human_uptime(health.get("uptime_seconds")), border=border)
        box_kv("versão", health.get("version", "?"), border=border)
    if backup:
        box_kv("backup", backup.name, MUTED, border=border)
    if copied:
        box_kv("receiver", copied, MUTED, border=border)
    box_bottom(border)


def demo():
    header("PC01LAB02", r"C:\Local\servidor_sysava", str(DEFAULT_SOURCE), "demo")
    section("Verificando o PC01")
    ok("porta 445 (SMB) acessível")
    ok("porta 5000 (painel) acessível")
    section("Autenticando com PC01LAB02\\Suporte")
    ok("sessão SMB aberta")
    section("Reparando o lab_status.json")
    ok("backup salvo", "lab_status.json.bak-20261202-081500")
    ok("arquivo corrompido removido")
    section("Copiando o receiver atualizado")
    ok("lab_receiver.py", "219 KB")
    section("Aguardando o painel do PC01")
    ok("10 máquina(s) conectada(s)")
    show_summary(
        {
            "machines_connected": 10,
            "role": "primary",
            "peers": 0,
            "uptime_seconds": 3600,
            "version": "2026-11-17-instrucoes-css",
        },
        Path("lab_status.json.bak-20261202-081500"),
        "lab_receiver.py",
    )


def main():
    global USE_COLOR
    global STEP

    parser = argparse.ArgumentParser(
        description="Repara o lab_status.json e envia o lab_receiver.py para outro PC via SMB.",
        epilog=(
            "Pré-requisito no PC remoto (uma vez, para contas admin locais): "
            "LocalAccountTokenFilterPolicy=1 em "
            "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System "
            "e reiniciar o serviço LanmanServer."
        ),
    )
    parser.add_argument("--host", default="PC01LAB02", help="Nome ou IP do PC remoto")
    parser.add_argument("--ip", default=None, help="IP para consultar /health")
    parser.add_argument("--user", default=None, help="Usuário SMB (padrão: HOST\\Suporte)")
    parser.add_argument(
        "--dest", default=r"C:\Local\servidor_sysava", help="Pasta do servidor no PC remoto"
    )
    parser.add_argument("--source", default=str(DEFAULT_SOURCE), help="lab_receiver.py local")
    parser.add_argument("--wait", type=int, default=30, help="Segundos aguardando o painel")
    parser.add_argument("--skip-copy", action="store_true", help="Não copia o lab_receiver.py")
    parser.add_argument("--force", action="store_true", help="Remove o status mesmo se for válido")
    parser.add_argument("--restart", action="store_true", help="Reinicia a tarefa do servidor")
    parser.add_argument("--task", default="SysAva Servidor", help="Nome da tarefa agendada")
    parser.add_argument("--dry-run", action="store_true", help="Mostra o plano sem alterar nada")
    parser.add_argument("--demo", action="store_true", help="Prévia visual sem conectar")
    parser.add_argument("--no-color", action="store_true", help="Desabilita cores")
    args = parser.parse_args()

    USE_COLOR = not args.no_color and not os.environ.get("NO_COLOR")
    STEP = 0

    if args.demo:
        demo()
        return 0

    source = Path(args.source).resolve()
    dest = args.dest
    user = args.user or f"{args.host}\\Suporte"
    health_target = health_host(args.host, args.ip)

    if args.dry_run:
        header(args.host, dest, str(source), "dry-run")
        section("Verificando o PC01")
        info(f"alvo: {args.host} ({health_target})")
        for port in (445, 5000):
            if wait_port(args.host, port, timeout=2):
                ok(f"porta {port} acessível")
            else:
                warn(f"porta {port} não respondeu")
        section("Plano")
        info(f"autenticar como {user}")
        info("pré-requisito: LocalAccountTokenFilterPolicy=1 no PC01 (contas admin locais)")
        info(f"mapear o compartilhamento e acessar {dest}")
        info("fazer backup e remover lab_status.json")
        if not args.skip_copy:
            info(f"copiar {source.name} para o PC01")
        info(f"aguardar /health em http://{health_target}:5000")
        if args.restart:
            info(f"reiniciar a tarefa '{args.task}'")
        warn("dry-run: nada foi alterado")
        return 0

    header(args.host, dest, str(source))
    section("Verificando o PC01")
    info(f"alvo: {args.host} ({health_target})")
    for port in (445, 5000):
        if not wait_port(args.host, port, timeout=3):
            bad(f"porta {port} não respondeu")
            panel(
                "Não foi possível alcançar o PC01",
                [
                    f"Confira se o PC está ligado e se a porta {port} está liberada.",
                    "Para o SMB, a porta 445 precisa estar acessível.",
                ],
            )
            return 1
        ok(f"porta {port} acessível")
    info("se for a primeira vez, confira LocalAccountTokenFilterPolicy=1 no PC remoto")

    if not args.skip_copy:
        if not source.exists():
            bad("lab_receiver.py não encontrado", str(source))
            return 1
        ok("receiver local encontrado", f"{source.stat().st_size // 1024} KB")

    section(f"Autenticando com {user}")
    password = os.environ.get("SYSAVA_REMOTE_PASSWORD")
    if not password:
        if not sys.stdin.isatty():
            bad("senha não informada", "defina SYSAVA_REMOTE_PASSWORD ou rode no terminal")
            return 1
        password = getpass.getpass(f"     {paint('senha', MUTED)}  ")

    try:
        unc, dest_unc = map_unc(args.host, dest)
    except ValueError as exc:
        bad(str(exc))
        return 1

    connected = False
    try:
        try:
            smb_connect(args.host, unc, user, password)
        except SmbError as exc:
            bad("falha na autenticação SMB")
            panel("SMB recusado", smb_hint(exc, args.host))
            return 1
        connected = True
        ok("sessão SMB aberta", unc)

        dest_dir = Path(dest_unc)
        if not dest_dir.exists():
            bad("pasta do servidor não encontrada", dest_unc)
            return 1
        ok("pasta do servidor encontrada")

        section("Reparando o lab_status.json")
        status = dest_dir / "lab_status.json"
        backup = None
        valid_status = False
        if status.exists():
            try:
                content = status.read_text(encoding="utf-8")
                parsed = json.loads(content) if content.strip() else {}
                valid_status = isinstance(parsed, dict)
            except Exception:
                valid_status = False

        if status.exists() and valid_status and not args.force:
            warn(
                "lab_status.json já está válido",
                "nada a reparar (use --force para recriar mesmo assim)",
            )
        elif status.exists():
            backup = dest_dir / f"lab_status.json.bak-{datetime.now():%Y%m%d-%H%M%S}"
            try:
                shutil.copy2(status, backup)
            except OSError as exc:
                bad("não foi possível fazer o backup", str(exc))
                return 1
            ok("backup salvo", backup.name)
            try:
                status.unlink()
            except OSError as exc:
                bad("não foi possível remover o arquivo", str(exc))
                panel(
                    "Arquivo em uso",
                    [
                        "Pare o receiver no PC01 e tente de novo.",
                        r"C:\Local\servidor_sysava\reiniciar_servidor.bat",
                    ],
                )
                return 1
            ok("lab_status.json removido")
        else:
            warn("lab_status.json não existia", "será recriado no primeiro ping")

        for extra in ("lab_status.json.tmp",):
            path = dest_dir / extra
            if path.exists():
                try:
                    path.unlink()
                    ok(f"{extra} removido")
                except OSError:
                    pass

        copied = None
        if not args.skip_copy:
            section("Copiando o receiver atualizado")
            target = dest_dir / "lab_receiver.py"
            expected = sha256(source)
            shutil.copy2(source, target)
            copied = target.name
            if sha256(target) != expected:
                bad("hash do arquivo remoto não confere")
                return 1
            ok("lab_receiver.py copiado", "hash confere")

        if args.restart:
            section(f"Reiniciando a tarefa '{args.task}'")
            rc, output = run_cmd(
                ["schtasks", "/s", args.host, "/u", user, "/p", password, "/end", "/tn", args.task]
            )
            if rc != 0:
                warn("falha ao parar a tarefa", (win_error(output) or "sem detalhe"))
            rc, output = run_cmd(
                ["schtasks", "/s", args.host, "/u", user, "/p", password, "/run", "/tn", args.task]
            )
            if rc == 0:
                ok("tarefa reiniciada")
            else:
                warn(
                    "não foi possível reiniciar a tarefa",
                    "o código novo entra no próximo boot do PC01",
                )

        section("Aguardando o painel do PC01")
        health = wait_health(health_target, args.wait)
        if health and int(health.get("machines_connected") or 0) > 0:
            ok(f"{health.get('machines_connected')} máquina(s) conectada(s)")
        elif health is not None:
            warn(
                "o painel respondeu com 0 máquinas",
                "pode não haver PC ligado ou o ping ainda não chegou",
            )
        else:
            warn("o /health não respondeu", f"http://{health_target}:5000/health")

        show_summary(health, backup, copied)
        return 0
    finally:
        if connected:
            smb_disconnect(unc)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        warn("cancelado pelo usuário")
        sys.exit(130)
