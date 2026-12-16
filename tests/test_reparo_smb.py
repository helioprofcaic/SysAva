import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "monitor_rede"
    / "reparo_smb.py"
)

spec = importlib.util.spec_from_file_location("reparo_smb", SCRIPT)
reparo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reparo)


def test_map_unc_com_unidade():
    unc, dest = reparo.map_unc("PC01LAB02", r"C:\Local\servidor_sysava")
    assert unc == r"\\PC01LAB02\C$"
    assert dest == r"\\PC01LAB02\C$\Local\servidor_sysava"


def test_map_unc_compartilhamento_unc():
    unc, dest = reparo.map_unc("PC01LAB02", r"\\PC01LAB02\D$\Servidor")
    assert unc == r"\\PC01LAB02\D$"
    assert dest == r"\\PC01LAB02\D$\Servidor"


def test_win_error_em_portugues_e_ingles():
    assert reparo.win_error("Erro de sistema 5.\n\nAcesso negado.") == 5
    assert reparo.win_error("System error 1326 has occurred.") == 1326


def test_clip_preserva_final_do_caminho():
    texto = reparo.clip(r"C:\muito\longo\caminho\lab_receiver.py", 20, tail=True)
    assert len(texto) == 20
    assert texto.startswith("…")
    assert texto.endswith("lab_receiver.py")
