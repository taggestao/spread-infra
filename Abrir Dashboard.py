"""
Launcher em Python do dashboard SPREAD INFRA — equivalente ao 'Dashboard Spread Infra.bat'.
Abre o Streamlit (app/dashboard.py); a base se atualiza sozinha na abertura.

Uso:  duplo-clique (se .py estiver associado ao Python) ou  python "Abrir Dashboard.py"
"""
import os
import sys
import subprocess

# pasta do projeto = onde este arquivo está (roda sempre a partir daqui)
PROJ = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJ)

APP = os.path.join("app", "dashboard.py")


def achar_python():
    """Prefere um venv (dentro do projeto ou um nível acima); senão usa o Python atual."""
    candidatos = [
        os.path.join(PROJ, ".venv", "Scripts", "python.exe"),
        os.path.join(PROJ, "venv", "Scripts", "python.exe"),
        os.path.abspath(os.path.join(PROJ, "..", "venv", "Scripts", "python.exe")),
    ]
    for c in candidatos:
        if os.path.exists(c):
            return c
    return sys.executable  # o interpretador que está rodando este launcher


py = achar_python()

if not os.path.exists(APP):
    print(f"ERRO: nao encontrei {APP} na pasta {PROJ}")
    input("Pressione ENTER para sair...")
    sys.exit(1)

# garante as dependencias (igual o .bat faz)
try:
    subprocess.run([py, "-c", "import streamlit, plotly"], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
except subprocess.CalledProcessError:
    print("Instalando dependencias (streamlit, plotly)...")
    subprocess.run([py, "-m", "pip", "install", "streamlit", "plotly", "--quiet"])

print("Abrindo o dashboard no navegador (http://localhost:8501)...")
print("Para fechar, pressione Ctrl+C nesta janela.")
subprocess.run([py, "-m", "streamlit", "run", APP])
