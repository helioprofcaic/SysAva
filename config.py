import os

try:
    import sysava_paths as _SP
    _RUNTIME = str(_SP.RUNTIME_DIR)
except Exception:
    _RUNTIME = os.path.dirname(os.path.abspath(__file__))

def get_school_name():
    """
    Lê o nome da escola a partir do arquivo de configuração 'Escola.txt'.

    Retorna:
        str: O nome da escola encontrado na primeira linha do arquivo, 
             ou 'SysAva' como um valor padrão se o arquivo não existir.
    """
    config_file = os.path.join(_RUNTIME, 'data', 'Turmas', 'Escola.txt')
    if os.path.exists(config_file):
        with open(config_file, 'r', encoding='utf-8') as f:
            return f.readline().strip()
    return "SysAva"