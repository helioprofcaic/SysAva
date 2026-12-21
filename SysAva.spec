# -*- mode: python ; coding: utf-8 -*-
import os
import sys

try:
    ROOT = os.path.abspath(SPECPATH)
except NameError:
    ROOT = os.path.abspath(os.getcwd())
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = []
binaries = []
hiddenimports = []

# Entrypoint Python + recursos (sem dados/segredos/plugins: plugins são instalados à parte)
for arq, dest in (
    ("app.py", "."),
    (os.path.join("assets", "logo_sysava.png"), "assets"),
    (os.path.join("assets", "sysava.ico"), "assets"),
    (os.path.join(".streamlit", "config.toml"), ".streamlit"),
):
    src = os.path.join(ROOT, arq)
    if os.path.isfile(src):
        datas.append((src, dest))

# Documentação usada em runtime pelo painel Admin (ex.: criar estrutura do Supabase zerado)
for arq_doc in ("DATABASE_MODEL.md", "NOVO_BANCO_SCHEMA.sql"):
    src_doc = os.path.join(ROOT, "docs", arq_doc)
    if os.path.isfile(src_doc):
        datas.append((src_doc, "docs"))

# Scripts internos executados pelo plugin Backup (rodam dentro do processo).
for arq_script in ("backup_ano_2026.py", "backup_clean.py"):
    src_script = os.path.join(ROOT, "scripts", arq_script)
    if os.path.isfile(src_script):
        datas.append((src_script, "scripts"))

# Apenas MODELOS de credenciais (placeholders); segredos reais nunca entram.
tpl_dir = os.path.join(ROOT, "templates")
if os.path.isdir(tpl_dir):
    for arq_tpl in os.listdir(tpl_dir):
        src_tpl = os.path.join(tpl_dir, arq_tpl)
        if os.path.isfile(src_tpl):
            datas.append((src_tpl, "templates"))

for pkg in ("streamlit", "webview", "playwright", "pandas", "pyarrow", "altair", "tornado",
            "requests", "httpx", "supabase", "postgrest", "storage3",
            "pdfplumber", "pypdf", "PIL", "bcrypt", "psutil", "dotenv",
            "openai", "plotly", "jinja2", "flask", "fastapi", "uvicorn",
            "filelock", "waitress",
            "streamlit_pdf_viewer", "streamlit_javascript",
            "googleapiclient", "google_auth_oauthlib", "google.auth",
            "google.genai", "google.generativeai", "anyio", "starlette"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

for local_pkg in ("views", "services"):
    try:
        hiddenimports += collect_submodules(local_pkg)
    except Exception:
        pass
hiddenimports += [
    "sysava_paths", "sysava_desktop", "config", "app",
    "views.home", "views.aulas", "views.forum", "views.quiz", "views.avaliacoes",
    "views.admin", "views.login", "views.register", "views.gerador_aulas",
    "views.plugins", "views.portal", "views.usuarios", "views.backup_anual",
    "views.workspaces_view", "services.workspaces",
]

a = Analysis(
    [os.path.join(ROOT, "sysava_desktop.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests", "pytest", "tkinter", "matplotlib", "llama_cpp"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SysAva",
    icon=os.path.join(ROOT, "assets", "sysava.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SysAva",
)
