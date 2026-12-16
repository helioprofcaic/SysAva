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
