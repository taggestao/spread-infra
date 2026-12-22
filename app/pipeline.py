"""
Pipeline de dados do estudo de SPREAD de debentures de infraestrutura (IPCA+).
Fonte: Comdinheiro. Base: SQLite (dados/spread_infra.db).

Subcomandos:
    python pipeline.py atualizar                   # ROTINA DIARIA: NTN-B + debentures + setor (recomendado)
    python pipeline.py backfill 06/07/2026 3200   # puxa historico (chunks de 150 du)
    python pipeline.py update                      # atualiza ultimos dias + recalcula spread_b
    python pipeline.py ntnb                         # (re)baixa taxa ANBIMA das NTN-Bs de referencia
    python pipeline.py corrige                      # recalcula spread_b (= taxa_mercado - taxa_ntnb)
    python pipeline.py setor                        # (re)constroi tabela setor + agrupamento macro
    python pipeline.py export                       # re-exporta o CSV a partir da base

Tabelas da base:
    spread : data, identificador, emissor, spread(vs cupom), taxa_mercado, vencimento,
             ntnb_ticker, taxa_ntnb, spread_b(vs NTN-B)   [PK: data+identificador]
    setor  : identificador(PK), emissor, cnae, setor_grupo

Seguranca: usuario e senha SO nas variaveis de ambiente COMDINHEIRO_USER e COMDINHEIRO_PASS
(nunca no codigo; o repositorio e publico).
Pasta de dados: SPREAD_INFRA_DADOS (opcional; padrao = <raiz do projeto>/dados).
"""
import os, sys, csv, json, sqlite3, unicodedata, bisect, time
import datetime as dt
from collections import defaultdict
from urllib.parse import quote

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # raiz do projeto (scripts ficam em app/)
DADOS = os.environ.get("SPREAD_INFRA_DADOS") or os.path.join(BASE_DIR, "dados")  # base fica no Drive
DB_PATH = os.path.join(DADOS, "spread_infra.db")
CSV_PATH = os.path.join(DADOS, "spread_infra.csv")
MARKER = os.path.join(DADOS, ".ultima_atualizacao")   # trava: 1 atualizacao por dia

API_URL = "https://api.comdinheiro.com.br/v1/ep1/import-data"
USERNAME = os.environ.get("COMDINHEIRO_USER", "")
PASSWORD = os.environ.get("COMDINHEIRO_PASS", "")


def _senha():
    if not USERNAME or not PASSWORD:
        raise RuntimeError("Configure as variaveis de ambiente COMDINHEIRO_USER e COMDINHEIRO_PASS "
                           "com o usuario e a senha do Comdinheiro.")
    return quote(PASSWORD, safe='')

CHUNK_DU = 150          # du por chamada (250=timeout; 150~=230s)
UPDATE_DU = 20

# colunas do relatorio (json3)
C_ID, C_EMISSOR, C_SPREAD = "Identificador", "Nome da Securitizadora", "Spread"
C_TAXA, C_VENC, C_DATA = "Taxa a Mercado", "Data de Vencimento", "Data da Análise"
C_NTNB_TICKER, C_CNAE = "NTNB_referencia_ticker", "CNAE_emissor"
C_VOLUME_PREFIX = "Volume Negociado"   # header dinamico: "Volume Negociado DD/MM/YYYY"
C_COMPRA, C_VENDA = "Taxa de Compra", "Taxa de Venda"
# duration ainda NAO esta no template debs_relatorio_TAG; quando for adicionada la,
# o parse captura sozinho (procura qualquer header contendo "duration")

# 14 NTN-Bs de referencia (para o comando `ntnb`)
TICKERS_NTNB = [
    "NTNB_06012016_15082026", "NTNB_08012020_15052025", "NTNB_12012022_15052027",
    "NTNB_10012018_15082028", "NTNB_17012024_15052029", "NTNB_10022010_15082030",
    "NTNB_14012026_15052031", "NTNB_05012022_15082032", "NTNB_04012023_15052033",
    "NTNB_07032006_15052035", "NTNB_14012026_15052037", "NTNB_10022010_15082040",
    "NTNB_15082004_15052045", "NTNB_10022010_15082050",
]

HEADERS = {"Content-Type": "application/x-www-form-urlencoded"}


# ── Helpers ─────────────────────────────────────────────────────────────────
def _num(s):
    s = (s or "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s) if s and s.lower() != "nd" else None
    except ValueError:
        return None


def _iso(ddmmyyyy):
    ddmmyyyy = (ddmmyyyy or "").strip()
    try:
        return dt.datetime.strptime(ddmmyyyy, "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return None


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


# ── API screener de debentures ──────────────────────────────────────────────
def _payload_deb(data_analise, periodos):
    inner = (
        "/FixedIncomeScreener001.php?&relat=&variaveis=EXPLODE(debs_relatorio_TAG)"
        "+PU_TAXA(taxa_compra,,)+PU_TAXA(taxa_venda,,)+PU_TAXA(duration252,,)"
        "&agrupar=&ordenar=&tipo_ativo=DEB&tipo_debenture=todos&tipo_tit_pub=todos"
        "&cnpj_emissor=&situacao=vi&data_ini_emissao=&data_fim_emissao=&check_data_emissao=1"
        "&data_ini_vencimento=&data_fim_vencimento=&check_data_vencimento=1"
        "&indexador=IPCA_mais&filtro=INCENTIVADA+LIKE+SIM&join=inner"
        "&relat_alias_automatico=cmd_alias_rf_01"
        f"&data_analise={data_analise}&periodos={periodos}"
        "&periodicidade=du_br&num_casas=4&linppag=100&salve=&salve_obs=&overwrite=0&limit_01=&pageviews=1"
    )
    return f"username={USERNAME}&password={_senha()}&URL={quote(inner, safe='')}&format=json3"


def consultar(data_analise, periodos, timeout=600):
    r = requests.post(API_URL, data=_payload_deb(data_analise, periodos), headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    w, tab = j.get("warnings") or {}, j.get("tables", {})
    tem = isinstance(tab, dict) and tab.get("tab0")
    if w:
        print(f"   [aviso] {json.dumps(w, ensure_ascii=False)}")
        if not tem:
            raise RuntimeError(f"Comdinheiro (sem dados): {w}")
    return j


def _tab_hdr(tab):
    order = sorted(tab["lin0"], key=lambda x: int(x[3:]))
    return order, {tab["lin0"][k].replace("\n", " ").strip(): k for k in order}


# ── Parsing + banco ───────────────────────────────────────────────────────────
def load_ntnb():
    """Taxas das NTN-Bs de referencia, da tabela `ntnb` do banco -> {(data, ticker): taxa}."""
    con = db()
    lookup = {(d, tk): v for d, tk, v in
              con.execute("SELECT data, ticker, taxa FROM ntnb WHERE taxa IS NOT NULL")}
    con.close()
    print(f"NTN-B: {len(lookup)} pontos carregados")
    return lookup


def parse(j, ntnb=None):
    ntnb = ntnb or {}
    tab = j.get("tables", {}).get("tab0", {})
    if not tab:
        return []
    _, hdr = _tab_hdr(tab)
    col = lambda row, name: row.get(hdr.get(name, ""), "")
    vol_key = next((k for h, k in hdr.items() if h.startswith(C_VOLUME_PREFIX)), None)
    dur_key = next((k for h, k in hdr.items() if "duration" in h.lower()), None)
    # fallback: colunas PU_TAXA anexadas na chamada (caso as do template venham vazias)
    cmp2_key = next((k for h, k in hdr.items() if h.startswith("PU_TAXA:taxa_compra")), None)
    vnd2_key = next((k for h, k in hdr.items() if h.startswith("PU_TAXA:taxa_venda")), None)
    out = []
    for lin in tab:
        if lin == "lin0":
            continue
        row = tab[lin]
        data, ident, taxa = _iso(col(row, C_DATA)), col(row, C_ID).strip(), _num(col(row, C_TAXA))
        if not data or not ident or taxa is None:
            continue
        tk = col(row, C_NTNB_TICKER).strip()
        tn = ntnb.get((data, tk)) if tk else None
        sb = round(taxa - tn, 4) if tn is not None else None
        vol = _num(row.get(vol_key, "")) if vol_key else None
        dur = _num(row.get(dur_key, "")) if dur_key else None
        tc = _num(col(row, C_COMPRA))
        if tc is None and cmp2_key:
            tc = _num(row.get(cmp2_key, ""))
        tv = _num(col(row, C_VENDA))
        if tv is None and vnd2_key:
            tv = _num(row.get(vnd2_key, ""))
        out.append((data, ident, col(row, C_EMISSOR).strip(), _num(col(row, C_SPREAD)),
                    taxa, _iso(col(row, C_VENC)), tk or None, tn, sb, vol, tc, tv, dur))
    return out


def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS spread (
        data TEXT NOT NULL, identificador TEXT NOT NULL, emissor TEXT, spread REAL,
        taxa_mercado REAL, vencimento TEXT, ntnb_ticker TEXT, taxa_ntnb REAL, spread_b REAL,
        volume REAL, PRIMARY KEY (data, identificador))""")
    con.execute("CREATE INDEX IF NOT EXISTS ix_data ON spread(data)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_ident ON spread(identificador)")
    con.execute("""CREATE TABLE IF NOT EXISTS ntnb (
        data TEXT NOT NULL, ticker TEXT NOT NULL, taxa REAL,
        PRIMARY KEY (data, ticker))""")
    for c in ("volume", "taxa_compra", "taxa_venda", "duration"):  # p/ bases antigas
        try:
            con.execute(f"ALTER TABLE spread ADD COLUMN {c} REAL")
        except sqlite3.OperationalError:
            pass
    return con


def upsert(con, rows):
    con.executemany("""INSERT INTO spread
        (data,identificador,emissor,spread,taxa_mercado,vencimento,ntnb_ticker,taxa_ntnb,spread_b,volume,
         taxa_compra,taxa_venda,duration)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(data,identificador) DO UPDATE SET
        emissor=excluded.emissor, spread=excluded.spread, taxa_mercado=excluded.taxa_mercado,
        vencimento=excluded.vencimento, ntnb_ticker=excluded.ntnb_ticker,
        taxa_ntnb=excluded.taxa_ntnb, spread_b=excluded.spread_b, volume=excluded.volume,
        taxa_compra=COALESCE(excluded.taxa_compra, spread.taxa_compra),
        taxa_venda=COALESCE(excluded.taxa_venda, spread.taxa_venda),
        duration=COALESCE(excluded.duration, spread.duration)""", rows)
    con.commit()


def stats(con):
    return con.execute("SELECT COUNT(*),MIN(data),MAX(data),COUNT(DISTINCT data) FROM spread").fetchone()


def export_csv(con):
    cols = ["data", "identificador", "emissor", "spread", "taxa_mercado",
            "vencimento", "ntnb_ticker", "taxa_ntnb", "spread_b", "volume",
            "taxa_compra", "taxa_venda", "duration"]
    cur = con.execute(f"SELECT {','.join(cols)} FROM spread ORDER BY data,identificador")
    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        w.writerows(cur)
    print(f"CSV exportado: {CSV_PATH}")


# ── Comando: backfill / update ────────────────────────────────────────────────
def cmd_backfill(data_ini, total_du):
    con, ntnb, anchor, restante = db(), load_ntnb(), data_ini, total_du
    while restante > 0:
        pedaco = min(CHUNK_DU, restante)
        print(f"-> {pedaco} du a partir de {anchor} ...", flush=True)
        # retry: espera a cota reabastecer em vez de morrer no 1o erro
        j = None
        for tent in range(1, 16):
            try:
                j = consultar(anchor, pedaco)
                break
            except Exception as e:
                print(f"   erro ({tent}/15): {str(e)[:70]} | aguardando 120s p/ cota...", flush=True)
                time.sleep(120)
        if j is None:
            print("   falhou apos varios retries. Parando (base preservada).")
            break
        rows = parse(j, ntnb)
        if not rows:
            print("   sem linhas; encerrando.")
            break
        upsert(con, rows)
        menor = min(r[0] for r in rows)
        cb = sum(1 for r in rows if r[8] is not None)
        print(f"   ok: {len(rows)} obs ({cb} c/ spread_b) | ate {menor}")
        anchor = (dt.datetime.strptime(menor, "%Y-%m-%d") - dt.timedelta(days=1)).strftime("%d/%m/%Y")
        restante -= pedaco
    n, dmin, dmax, nd = stats(con)
    print(f"BASE: {n} obs | {nd} datas | {dmin} -> {dmax}")
    con.close()


def cmd_update():
    con, ntnb = db(), load_ntnb()
    hoje = dt.date.today().strftime("%d/%m/%Y")
    print(f"-> update: ultimos {UPDATE_DU} du a partir de {hoje}")
    rows = parse(consultar(hoje, UPDATE_DU), ntnb)
    upsert(con, rows)
    n, dmin, dmax, nd = stats(con)
    print(f"upsert {len(rows)} | BASE: {n} obs | {dmin} -> {dmax}")
    con.close()


# ── Comando: ntnb (taxa ANBIMA das NTN-Bs de referencia) ────────────────────────
def cmd_ntnb(data_ini="01012014"):
    x = "+".join(t + ".taxa_anb" for t in TICKERS_NTNB)
    hoje = dt.date.today().strftime("%d%m%Y")
    inner = (f"HistoricoCotacao002.php?&x={x}&data_ini={data_ini}&data_fim={hoje}"
             "&pagina=1&d=MOEDA_ORIGINAL&g=1&m=0&info_desejada=preco&retorno=discreto"
             "&tipo_data=du_br&tipo_ajuste=todosajustes&num_casas=4&enviar_email=0&ordem_legenda=0"
             "&cabecalho_excel=modo2&ordem_data=0&rent_acum=nada&preco_nd_ant=0&base_num_indice=100"
             "&flag_num_indice=0&eixo_x=Data&startX=0&max_list_size=20&line_width=2&tipo_grafico=line&tooltip=unica&pageviews=1")
    payload = f"username={USERNAME}&password={_senha()}&URL={quote(inner, safe='')}&format=json3"
    print("-> baixando taxa ANBIMA das 14 NTN-Bs...")
    r = requests.post(API_URL, data=payload, headers=HEADERS, timeout=600)
    j = r.json() if r.headers.get("content-type", "").startswith("application/json") or r.text.strip().startswith(("{", "[")) else {}
    tabs = j.get("tables") if isinstance(j, dict) else None
    tab = tabs.get("tab1") if isinstance(tabs, dict) else None
    if not tab or "lin0" not in tab:
        aviso = j.get("warnings") if isinstance(j, dict) else None
        print(f"   AVISO: NTN-B nao retornou dados (cota/erro?). Mantendo tabela ntnb atual. {aviso or ''}")
        return
    order = sorted(tab["lin0"], key=lambda c: int(c[3:]))
    hdr = [tab["lin0"][c].replace(".taxa_anb", "") for c in order]
    tickers = hdr[1:]
    con = db()
    n = 0
    for lin in tab:
        if lin == "lin0":
            continue
        vals = [tab[lin].get(c, "") for c in order]
        d = _iso(vals[0])
        if not d:
            continue
        for i, tk in enumerate(tickers, 1):
            v = _num(vals[i]) if i < len(vals) else None
            if v is not None:
                con.execute("INSERT INTO ntnb (data,ticker,taxa) VALUES (?,?,?) "
                            "ON CONFLICT(data,ticker) DO UPDATE SET taxa=excluded.taxa", (d, tk, v))
                n += 1
    con.commit()
    con.close()
    print(f"NTN-B: {n} pontos gravados na tabela ntnb")


# ── Comando: corrige spread_b (amostra ticker trimestral + cruza NTN-B) ─────────
def _amostrar(datas, campos):
    """Puxa 1 dia por data e devolve {identificador: [(data_iso, {campo:valor})...]}."""
    saida = defaultdict(list)
    for d in datas:
        try:
            j = consultar(d, 0)
        except Exception as e:
            print(f"  {d}: ERRO {str(e)[:50]}"); continue
        tab = j.get("tables", {}).get("tab0", {})
        if not tab:
            continue
        order, hdr = _tab_hdr(tab)
        n = 0
        for lin in tab:
            if lin == "lin0":
                continue
            row = tab[lin]
            pid = row.get(hdr.get(C_ID, ""), "").strip()
            if not pid:
                continue
            di = _iso(row.get(hdr.get(C_DATA, ""), ""))
            vals = {c: (row.get(hdr.get(c, ""), "") or "").strip() for c in campos}
            saida[pid].append((di, vals))
            n += 1
        print(f"  {d}: {n} papeis")
    return saida


def cmd_remapear():
    """Preenche o spread das linhas cuja B de referencia NAO existia na data (tranches novas
    aplicadas pra tras pelo EXPLODE). Pra cada linha orfa, usa a NTN-B de vencimento mais
    proximo da B original QUE TINHA TAXA naquele dia. 100%% local — nao chama a API."""
    ntnb = load_ntnb()
    # vencimento de cada ticker (ultimos 8 chars = ddmmyyyy)
    mat = {}
    for tk in TICKERS_NTNB:
        s = tk[-8:]
        mat[tk] = dt.date(int(s[4:8]), int(s[2:4]), int(s[0:2]))
    # tickers com taxa disponivel por data
    disp = defaultdict(list)
    for (d, tk) in ntnb:
        if tk in mat:
            disp[d].append(tk)
    con = db()
    rows = con.execute(
        "SELECT data, identificador, taxa_mercado, ntnb_ticker, vencimento FROM spread "
        "WHERE taxa_mercado IS NOT NULL AND spread_b IS NULL").fetchall()
    print(f"linhas orfas (taxa ok, sem spread): {len(rows)}")
    cache, ups, sem_opcao = {}, [], 0
    for d, pid, taxa, tk0, venc in rows:
        # alvo = vencimento da B original (casada por duration); fallback = vencimento do papel
        if tk0 in mat:
            alvo = mat[tk0]
        elif venc:
            alvo = dt.date.fromisoformat(venc)
        else:
            continue
        key = (d, alvo)
        if key not in cache:
            cands = disp.get(d)
            cache[key] = min(cands, key=lambda t: abs((mat[t] - alvo).days)) if cands else None
        tk = cache[key]
        if tk is None:
            sem_opcao += 1
            continue
        tn = ntnb[(d, tk)]
        ups.append((tk, tn, round(taxa - tn, 4), d, pid))
    con.executemany("UPDATE spread SET ntnb_ticker=?, taxa_ntnb=?, spread_b=? "
                    "WHERE data=? AND identificador=?", ups)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM spread WHERE spread_b IS NOT NULL").fetchone()[0]
    print(f"remapeadas {len(ups)} | sem B disponivel na data (ficam NULL): {sem_opcao} | total c/ spread_b: {n}")
    con.close()


def recompute_spread_local():
    """Preenche spread_b das linhas que têm taxa + ticker salvos mas ainda sem NTN-B,
    cruzando com a tabela ntnb atual. LOCAL — não chama a API. Use após cmd_ntnb()."""
    ntnb = load_ntnb()
    con = db()
    rows = con.execute(
        "SELECT data,identificador,taxa_mercado,ntnb_ticker FROM spread "
        "WHERE taxa_mercado IS NOT NULL AND ntnb_ticker IS NOT NULL AND spread_b IS NULL").fetchall()
    ups = []
    for d, pid, taxa, tk in rows:
        tn = ntnb.get((d, tk))
        if tn is not None:
            ups.append((tn, round(taxa - tn, 4), d, pid))
    if ups:
        con.executemany("UPDATE spread SET taxa_ntnb=?,spread_b=? WHERE data=? AND identificador=?", ups)
        con.commit()
    con.close()
    return len(ups)


def cmd_corrige():
    ntnb = load_ntnb()
    _hoje_iso = dt.date.today().isoformat()
    datas = [f"15/{m:02d}/{y}" for y in range(2014, 2027) for m in (1, 4, 7, 10)
             if f"{y}-{m:02d}-15" <= _hoje_iso] + [dt.date.today().strftime("%d/%m/%Y")]
    print(f"Amostrando {len(datas)} datas (ticker trimestral)...")
    amost = _amostrar(datas, [C_NTNB_TICKER])
    paper = {p: sorted((di, v[C_NTNB_TICKER]) for di, v in lst if v[C_NTNB_TICKER])
             for p, lst in amost.items()}
    paper = {p: l for p, l in paper.items() if l}

    def ticker(pid, data_iso):
        lst = paper.get(pid)
        if not lst:
            return None
        dates = [x[0] for x in lst]
        i = bisect.bisect_left(dates, data_iso)
        best, bd = None, None
        for j in (i - 1, i):
            if 0 <= j < len(lst):
                diff = abs((dt.date.fromisoformat(lst[j][0]) - dt.date.fromisoformat(data_iso)).days)
                if bd is None or diff < bd:
                    bd, best = diff, lst[j][1]
        return best

    con = db()
    rows = con.execute("SELECT data,identificador,taxa_mercado FROM spread WHERE taxa_mercado IS NOT NULL").fetchall()
    ups = []
    for d, pid, taxa in rows:
        tk = ticker(pid, d)
        tn = ntnb.get((d, tk)) if tk else None
        if tn is not None:
            ups.append((tk, tn, round(taxa - tn, 4), d, pid))
    con.executemany("UPDATE spread SET ntnb_ticker=?,taxa_ntnb=?,spread_b=? WHERE data=? AND identificador=?", ups)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM spread WHERE spread_b IS NOT NULL").fetchone()[0]
    print(f"spread_b atualizado em {len(ups)} obs | {n} com spread_b")
    con.close()


# ── Comando: setor (dicionario CNAE + agrupamento macro) ────────────────────────
REGRAS_SETOR = [
    ("estacoes e redes de distribuicao de energia", "Energia - Transmissão"),
    ("transmissao de energia", "Energia - Transmissão"),
    ("iluminacao e sinalizacao", "Energia - Transmissão"),
    ("atacadista de energia", "Energia - Geração"),
    ("geracao de energia", "Energia - Geração"),
    ("distribuicao de energia", "Energia - Distribuição"),
    ("agua", "Saneamento"), ("esgoto", "Saneamento"), ("residuos", "Saneamento"),
    ("rodovias", "Transporte"), ("ferroviario", "Transporte"), ("metroviario", "Transporte"),
    ("aeroporto", "Transporte"), ("portuaria", "Transporte"), ("dutoviario", "Transporte"),
    ("terminais", "Transporte"),
    ("comunicacao multimidia", "Telecom"), ("telefonia", "Telecom"),
    ("telecomunicacoes", "Telecom"), ("provedores de acesso", "Telecom"),
    ("refino", "Óleo & Gás"), ("petroleo", "Óleo & Gás"), ("gas natural", "Óleo & Gás"),
    ("gasolina", "Óleo & Gás"), ("carburante", "Óleo & Gás"),
    ("acucar", "Açúcar & Álcool/Agro"), ("alcool", "Açúcar & Álcool/Agro"),
    ("cana-de-acucar", "Açúcar & Álcool/Agro"), ("soja", "Açúcar & Álcool/Agro"),
    ("oleos vegetais", "Açúcar & Álcool/Agro"), ("origem vegetal", "Açúcar & Álcool/Agro"),
    ("minerio", "Mineração & Siderurgia"), ("laminados", "Mineração & Siderurgia"),
    ("ferroligas", "Mineração & Siderurgia"), ("celulose", "Papel & Celulose"),
]


def _grupo(cnae):
    n = _norm(cnae)
    if not n:
        return "Holding/Outros"
    for chave, g in REGRAS_SETOR:
        if chave in n:
            return g
    return "Holding/Outros"


# Mapa MANUAL de setor (autoridade máxima): dados/remap_emissores.xlsx, colunas
# papel | emissor | Novo setor. Papel no mapa usa o setor do usuário; CNAE só classifica
# quem NÃO está no mapa. Editar o xlsx no Excel e rodar `setor` (ou esperar papel novo).
_NOME_CANONICO = {
    "Energia Elétrica - Geração": "Energia - Geração",
    "Energia Elétrica - Distribuição": "Energia - Distribuição",
    "Energia Elétrica - Transmissão": "Energia - Transmissão",
    "Energia Elétrica": "Energia - Geração",
    "Transporte e Logística": "Transporte",
    "Locação de Veículos": "Transporte",
    "TI e Telecomunicações": "Telecom",
    "Papel e Celulose": "Papel & Celulose",
}


def _mapa_manual(por_emissor=False):
    """Mapa do remap_emissores.xlsx (nomes traduzidos pros do dash).
    Padrão: {papel: setor}. Com por_emissor=True: {emissor_norm: setor}, só emissores
    com setor único no mapa — série antiga/vencida do mesmo emissor herda o setor."""
    p = os.path.join(DADOS, "remap_emissores.xlsx")
    if not os.path.exists(p):
        return {}
    try:
        from openpyxl import load_workbook
        ws = load_workbook(p, read_only=True).active
        pap, emi = {}, {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row and row[0] and row[2]:
                g = _NOME_CANONICO.get(str(row[2]).strip(), str(row[2]).strip())
                pap[str(row[0]).strip()] = g
                if row[1]:
                    emi.setdefault(_norm(str(row[1])), set()).add(g)
        if por_emissor:
            return {e: gs.pop() for e, gs in emi.items() if len(gs) == 1}
        return pap
    except Exception as e:
        print(f"  aviso: mapa manual de setor ignorado ({e})")
        return {}


def _atualiza_setor(datas, verbose=True):
    """Amostra as datas dadas e faz upsert na tabela setor (manual > CNAE > Holding/Outros)."""
    amost = _amostrar(datas, [C_EMISSOR, C_CNAE])
    manual = _mapa_manual()
    manual_em = _mapa_manual(por_emissor=True)
    dic = {}
    for pid, lst in amost.items():
        em, cn = "", ""
        for _di, v in lst:  # ordem crescente -> mantem o mais recente nao-vazio
            em = v[C_EMISSOR] or em
            cn = v[C_CNAE] or cn
        dic[pid] = (em, cn, manual.get(pid) or manual_em.get(_norm(em)) or _grupo(cn))
    con = db()
    con.execute("""CREATE TABLE IF NOT EXISTS setor (
        identificador TEXT PRIMARY KEY, emissor TEXT, cnae TEXT, setor_grupo TEXT)""")
    con.executemany("""INSERT INTO setor (identificador,emissor,cnae,setor_grupo) VALUES (?,?,?,?)
        ON CONFLICT(identificador) DO UPDATE SET emissor=excluded.emissor,
        cnae=excluded.cnae, setor_grupo=excluded.setor_grupo""",
        [(p, em, cn, g) for p, (em, cn, g) in dic.items()])
    con.commit()
    if verbose:
        print(f"Tabela setor: {len(dic)} papeis")
        for r in con.execute("SELECT setor_grupo,COUNT(*) FROM setor GROUP BY setor_grupo ORDER BY 2 DESC"):
            print(f"  {r[1]:>4}  {r[0]}")
    else:
        print(f"  setor: {len(dic)} papeis atualizados")
    con.close()


def cmd_setor():
    datas = ([f"15/06/{y}" for y in range(2014, 2027) if f"{y}-06-15" <= dt.date.today().isoformat()]
             + [dt.date.today().strftime("%d/%m/%Y")])
    print(f"Amostrando {len(datas)} datas (1/ano) para setor...")
    _atualiza_setor(datas, verbose=True)


def cmd_atualizar(force=False):
    """Rotina de atualizacao completa (rodar diariamente): NTN-B + debentures + setor.
    Trava por marcador: so roda 1x/dia (use force=True ou apague dados/.ultima_atualizacao p/ forcar)."""
    hoje_iso = dt.date.today().isoformat()
    if not force and os.path.exists(MARKER):
        try:
            if open(MARKER).read().strip() == hoje_iso:
                print("Base ja atualizada hoje — nada a fazer.")
                return
        except Exception:
            pass
    print("=== 1/3 Taxas das NTN-B de referencia ===", flush=True)
    try:
        cmd_ntnb()
    except Exception as e:
        print(f"   AVISO: NTN-B falhou ({str(e)[:60]}). Seguindo com a tabela ntnb atual.")
    print("=== 2/3 Debentures + spread ===", flush=True)
    con, ntnb = db(), load_ntnb()
    dmax = con.execute("SELECT MAX(data) FROM spread").fetchone()[0]
    hoje = dt.date.today()
    gap = (hoje - dt.date.fromisoformat(dmax)).days if dmax else UPDATE_DU
    periodos = min(max(gap + 5, UPDATE_DU), 150)  # cobre o buraco ate hoje + folga (teto seguro)
    print(f"  puxando {periodos} du a partir de {hoje.strftime('%d/%m/%Y')} (base estava em {dmax})", flush=True)
    try:
        rows = parse(consultar(hoje.strftime("%d/%m/%Y"), periodos), ntnb)
        upsert(con, rows)
        cb = sum(1 for r in rows if r[8] is not None)
        print(f"  upsert {len(rows)} obs ({cb} c/ spread_b)")
    except Exception as e:
        print(f"  ERRO ao atualizar debentures: {e}")
    con.close()
    print("=== 3/3 Setor (papeis novos) ===", flush=True)
    _atualiza_setor([hoje.strftime("%d/%m/%Y")], verbose=False)
    con = db()
    n, dmin, dmax2, nd = stats(con)
    print(f"BASE: {n} obs | {nd} datas | {dmin} -> {dmax2}")
    dmax_tx = con.execute("SELECT MAX(data) FROM spread WHERE taxa_mercado IS NOT NULL").fetchone()[0]
    dmax_sp = con.execute("SELECT MAX(data) FROM spread WHERE spread_b IS NOT NULL").fetchone()[0]
    con.close()
    if dmax_tx == dmax_sp:
        try:
            open(MARKER, "w").write(hoje_iso)   # trava o dia: base completa
        except Exception:
            pass
        print("== Atualizacao concluida ==")
    else:
        # ultimo pregao veio sem NTN-B (ANBIMA ainda nao publicou a B do dia):
        # NAO trava o dia -> retenta no proximo run/abertura ate completar
        print(f"== Parcial: debentures ate {dmax_tx}, mas NTN-B/spread ate {dmax_sp}. "
              f"Dia NAO travado — retenta a NTN-B na proxima rodada. ==")


def atualizar_leve(timeout=120):
    """Update RAPIDO p/ auto-open do dashboard: so a ponte de debentures ate hoje.
    Nao re-baixa NTN-B (usa a tabela ntnb atual) nem re-amostra setor. Timeout curto."""
    con, ntnb = db(), load_ntnb()
    dmax = con.execute("SELECT MAX(data) FROM spread").fetchone()[0]
    hoje = dt.date.today()
    gap = (hoje - dt.date.fromisoformat(dmax)).days if dmax else UPDATE_DU
    periodos = min(max(gap + 3, 5), 40)
    rows = parse(consultar(hoje.strftime("%d/%m/%Y"), periodos, timeout=timeout), ntnb)
    upsert(con, rows)
    con.close()
    return len(rows)


# ── Dispatcher ──────────────────────────────────────────────────────────────
def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "backfill":
        data = sys.argv[2] if len(sys.argv) > 2 else dt.date.today().strftime("%d/%m/%Y")
        cmd_backfill(data, int(sys.argv[3]) if len(sys.argv) > 3 else 500)
    elif cmd == "update":
        cmd_update()
    elif cmd == "atualizar":
        cmd_atualizar()
    elif cmd == "ntnb":
        cmd_ntnb()
    elif cmd == "corrige":
        cmd_corrige()
    elif cmd == "remapear":
        cmd_remapear()
    elif cmd == "setor":
        cmd_setor()
    elif cmd == "export":
        con = db(); export_csv(con); print(stats(con)); con.close()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
