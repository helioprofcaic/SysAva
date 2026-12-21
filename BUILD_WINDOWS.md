# Build Windows do SysAva

## Comando

Execute na raiz do projeto (duplo clique ou terminal):

```powershell
build_sysava.bat
```

ou

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_sysava.ps1
```

Opções do script PowerShell: `-SkipTests`, `-SkipCore` (só plugins), `-SkipPlugins` (só SysAva).
O script usa o ambiente `.sysenv`, instala as dependências, roda PyInstaller, gera o zip, prepara
os plugins e compila os dois instaladores com Inno Setup (quando o `ISCC.exe` está instalado).

## Artefatos

- `dist\SysAva\SysAva.exe` — executável (janela desktop via pywebview/Streamlit embutido)
- `dist\SysAva_windows.zip` — versão portátil
- `dist\SysAva_Setup.exe` — instalador do SysAva; o usuário escolhe a pasta do programa e são criados atalhos no Menu Iniciar/Área de Trabalho e as pastas de dados em `Documentos\SysAva`
- `dist\SysAva_Plugins_Setup.exe` — instalador de plugins com componentes marcáveis (Monitor Rede, Notas, Frequência, Grade, Agenda, Registro, Atividades, Planos); o usuário escolhe a pasta de destino (padrão `Documentos\SysAva\plugins`)

## Estrutura de dados no PC do professor

- `Documentos\SysAva\data\` — banco SQLite, logs, `Turmas`, `repo` e demais dados
- `Documentos\SysAva\plugins\` — **fora de `data`**, um diretório por plugin com `manifest.json`
- `Documentos\SysAva\backups\` — backups

O `SYSAVA_HOME` pode sobrescrever a pasta de runtime (`Documentos\SysAva`). Os plugins são descobertos
por `plugins\<id>\manifest.json`; o layout antigo em `data\repo\plugins` continua como fallback.

## Segredos e configuração

Não são incluídos no instalador: `.env`, `.streamlit\secrets.toml`, `data\escola_ativa.db` e
credenciais. Coloque-os em `Documentos\SysAva` (ou configure por variáveis de ambiente) na primeira
execução. O tema visual fica empacotado em `.streamlit\config.toml`.

## Observações

- O build precisa de Inno Setup 6 instalado em `%LOCALAPPDATA%\Programs\Inno Setup 6`, Program Files ou PATH.
- O executável é onedir; o zip/setup é grande por incluir Streamlit/pandas/Plotly etc.
- Plugins usam o Python embarcado do SysAva (não precisam de Python instalado no PC).

## Assinatura Authenticode (opcional — reduz alerta do SmartScreen)

1. Crie um certificado (para testes/laboratório ou use um certificado OV/EV real):

```powershell
$env:CODE_SIGN_PFX_PASSWORD = "sua-senha"
powershell -ExecutionPolicy Bypass -File .\scripts\criar_certificado_assinatura.ps1 -InstalarConfianca
```

2. Assine no build:

```powershell
$env:CODE_SIGN_PFX_PASSWORD = "sua-senha"
powershell -ExecutionPolicy Bypass -File .\scripts\build_sysava.ps1 -SignPfx .\certs\codesign.pfx
```

Também aceita certificado instalado no Windows com `-SignThumbprint <thumbprint>`. O script assina
`SysAva.exe`, `SysAva_Setup.exe` e `SysAva_Plugins_Setup.exe` com timestamp SHA-256.
Para distribuir fora das máquinas do laboratório, use um certificado de Autoridade Certificadora
(OV/EV); `certs/`, `*.pfx` e `*.cer` estão no `.gitignore` e não devem ser versionados.

## Templates de credenciais

O build leva apenas modelos em `templates/` (empacotados em `_internal\templates` e copiados
para `Documentos\SysAva` na instalacao/primeiro uso): `.env.example`,
`.streamlit\secrets.toml.example`, `data\credentials.example.json`,
`data\drive_credentials.example.json` e `LEIA-CREDENCIAIS.txt`. Credenciais reais
(`.env`, `secrets.toml`, `credentials.json`, `drive_credentials.json`,
`wizard_portal_session.json`, `receiver_secret.key`) nunca devem ir para `dist`; o
`scripts\build_sysava.ps1` aborta o build se encontrar esses arquivos em `dist\SysAva` ou
`dist\plugins_build`.

## Instalacao local sem assinatura (install.bat)

Alternativa ao SysAva_Setup.exe (inspirada no BlueMediaDown): rode install.bat na raiz.
Ele usa o .sysenv, roda o PyInstaller com -SkipInstallers (sem Inno Setup/assinatura), copia
dist\SysAva para C:\Local\Programs\SysAva, instala os plugins em Documentos\SysAva e cria
atalhos no Desktop/Menu Iniciar.
