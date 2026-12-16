#!/usr/bin/env python3
"""mock_agents.py — Agentes FALSOS do SysAva Lab (para testar o Monitor no Linux).

Simula N PCs do laboratorio enviando status para o receiver do SysAva em
``POST /ping`` (mesmo protocolo do lab_agent.py real). O comando que o painel
envia volta no corpo da resposta (``pending_command``) e e exibido aqui.

Nao usa nada de Windows/Win32 -> roda no Mint.

Uso:
    # 1) abra o SysAva e entre em Monitor (isso sobe o receiver em :5000)
    # 2) em outro terminal, usando o venv do projeto:
    ./.sysenv/bin/python mock_agents.py
    ./.sysenv/bin/python mock_agents.py --count 6 --interval 2
    ./.sysenv/bin/python mock_agents.py --server http://127.0.0.1:5000 --once
"""
import argparse
import datetime
import random
import time

import requests

CATEGORIES = ["Produtivo", "Games", "Roblox", "Social", "Anônimo", "Celular (Proibido)"]

ACTIVITIES = {
    "Produtivo": ["Visual Studio Code - SysAva", "Google Docs", "Excel", "Terminal"],
    "Games": ["Poki - Jogos", "Friv", "Y8 Games", "ClickJogos"],
    "Roblox": ["Roblox", "Roblox Player"],
    "Social": ["Instagram", "YouTube", "TikTok", "WhatsApp Web"],
    "Anônimo": ["Navegador Anônimo"],
    "Celular (Proibido)": ["Uso de celular detectado"],
}

PROCS = {
    "Produtivo": ["code", "chrome", "python"],
    "Games": ["chrome", "flashplayer"],
    "Roblox": ["robloxplayerbeta.exe", "chrome"],
    "Social": ["chrome", "firefox"],
    "Anônimo": ["chrome"],
    "Celular (Proibido)": ["chrome"],
}


def build_machines(count):
    machines = []
    for i in range(1, count + 1):
        machines.append({
            "maquina": f"PC{i:02d}-LAB01",
            "user": "ALUNO",
            "ip": f"192.168.0.{100 + i}",
            "category": random.choice(CATEGORIES),
        })
    return machines


def payload_for(machine):
    # as vezes muda de estado para o radar ficar "vivo"
    if random.random() < 0.25:
        machine["category"] = random.choice(CATEGORIES)
    cat = machine["category"]
    return {
        "maquina": machine["maquina"],
        "user": machine["user"],
        "activity": random.choice(ACTIVITIES[cat]),
        "category": cat,
        "ip": machine["ip"],
        "ports": random.sample([80, 443, 8080, 3389, 22], k=random.randint(0, 2)),
        "last_seen": datetime.datetime.now().strftime("%H:%M:%S"),
        "procs": PROCS[cat] + ["explorer.exe", "svchost.exe"],
    }


def main():
    ap = argparse.ArgumentParser(description="Agentes falsos do SysAva Lab")
    ap.add_argument("--server", default="http://127.0.0.1:5000",
                    help="URL base do receiver (default: http://127.0.0.1:5000)")
    ap.add_argument("--count", type=int, default=4, help="quantidade de PCs falsos")
    ap.add_argument("--interval", type=float, default=3.0, help="segundos entre envios")
    ap.add_argument("--once", action="store_true", help="envia um ciclo e sai")
    args = ap.parse_args()

    endpoint = args.server.rstrip("/") + "/ping"
    machines = build_machines(args.count)
    print(f"Mock de {len(machines)} PCs -> {endpoint}  (Ctrl+C para sair)")

    try:
        while True:
            for m in machines:
                p = payload_for(m)
                try:
                    r = requests.post(endpoint, json=p, timeout=3)
                except requests.RequestException as exc:
                    print(f"[{m['maquina']}] sem conexao com o receiver ({exc.__class__.__name__}). "
                          f"O Monitor esta aberto? (sobe o receptor em :5000)")
                    time.sleep(args.interval)
                    continue
                if r.status_code == 200:
                    try:
                        cmd = r.json().get("pending_command")
                        msg = r.json().get("command_msg", "")
                    except ValueError:
                        cmd, msg = None, ""
                    if cmd:
                        print(f"[{m['maquina']}] << comando recebido: {cmd!r}  msg={msg!r}")
                else:
                    print(f"[{m['maquina']}] HTTP {r.status_code}")
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()
