"""
Gera a FOTO da base para o Streamlit Cloud (nuvem/base.zip) e envia ao GitHub.

O app na nuvem não enxerga o Drive: ele descompacta essa foto ao iniciar e depois
completa sozinho os pregões que faltam (auto-update com a senha dos Secrets).
Rodar de vez em quando (ex.: 1x por mês) para a foto não ficar muito para trás:

    python app/publicar_base.py            # gera a foto + commit + push
    python app/publicar_base.py --so-zip   # só gera o arquivo, sem git
"""
import os
import sys
import sqlite3
import zipfile
import subprocess
import tempfile
import datetime as dt

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.environ.get("SPREAD_INFRA_DADOS") or os.path.join(BASE_DIR, "dados")
DB = os.path.join(DADOS, "spread_infra.db")
REMAP = os.path.join(DADOS, "remap_emissores.xlsx")
FOTO = os.path.join(BASE_DIR, "nuvem", "base.zip")


def gerar_zip():
    os.makedirs(os.path.dirname(FOTO), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # cópia consistente via API de backup do SQLite (não pega o arquivo no meio de uma escrita)
        copia = os.path.join(tmp, "spread_infra.db")
        src = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        dst = sqlite3.connect(copia)
        src.backup(dst)
        dst.execute("VACUUM")
        dst.close()
        src.close()
        novo = FOTO + ".tmp"
        with zipfile.ZipFile(novo, "w", zipfile.ZIP_LZMA) as z:
            z.write(copia, "spread_infra.db")
            if os.path.exists(REMAP):
                z.write(REMAP, "remap_emissores.xlsx")
        os.replace(novo, FOTO)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    ultima = con.execute("SELECT MAX(data) FROM spread").fetchone()[0]
    con.close()
    print(f"Foto gerada: {FOTO} ({os.path.getsize(FOTO) / 2**20:.1f} MB) · base até {ultima}")
    return ultima


def enviar(ultima):
    def git(*a):
        subprocess.run(["git", *a], cwd=BASE_DIR, check=True)
    git("add", "nuvem/base.zip")
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=BASE_DIR)
    if r.returncode == 0:
        print("Foto igual à já enviada — nada a fazer.")
        return
    git("commit", "-m", f"Foto da base para a nuvem (até {ultima}, gerada {dt.date.today():%d/%m/%Y})")
    git("push")
    print("Enviado. O Streamlit Cloud pega a foto nova sozinho.")


if __name__ == "__main__":
    u = gerar_zip()
    if "--so-zip" not in sys.argv:
        enviar(u)
