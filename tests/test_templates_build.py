import shutil
from pathlib import Path

import sysava_paths as SP


def test_templates_instalados_no_runtime(tmp_path, monkeypatch):
    resources = tmp_path / "res"
    runtime = tmp_path / "run"
    (resources / "templates").mkdir(parents=True)
    (runtime / "data").mkdir(parents=True)
    src = Path(__file__).resolve().parents[1] / "templates"
    for f in src.iterdir():
        if f.is_file():
            shutil.copy2(f, resources / "templates" / f.name)
    monkeypatch.setattr(SP, "RESOURCES_DIR", resources)
    monkeypatch.setattr(SP, "RUNTIME_DIR", runtime)
    monkeypatch.setattr(SP, "DATA_DIR", runtime / "data")

    SP._instalar_templates()
    assert (runtime / ".env.example").is_file()
    assert (runtime / ".streamlit" / "secrets.toml.example").is_file()
    assert (runtime / "data" / "credentials.example.json").is_file()
    assert (runtime / "data" / "drive_credentials.example.json").is_file()
    assert (runtime / "LEIA-CREDENCIAIS.txt").is_file()
    # Nunca cria os arquivos reais de credencial automaticamente
    assert not (runtime / ".env").exists()
    assert not (runtime / "data" / "credentials.json").exists()


def test_templates_nao_tem_valores_reais():
    tpl = Path(__file__).resolve().parents[1] / "templates"
    for f in tpl.iterdir():
        if f.is_file():
            txt = f.read_text(encoding="utf-8")
            for proibido in ("Helio", "89776542387", "AIzaSy", "sk-36f", "SUA_SENHA_REAL"):
                assert proibido not in txt
