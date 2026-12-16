# SysAva no Linux (Mint / Ubuntu)

Guia para rodar o **SysAva** (Streamlit + Supabase/SQLite) nativamente no Linux,
sem depender do `run.bat` do Windows.

## Arquivos adicionados ao projeto

| Arquivo               | Função                                                        |
|-----------------------|---------------------------------------------------------------|
| `run.sh`              | Launcher com menu (equivale ao `run.bat`), cria/gerencia o venv |
| `install-shortcut.sh` | Instala o atalho do SysAva no menu do Mint (+ ícone na área de trabalho) |
| `SysAva.desktop`      | Modelo de atalho (para o projeto em `~/SysAva`)               |
| `README-LINUX.md`     | Este guia                                                     |

---

## Requisitos

- Linux Mint / Ubuntu (Debian-like).
- **Rodar a partir do ext4** (ex.: `~/SysAva`). Evite rodar direto do NTFS —
  venv/executáveis se comportam mal no NTFS.
- **Python 3.11** (o projeto foi feito para 3.11).
- Internet para instalar as dependências na primeira execução.

---

## 1. Copiar o projeto do Windows (D:) para o home

No Mint, localize/monte a partição NTFS do Windows (disco KIOXIA, rótulo `500`):

```bash
lsblk -f                    # identifique a partição NTFS (label "500")
# opção A: abrir no Files (Nautilus) e acessar /media/$USER/500
# opção B: montar via terminal
udisksctl mount -b /dev/nvmeXnYpZ
```

Copie sem os caches/venv do Windows:

```bash
mkdir -p ~/SysAva
rsync -a \
  --exclude '.sysenv' --exclude '__pycache__' --exclude '.pytest_cache' --exclude '.git' \
  "/media/$USER/500/Florestan/Apps/SysAva/" ~/SysAva/
```

> Se a partição montar **somente leitura**, o Windows provavelmente está com
> "Fast Startup"/hibernação ligados. Copiar (leitura) funciona; para gravar,
> desligue o Windows por completo (`shutdown /s /f /t 0`), não "reiniciar".

---

## 2. Instalar o Python 3.11

```bash
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3.11-dev
```

---

## 3. Rodar

```bash
cd ~/SysAva
chmod +x run.sh
./run.sh
```

No **primeiro run** ele cria o `.sysenv` e instala as dependências (leva alguns
minutos). Depois escolha **[1]** para abrir a aplicação principal.

O `run.sh` NÃO precisa de `sudo` (só roda o Streamlit). O `sudo` é necessário
apenas nas instalações de pacotes acima.

### Menu do `run.sh`

```
 [1] Aplicação Principal
 [2] Verificador de Duplicatas
 [3] Monitor de Consumo do Supabase (Egress)
 [4] Planejamento e Registro            (porta 8510)
 [5] Down SeducTec (PDFs/vídeos)        (porta 8504)
 [6] Análise de Notas (dashboard/robô)  (porta 8511)
 [7] Abrir documentação dos Apps (README)
 [8] Abrir repositório no GitHub
 [d] Reinstalar/atualizar dependências
 [l] Instalar llama-cpp-python (API de modelos, opcional)
 [0] Sair
```

### Flags úteis

```bash
./run.sh --deps    # instala/atualiza dependências e sai
./run.sh --app     # abre direto a aplicação principal
./run.sh --llama   # instala llama-cpp-python (API de modelos, opcional)
```

---

## Atalho no menu do Mint (ícone)

Recomendado — gera o `.desktop` com caminhos absolutos e o ícone do projeto:

```bash
cd ~/SysAva
chmod +x install-shortcut.sh
./install-shortcut.sh
```

Isso cria `~/.local/share/applications/sysava.desktop` (e um ícone na Área de
Trabalho, se existir). Depois procure **SysAva** no menu.

### Alternativa manual

Se o projeto estiver em `~/SysAva`, dá para usar o modelo pronto:

```bash
mkdir -p ~/.local/share/applications
cp ~/SysAva/SysAva.desktop ~/.local/share/applications/
chmod +x ~/.local/share/applications/SysAva.desktop
update-desktop-database ~/.local/share/applications 2>/dev/null || true
```

> O `SysAva.desktop` assume `~/SysAva`. Se o projeto estiver em outro lugar,
> use o `install-shortcut.sh` (ele ajusta o caminho automaticamente).

---

## Banco de dados (Supabase / SQLite local)

O backend é escolhido por `SYSAVA_DB_MODE` em `services/database.py`:

- `auto` (padrão): tenta o **Supabase** e, se estiver offline/inalcançável,
  cai para o **SQLite local**.
- `local`: força SQLite (offline).
- `online`: força Supabase.

Defina por variável de ambiente ou em `.streamlit/secrets.toml`:

```bash
SYSAVA_DB_MODE=local ./run.sh
```

O `run.sh` já exporta `FORCE_LOCAL_MODE=1` (como o `run.bat`).

> `.streamlit/secrets.toml` e `.env` contêm credenciais (Supabase/Google).
> **Não versione nem compartilhe** esses arquivos.

---

## Limitações no Linux

- **Monitor de Laboratório** (controle remoto dos PCs do lab) é **somente
  Windows** — o plugin faz chamadas nativas do Windows e não roda no Linux.
- **[6] Análise de Notas** usa Selenium (robô do iSeduc): precisa de um
  navegador + driver. Instale o Chromium (`sudo apt install chromium`) ou o
  Chrome, e deixe o `webdriver-manager` baixar o driver.
- **API de modelos (:8001)** só sobe se você instalar o `llama-cpp-python`
  (opção `[l]`). Compilar exige `build-essential cmake`; é opcional e não afeta
  a aplicação principal.

---

## Solução de problemas

- **`venv` quebrado / erro de permissão no `.sysenv`**: veio do Windows.
  O `run.sh` já remove e recria automaticamente quando não acha `.sysenv/bin/python`.
- **`streamlit: command not found`**: rode `./run.sh --deps`.
- **Aviso de versão do Python**: instale o 3.11 (passo 2).
- **Partição NTFS só leitura**: desligue o Windows por completo (Fast Startup off).
- **Dependência que não instala**: confira a mensagem do `pip`; quase tudo tem
  wheel no Linux. O único pacote problemático é o `llama-cpp-python` (compila),
  que fica de fora por padrão.
