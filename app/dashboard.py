"""
Dashboard — Spread de Debêntures de Infraestrutura (IPCA+)  ·  estilo TAG
Rodar:  streamlit run dashboard.py
Fonte:  dados/spread_infra.db  (tabelas: spread, setor)
"""
import os
import sqlite3
import datetime as dt

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import streamlit.components.v1 as components

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # raiz do projeto (scripts ficam em app/)
DADOS = os.environ.get("SPREAD_INFRA_DADOS") or os.path.join(BASE_DIR, "dados")  # pasta da base (Drive)
DB = os.path.join(DADOS, "spread_infra.db")   # base única, direto no Drive
IMG = os.path.join(BASE_DIR, "img")
FOTO = os.path.join(BASE_DIR, "nuvem", "base.zip")   # foto da base p/ o Streamlit Cloud (app/publicar_base.py)


def _restaura_foto():
    """Streamlit Cloud: não enxerga o Drive, então descompacta a foto da base (nuvem/base.zip).
    Só age se a base NÃO existe ou se ela mesma veio de uma foto mais antiga (marcador
    .foto_base) — a base de verdade no Drive nunca é tocada. Sem comandos st aqui
    (roda antes do set_page_config)."""
    import zipfile
    if not os.path.exists(FOTO):
        return
    marca = os.path.join(DADOS, ".foto_base")
    with zipfile.ZipFile(FOTO) as z:
        info = z.getinfo("spread_infra.db")
        ident = f"{info.CRC}-{info.file_size}"
        if os.path.exists(DB):
            if not os.path.exists(marca):
                return  # base real (Drive) — não mexe
            with open(marca) as f:
                if f.read().strip() == ident:
                    return  # já é esta foto
        os.makedirs(DADOS, exist_ok=True)
        import tempfile
        for nome in z.namelist():
            # temporário com nome único: na nuvem duas sessões podem iniciar juntas
            fd, tmp = tempfile.mkstemp(dir=DADOS, prefix=nome + ".", suffix=".tmp")
            with z.open(nome) as src, os.fdopen(fd, "wb") as dst:
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    dst.write(b)
            os.replace(tmp, os.path.join(DADOS, nome))
    with open(marca, "w") as f:
        f.write(ident)


_restaura_foto()


# Leitura acelerada SEM cópia em disco: uma conexão compartilhada com cache de
# páginas em RAM (~256MB). A 1ª consulta paga o preço do Drive; as demais leem da memória.
class _NoCloseCon:
    def __init__(self, con):
        self._c = con

    def execute(self, *a, **k):
        return self._c.execute(*a, **k)

    def commit(self):
        self._c.commit()

    def close(self):
        pass  # conexão é compartilhada — nunca fecha de verdade


@st.cache_resource
def _raw_con(foto=""):
    # foto: id da foto restaurada na nuvem; foto nova abre conexão nova no arquivo novo.
    # (sem "_" na frente, senão o st.cache_resource ignora o argumento)
    c = sqlite3.connect(DB, check_same_thread=False)
    c.execute("PRAGMA cache_size=-262144")   # ~256 MB de páginas em RAM
    return c


def _foto_atual():
    p = os.path.join(DADOS, ".foto_base")
    if not os.path.exists(p):
        return ""
    with open(p) as f:
        return f.read().strip()


def _con():
    return _NoCloseCon(_raw_con(_foto_atual()))

# ── Paleta TAG (oficial) ──
VINHO        = "#630D24"   # primária
LARANJA      = "#FF8853"   # acento, uso pontual
LARANJA_DEEP = "#E66B33"
PAPER        = "#F7F5EE"   # fundo (nunca branco puro)
OFFWHITE     = "#E6E4DB"
INK          = "#1C1816"
INK2         = "#3A3530"
INK3         = "#6A6864"
LINE         = "rgba(28,24,22,0.10)"
VERDE        = "#2F7A4E"   # fechamento (delta < 0)
VERMELHO_UP  = "#B0223A"   # abertura   (delta > 0)
FONT         = "'Aalto Sans', Tahoma, sans-serif"
# cores de setor (paleta de apoio p/ gráficos)
SETOR_CORES  = ["#002A6E", "#58C6F5", "#6BDE97", "#A485F2", "#FFBB00", "#ED5A6E", "#477C88",
                "#8A4F7D", "#C77D3A", "#3C8C6E", "#9A3B4E"]

# Gatilhos do motor de alertas (calibrados por backtest 2024-26 · docx §8)
ALERTA_Z, ALERTA_BPS = 3.0, 8.0      # camada diária
ALERTA_Z5, ALERTA_BPS5 = 2.5, 15.0   # camada acumulada de 5 pregões

import base64


def _font_face(nome, arquivo, peso):
    p = os.path.join(BASE_DIR, "fonts", arquivo)
    if not os.path.exists(p):
        return ""
    b64 = base64.b64encode(open(p, "rb").read()).decode()
    return (f"@font-face{{font-family:'Aalto Sans';src:url(data:font/otf;base64,{b64}) "
            f"format('opentype');font-weight:{peso};font-style:normal;font-display:swap;}}")


@st.cache_resource
def _fonts_css():
    """Base64 das fontes (I/O no Drive): 1x por sessão, não a cada rerun."""
    return "".join([
        _font_face("Aalto", "AaltoSans-UltraLight.otf", 200),
        _font_face("Aalto", "AaltoSans-Light.otf", 300),
        _font_face("Aalto", "AaltoSans-Regular.otf", 400),
        _font_face("Aalto", "AaltoSans-Medium.otf", 500),
        _font_face("Aalto", "AaltoSans-SemiBold.otf", 600),
        _font_face("Aalto", "AaltoSans-Bold.otf", 700),
    ])


_icon = os.path.join(IMG, "Logo_Site.png")
st.set_page_config(page_title="Spread Infra — TAG",
                   page_icon=_icon if os.path.exists(_icon) else None,
                   layout="wide", initial_sidebar_state="expanded")

# depois do set_page_config: em Streamlit < 1.46 a função cacheada conta como comando
FONTS_CSS = _fonts_css()

# ── CSS TAG ───────────────────────────────────────────────────────────────────
st.markdown(f"""<style>
{FONTS_CSS}
html, body, .stApp, [class*="css"], [data-testid="stMarkdownContainer"] {{ font-family:{FONT} !important; }}
/* botões/inputs (classes emotion novas escapam do seletor acima); ícones têm fonte própria e não são afetados */
.stApp button p, .stApp button div, [data-testid="stDownloadButton"] p,
[data-testid="stBaseButton-secondary"] p, input, select, textarea {{ font-family:{FONT} !important; }}
/* header NATIVO do Streamlit, transparente — toggle da sidebar funciona normal */
header[data-testid="stHeader"] {{ background:transparent; }}
[data-testid="stAppDeployButton"], #MainMenu {{ display:none !important; }}
[data-testid="stDecoration"], footer {{ display:none !important; }}
.stApp {{ background:{PAPER}; }}
div[data-testid="stAppViewBlockContainer"] {{ padding:2.2rem 3rem 4rem !important; max-width:none; }}

/* Sidebar vermelho vinho — comportamento nativo (abre/fecha pelo botão padrão do Streamlit) */
[data-testid="stSidebar"] {{ background:{VINHO}; }}
/* botões da sidebar (exportar/limpar): mesmo visual dos campos de filtro */
[data-testid="stSidebar"] [data-testid="stDownloadButton"] button,
[data-testid="stSidebar"] [data-testid="stButton"] button {{ background:#fff !important;
    border:none !important; border-radius:4px !important; }}
[data-testid="stSidebar"] [data-testid="stDownloadButton"] button,
[data-testid="stSidebar"] [data-testid="stDownloadButton"] button *,
[data-testid="stSidebar"] [data-testid="stButton"] button,
[data-testid="stSidebar"] [data-testid="stButton"] button * {{ color:{VINHO} !important;
    -webkit-text-fill-color:{VINHO} !important; font-weight:400 !important; font-size:0.875rem !important; }}
/* logo centralizada */
[data-testid="stSidebar"] [data-testid="stFullScreenFrame"] > div {{ margin:0 auto; }}
[data-testid="stSidebar"] [data-testid="stFullScreenFrame"] {{ display:flex; justify-content:center; }}
[data-testid="stSidebar"] [data-testid="stImage"] img {{ display:block; margin:0 auto; }}
[data-testid="stSidebar"] * {{ color:{OFFWHITE} !important; }}
[data-testid="stSidebar"] div[data-baseweb="select"] > div,
[data-testid="stSidebar"] div[data-baseweb="input"] > div {{ background:#fff !important; border-radius:4px !important; border:none !important; }}
[data-testid="stSidebar"] div[data-baseweb="select"] > div *,
[data-testid="stSidebar"] div[data-baseweb="input"] > div * {{ color:{VINHO} !important; -webkit-text-fill-color:{VINHO} !important; }}
[data-testid="stSidebar"] div[data-baseweb="input"] svg {{ fill:{VINHO} !important; }}
[data-testid="stSidebar"] span[data-baseweb="tag"] {{ background:{LARANJA} !important; border-radius:999px !important; }}
[data-testid="stSidebar"] span[data-baseweb="tag"] span {{ color:{VINHO} !important; font-weight:600 !important; }}
ul[role="listbox"] {{ background:#fff !important; }}
li[role="option"] {{ color:#333 !important; background:#fff !important; font-size:.85rem !important; }}
li[role="option"]:hover {{ background:#f6efe8 !important; }}
li[role="option"][aria-selected="true"] {{ background:{VINHO} !important; color:#fff !important; }}

/* Cabeçalho editorial */
.tag-retranca {{ font-size:.75rem; font-weight:400; letter-spacing:.16em; text-transform:uppercase; color:{VINHO}; }}
.tag-title    {{ font-size:2.5rem; font-weight:300; letter-spacing:-.02em; line-height:1.05; color:{INK}; margin:.4rem 0 .3rem; }}
.tag-badge    {{ display:inline-block; vertical-align:.85em; margin-left:.9rem; border:1.5px solid rgba(99,13,36,.45);
                color:{VINHO}; border-radius:999px; padding:.28rem .95rem; font-size:.82rem; font-weight:500;
                letter-spacing:.09em; white-space:nowrap; }}
.tag-sub      {{ font-size:.875rem; color:{INK3}; }}
/* Chips de filtro ativo (eco da sidebar, junto dos dados) */
.fchips {{ display:flex; gap:.45rem; flex-wrap:wrap; margin:.55rem 0 0; }}
.fchip  {{ display:inline-flex; align-items:center; gap:.35rem; border:1px solid rgba(99,13,36,.28);
          color:{VINHO}; border-radius:999px; padding:.22rem .75rem; font-size:.75rem; font-weight:500;
          background:rgba(99,13,36,.04); }}
.fchip.neutra {{ border-color:{LINE}; color:{INK3}; background:#fff; }}

/* KPIs — números grandes UltraLight numa faixa branca com divisórias */
.kpi-row  {{ display:grid; grid-template-columns:repeat(4,1fr); background:#fff;
            border:1px solid {LINE}; border-radius:6px; margin:1.4rem 0 0; }}
.kpi-cell {{ padding:1.4rem 1.5rem; display:flex; flex-direction:column; gap:.45rem; }}
.kpi-cell:not(:last-child) {{ border-right:1px solid {LINE}; }}
.kpi-lbl  {{ font-size:.68rem; font-weight:500; letter-spacing:.12em; text-transform:uppercase; color:{VINHO}; }}
.kpi-val  {{ font-size:2.75rem; font-weight:200; letter-spacing:-.02em; line-height:1; color:{INK}; font-variant-numeric:tabular-nums; }}
.kpi-delta {{ font-size:.8rem; font-weight:600; font-variant-numeric:tabular-nums; }}
.kpi-sub  {{ font-size:.75rem; color:{INK3}; }}

/* cards-resumo (contagem de aberturas/fechamentos nos movers) */
.delta-card {{ background:#fff; border:1px solid {LINE}; border-radius:6px; padding:.75rem .9rem; }}
.delta-lbl  {{ font-size:.62rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:#8a8783; }}
.delta-val  {{ font-size:1.15rem; font-weight:700; font-variant-numeric:tabular-nums; margin-top:.3rem; }}
/* linha compacta de Δs (contextualiza o gráfico de spread) */
.chip-row {{ display:flex; align-items:center; gap:.5rem; flex-wrap:wrap; margin:0 0 .6rem; }}
.chip-cap {{ font-size:.66rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:#8a8783; }}
.chip {{ display:inline-flex; align-items:baseline; gap:.45rem; background:#fff; border:1px solid {LINE};
        border-radius:999px; padding:.26rem .8rem; font-size:.8rem; }}
.chip .chip-l {{ font-size:.66rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:#8a8783; }}
.chip b {{ font-weight:700; font-variant-numeric:tabular-nums; }}

/* Título de bloco com grafismo diagonal ascendente.
   Ritmo de espaço = hierarquia: entre SEÇÕES 3rem; título -> conteúdo .6rem;
   entre cards da MESMA seção fica o gap padrão do Streamlit (1rem). */
.block-title {{ display:flex; align-items:center; gap:.85rem; font-size:1.4rem; font-weight:300;
    letter-spacing:-.01em; color:{VINHO}; border-bottom:1px solid rgba(28,24,22,.14);
    padding-bottom:.6rem; margin:3rem 0 .6rem; }}
.block-title svg {{ flex:none; }}
.section-title {{ font-size:.94rem; font-weight:500; color:{INK2}; margin:.1rem 0 .6rem; }}

/* inputs numéricos na área principal (busca do screening): visual dos cards, sem steppers -/+ */
.stApp div[data-testid="stNumberInput"] div[data-baseweb="input"] {{ background:#fff !important;
    border:1px solid {LINE} !important; border-radius:6px !important; }}
.stApp div[data-testid="stNumberInput"] button {{ display:none !important; }}
.stApp div[data-testid="stNumberInput"] input {{ color:{INK2} !important; font-size:.85rem !important; }}

/* Cada gráfico Plotly num card branco. box-shadow (não border/padding) p/ NÃO
   somar altura — border+padding criavam ~11px de overflow = mini-scroll no gráfico. */
div[data-testid="stPlotlyChart"] {{ background:#fff; border-radius:6px; box-shadow:0 0 0 1px {LINE}; }}
div[data-testid="stElementContainer"] {{ overflow:visible !important; }}
</style>""", unsafe_allow_html=True)


# ── Portão de acesso (Streamlit Cloud) ────────────────────────────────────────
# Na nuvem o app só abre vindo do portal da gestão (tag-gestao.streamlit.app): o
# sso_auth.py confere o token do portal e carimba a marca d'água com nome e e-mail de
# quem está vendo. É a mesma porta dos outros monitores (cópia canônica, não editar aqui).
# Precisa de SSO_SECRET nos Secrets do app, igual ao do portal; sem ele, fica TRAVADO.
# Só abre direto no PC: Windows E base real do Drive (sem o marcador .foto_base). O marcador
# sozinho não basta: ele é gravado DEPOIS da base, e na nuvem uma sessão que entrasse nesse
# intervalo passaria sem porta. Na dúvida, exige o portal.
def _portao():
    if os.name == "nt" and not os.path.exists(os.path.join(DADOS, ".foto_base")):
        return  # PC local
    import sso_auth
    # relê o segredo a cada acesso: o sso_auth só lê na importação, e colar o valor nos
    # Secrets com o app no ar não valia até um Reboot
    sso_auth.SSO_SECRET = sso_auth._get_sso_secret() or _segredo_em_secao()
    motivo = _motivo_da_recusa(sso_auth)
    if motivo:
        st.warning(motivo)
    sso_auth.require_sso()


def _segredo_em_secao():
    """SSO_SECRET colado abaixo de um [acesso] ou [auth] vira chave da seção e some da raiz
    do TOML. Vale do mesmo jeito: a posição da linha não pode travar o app."""
    try:
        for k in st.secrets:
            if hasattr(st.secrets[k], "keys") and st.secrets[k].get("SSO_SECRET"):
                return st.secrets[k]["SSO_SECRET"]
    except Exception:  # sem Secrets configurados
        pass
    return ""


def _motivo_da_recusa(sso_auth):
    """Diz POR QUE a porta vai recusar (a tela "Acesso Restrito" é igual para tudo).
    Nunca mostra o segredo nem o crachá. None = sem o que avisar."""
    import jwt
    seg = sso_auth.SSO_SECRET
    if not seg:
        return "Configuração: falta o SSO_SECRET nos Secrets deste app."
    cracha = st.query_params.get("sso_token")
    if not cracha or "sso_user" in st.session_state:
        return None
    try:
        jwt.decode(cracha, seg, algorithms=[sso_auth.SSO_ALGORITHM], leeway=30)
    except jwt.ExpiredSignatureError:
        return "O acesso do portal venceu (vale 5 minutos). Volte ao portal e clique no cartão de novo."
    except jwt.InvalidSignatureError:
        extra = " Há espaço sobrando dentro das aspas." if seg != seg.strip() else ""
        return "Configuração: o SSO_SECRET deste app é diferente do valor do portal." + extra
    except jwt.InvalidTokenError:
        return "O endereço chegou com um acesso inválido. Volte ao portal e clique no cartão de novo."
    return None


_portao()

# grafismo diagonal p/ os títulos de bloco (3 linhas ascendentes)
GRAFISMO = ("<svg width='40' height='24' viewBox='0 0 40 24'>"
            f"<line x1='0'  y1='22' x2='18' y2='2' stroke='{VINHO}'   stroke-width='2.4'/>"
            f"<line x1='7'  y1='22' x2='25' y2='2' stroke='{VINHO}'   stroke-width='2.4'/>"
            f"<line x1='14' y1='22' x2='32' y2='2' stroke='{LARANJA}' stroke-width='2.4'/></svg>")


def bloco(titulo):
    st.markdown(f"<div class='block-title'>{GRAFISMO}<span>{titulo}</span></div>", unsafe_allow_html=True)


def cabecalho():
    st.markdown(f"""
      <div class='tag-retranca'>Monitor de crédito · Renda fixa</div>
      <div class='tag-title'>Spread de debêntures de infraestrutura<span class='tag-badge'>LEI 12.431</span></div>
    """, unsafe_allow_html=True)


def kpis(itens):  # itens = [(label, valor, sub, delta_html), ...] com 4 itens
    cells = ""
    for l, v, s, d in itens:
        delta = f"<div class='kpi-delta'>{d}</div>" if d else ""
        cells += (f"<div class='kpi-cell'><div class='kpi-lbl'>{l}</div>"
                  f"<div class='kpi-val'>{v}</div>{delta}<div class='kpi-sub'>{s}</div></div>")
    st.markdown(f"<div class='kpi-row'>{cells}</div>", unsafe_allow_html=True)


def delta_chips(itens):  # itens = [(label, bps_float), ...] -> linha única de chips compactos
    chips = ""
    for lbl, bps in itens:
        if bps is None:
            cor, txt = "#bbb", "—"
        else:
            val = f"{bps:+.2f}".replace(".", ",")  # sempre 2 casas decimais
            pos, neg = bps > 0.005, bps < -0.005
            cor = VERMELHO_UP if pos else (VERDE if neg else "#9a978f")
            arr = "▲" if pos else ("▼" if neg else "•")
            txt = f"{arr} {val}"
        chips += (f"<span class='chip'><span class='chip-l'>{lbl}</span>"
                  f"<b style='color:{cor}'>{txt}</b></span>")
    st.markdown(f"<div class='chip-row'><span class='chip-cap'>Δ taxa (bps)</span>{chips}</div>",
                unsafe_allow_html=True)


def _txt_on(hexcor):
    """Cor de texto legível (branco/escuro) sobre uma cor de fundo — pros rótulos diretos."""
    h = hexcor.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return "#fff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else INK


def tag_layout(fig, height=None, margin=None):
    """Tema TAG sem sobrescrever ticksuffix/range. margin: só as chaves que diferem
    do padrão (l=44, r=48, t=28, b=30) — o l/r comum mantém os eixos alinhados."""
    lay = dict(font=dict(family=FONT, color=INK2, size=12),
               paper_bgcolor="white", plot_bgcolor="white",
               margin={**dict(l=44, r=48, t=28, b=30), **(margin or {})},
               legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=11, color=INK3)),
               colorway=SETOR_CORES)
    if height:
        lay["height"] = height
    fig.update_layout(**lay)
    fig.update_xaxes(showgrid=False, linecolor=LINE, tickcolor=LINE)
    fig.update_yaxes(gridcolor="rgba(28,24,22,0.07)", zeroline=False)
    return fig


# ── Dados ─────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=1800)
def grupos_setor():
    con = _con()
    r = [x[0] for x in con.execute(
        "SELECT DISTINCT setor_grupo FROM setor WHERE setor_grupo IS NOT NULL ORDER BY 1")]
    con.close()
    return r


@st.cache_data(ttl=1800)
def intervalo_datas():
    con = _con()
    r = con.execute("SELECT MIN(data), MAX(data) FROM spread WHERE spread_b IS NOT NULL").fetchone()
    con.close()
    return r


@st.cache_data(ttl=1800)
def opcoes_filtro():
    """Emissores e papeis disponiveis + mapa emissor->[identificadores]."""
    con = _con()
    rows = con.execute("SELECT identificador, emissor FROM setor ORDER BY emissor, identificador").fetchall()
    con.close()
    emissores = sorted({e for _, e in rows if e})
    papeis = sorted({i for i, _ in rows if i})
    emap = {}
    for i, e in rows:
        if e:
            emap.setdefault(e, []).append(i)
    return emissores, papeis, emap


@st.cache_data(ttl=1800)
def data_max_mercado(fim):
    """Último pregão com spread do MERCADO até a data final do filtro — âncora dos blocos
    de mercado. Segue a data final, mas NÃO regride quando o papel selecionado parou de ser marcado."""
    con = _con()
    r = con.execute("SELECT MAX(data) FROM spread WHERE spread_b IS NOT NULL AND data<=?",
                    (fim,)).fetchone()[0]
    con.close()
    return r


@st.cache_data(ttl=1800)
def papeis_sem_spread(data_ref):
    """Papéis marcados no dia que ficaram SEM spread — quase sempre porque a NTN-B de
    referência deles venceu (ex.: a B 2026 morreu em 15/08/2026 e órfanou o NRTB11/21).
    Retorna [(ticker_da_B, nº de papéis, exemplos)]. Conserto: pipeline.py remapear."""
    con = _con()
    rows = con.execute(
        "SELECT COALESCE(ntnb_ticker,'(sem B)'), COUNT(*), GROUP_CONCAT(identificador) "
        "FROM spread WHERE data=? AND taxa_mercado IS NOT NULL AND spread_b IS NULL "
        "GROUP BY 1 ORDER BY 2 DESC", (data_ref,)).fetchall()
    con.close()
    return rows


@st.cache_data(ttl=1800)
def ativos_sem_setor(data_ref):
    """Papéis ATIVOS na data caídos em Holding/Outros (ou sem cadastro) — novatos a mapear
    no dados/remap_emissores.xlsx. Depois do remap manual, todo Holding vivo é caso novo."""
    con = _con()
    rows = [r[0] for r in con.execute(
        "SELECT s.identificador FROM spread s LEFT JOIN setor g ON s.identificador=g.identificador "
        "WHERE s.data=? AND s.spread_b IS NOT NULL "
        "AND (g.identificador IS NULL OR g.setor_grupo='Holding/Outros') ORDER BY 1", (data_ref,))]
    con.close()
    return rows


@st.cache_data(ttl=1800)
def primeira_data_ativos(ativos):
    """Primeira marcação com spread dos papéis selecionados (~emissão, na prática)."""
    if not ativos:
        return None
    con = _con()
    r = con.execute(f"SELECT MIN(data) FROM spread WHERE identificador IN ({','.join('?'*len(ativos))}) "
                    f"AND spread_b IS NOT NULL", list(ativos)).fetchone()[0]
    con.close()
    return r


@st.cache_data(ttl=1800)
def setor_dos_ativos(ativos):
    """Setor(es) macro a que pertencem os papéis selecionados (pra comparar com a média do setor)."""
    if not ativos:
        return ()
    con = _con()
    q = (f"SELECT DISTINCT setor_grupo FROM setor "
         f"WHERE identificador IN ({','.join('?'*len(ativos))}) AND setor_grupo IS NOT NULL")
    r = tuple(sorted(x[0] for x in con.execute(q, list(ativos))))
    con.close()
    return r


# Ponderacao: CADA PAPEL CONTA 1 (media simples). O peso de cada B de referencia
# vira automaticamente a QUANTIDADE de ativos nela (10 na B27, 50 na B30 -> pesos 10/50).
# Nenhuma conta de duration/prazo. Duration da API = so' tela. Vencimento = nunca.
def _peso(peso):
    if peso == "volume":
        wx = "s.volume"
        val = "s.spread_b IS NOT NULL AND s.volume IS NOT NULL AND s.volume>0"
    else:
        wx = "1.0"
        val = "s.spread_b IS NOT NULL"
    return wx, val


@st.cache_data(ttl=1800)
def serie(inicio, fim, min_papeis, grupos, peso="prazo", ativos=(), excluir=()):
    W, VALIDO = _peso(peso)
    con = _con()
    where = f"s.data>=? AND s.data<=? AND {VALIDO}"
    params = [inicio, fim]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    q = (f"SELECT s.data, "
         f"SUM({W}*s.spread_b)/SUM({W}), "
         f"SUM({W}*s.taxa_mercado)/SUM({W}), "
         f"SUM({W}*s.taxa_ntnb)/SUM({W}), COUNT(*) "
         f"FROM spread s JOIN setor g ON s.identificador=g.identificador WHERE {where} "
         f"GROUP BY s.data HAVING COUNT(*)>=? ORDER BY s.data")
    params.append(min_papeis)
    rows = con.execute(q, params).fetchall()
    con.close()
    return rows


@st.cache_data(ttl=1800)
def por_setor(data_ref, grupos, peso="prazo", ativos=(), excluir=()):
    W, VALIDO = _peso(peso)
    con = _con()
    where = f"s.data=? AND {VALIDO}"
    params = [data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT g.setor_grupo, SUM({W}*s.spread_b)/SUM({W}), COUNT(*) FROM spread s "
        f"JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"GROUP BY g.setor_grupo HAVING COUNT(*)>=3 ORDER BY 2 DESC", params).fetchall()
    con.close()
    return rows


@st.cache_data(ttl=1800)
def peso_b_setor(data_ref, grupos, peso="prazo", ativos=(), excluir=()):
    """Peso (% do total) por (ano de vencimento da NTN-B x setor). Para barra empilhada."""
    W, VALIDO = _peso(peso)
    con = _con()
    where = f"s.data=? AND {VALIDO}"
    params = [data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT substr(s.ntnb_ticker,-4) ano, g.setor_grupo, SUM({W}) w FROM spread s "
        f"JOIN setor g ON s.identificador=g.identificador WHERE {where} GROUP BY ano, g.setor_grupo",
        params).fetchall()
    con.close()
    tot = sum(r[2] for r in rows) or 1
    anos = sorted(set(r[0] for r in rows))
    porsetor = {}
    for ano, setor, w in rows:
        porsetor.setdefault(setor, {})[ano] = 100 * w / tot
    return anos, porsetor


@st.cache_data(ttl=1800)
def peso_por_setor(data_ref, grupos, peso="prazo", ativos=(), excluir=()):
    W, VALIDO = _peso(peso)
    con = _con()
    where = f"s.data=? AND {VALIDO}"
    params = [data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT g.setor_grupo, SUM({W}) w FROM spread s "
        f"JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"GROUP BY g.setor_grupo ORDER BY 2 DESC", params).fetchall()
    con.close()
    tot = sum(r[1] for r in rows) or 1
    return [(r[0], 100 * r[1] / tot) for r in rows]


@st.cache_data(ttl=1800)
def peso_setor_tempo(inicio, fim, min_papeis, grupos, peso="prazo", ativos=(), excluir=()):
    """Série temporal do peso (% do total) de cada setor. Para área empilhada."""
    from collections import defaultdict
    W, VALIDO = _peso(peso)
    con = _con()
    where = f"s.data>=? AND s.data<=? AND {VALIDO}"
    params = [inicio, fim]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.data, g.setor_grupo, SUM({W}) w, COUNT(*) n FROM spread s "
        f"JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"GROUP BY s.data, g.setor_grupo ORDER BY s.data", params).fetchall()
    con.close()
    wdata, cdata = defaultdict(dict), defaultdict(int)
    for d, setor, w, n in rows:
        wdata[d][setor] = w
        cdata[d] += n
    datas = [d for d in sorted(wdata) if cdata[d] >= min_papeis]
    setores = sorted({s for d in datas for s in wdata[d]})
    out = {s: [] for s in setores}
    for d in datas:
        tot = sum(wdata[d].values()) or 1
        for s in setores:
            out[s].append(100 * wdata[d].get(s, 0) / tot)
    return datas, out


@st.cache_data(ttl=1800)
def volume_diario(inicio, fim, grupos, ativos=(), excluir=()):
    """Volume total negociado por dia (R$). So dias com volume (2024+)."""
    con = _con()
    where = "s.data>=? AND s.data<=? AND s.volume IS NOT NULL AND s.volume>0"
    params = [inicio, fim]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.data, SUM(s.volume) FROM spread s "
        f"JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"GROUP BY s.data ORDER BY s.data", params).fetchall()
    con.close()
    return rows


@st.cache_data(ttl=1800)
def top_movers(data_ref, grupos, ativos=(), excluir=(), inicio=None):
    """Variação da taxa a mercado (bps) por papel: dia/semana/mês/ano até data_ref,
    e 'período' = do início do filtro (inicio) até data_ref."""
    from collections import defaultdict
    con = _con()
    ini400 = (dt.date.fromisoformat(data_ref) - dt.timedelta(days=400)).isoformat()
    ini = min(inicio, ini400) if inicio else ini400
    where = "s.data>=? AND s.data<=? AND s.taxa_mercado IS NOT NULL"
    params = [ini, data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.identificador, s.data, s.taxa_mercado, s.emissor, g.setor_grupo, s.volume, "
        f"s.taxa_compra, s.taxa_venda, s.vencimento, s.duration, s.ntnb_ticker, s.spread_b "
        f"FROM spread s JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"ORDER BY s.identificador, s.data", params).fetchall()
    con.close()
    ser, sser, meta, ba, vd = defaultdict(list), defaultdict(list), {}, {}, {}
    vser = defaultdict(list)   # série de volume por papel -> neg. média POR HORIZONTE
    for ident, d, taxa, em, setor, vol, tc, tv, venc, dur, btk, sb in rows:
        ser[ident].append((d, taxa))
        if sb is not None:
            sser[ident].append((d, sb))   # série do spread de crédito (spread_b)
        meta[ident] = ((em or "")[:26], setor)
        ba[ident] = (tc, tv)           # sobrescreve a cada linha -> fica a mais recente
        vd[ident] = (venc, dur, btk)   # idem (duration e B ref do último pregão)
        vser[ident].append((d, vol or 0.0))
    ref_d = dt.date.fromisoformat(data_ref)
    alvos = {"dia": (ref_d - dt.timedelta(days=1)).isoformat(),
             "12m": (ref_d - dt.timedelta(days=365)).isoformat()}
    seg1 = (ref_d - dt.timedelta(days=ref_d.weekday())).isoformat()  # segunda-feira da semana (WTD)
    mes1 = f"{ref_d.year}-{ref_d.month:02d}-01"  # 1o dia do mês (MTD)
    jan1 = f"{ref_d.year}-01-01"
    out = []
    for ident, s in ser.items():
        ref = s[-1][1]
        ss = sser.get(ident, [])
        sref = ss[-1][1] if ss else None

        def _at(t, seq):  # último valor em/antes de t
            cand = [v for dd, v in seq if dd <= t]
            return cand[-1] if cand else None

        def _from(t, seq):  # primeiro valor em/após t
            cand = [v for dd, v in seq if dd >= t]
            return cand[0] if cand else None

        def _dbps(cur, prev):
            return round((cur - prev) * 100) if (cur is not None and prev is not None) else None

        # neg. média diária (R$ MM) POR HORIZONTE — mesma janela do Δ correspondente
        vv = vser[ident]

        def _vmed(t_from):
            vs = [v for dd, v in vv if dd >= t_from]
            return round(sum(vs) / len(vs) / 1e6, 2) if vs else 0

        row = {"Papel": ident, "Emissor": meta[ident][0], "Setor": meta[ident][1],
               "Taxa (%)": round(ref, 2),
               "vol dia": round(vv[-1][1] / 1e6, 2) if vv else 0,
               "vol sem": _vmed(seg1), "vol mês": _vmed(mes1), "vol YTD": _vmed(jan1),
               "vol 12m": _vmed(alvos["12m"]),
               "vol per": _vmed(inicio) if inicio else _vmed(ini),
               "compra": ba.get(ident, (None, None))[0], "venda": ba.get(ident, (None, None))[1],
               "venc": vd.get(ident, (None, None, None))[0], "dur": vd.get(ident, (None, None, None))[1],
               "bref": vd.get(ident, (None, None, None))[2]}
        # Δ taxa a mercado E Δ spread de crédito (spread_b), pra cada horizonte
        for k, lbl, slbl in (("dia", "Δ dia", "Δsb dia"), ("12m", "Δ 12m", "Δsb 12m")):
            row[lbl] = _dbps(ref, _at(alvos[k], s))
            row[slbl] = _dbps(sref, _at(alvos[k], ss))
        # Semana (WTD): da segunda-feira da semana corrente até a data de referência
        row["Δ sem"] = _dbps(ref, _from(seg1, s))
        row["Δsb sem"] = _dbps(sref, _from(seg1, ss))
        row["Δ mês"] = _dbps(ref, _from(mes1, s))
        row["Δsb mês"] = _dbps(sref, _from(mes1, ss))
        row["Δ YTD"] = _dbps(ref, _from(jan1, s))
        row["Δsb YTD"] = _dbps(sref, _from(jan1, ss))
        # período: da 1a taxa em/após o início do filtro até ref
        p0 = next((v for dd, v in s if inicio and dd >= inicio), None)
        row["Δ per"] = round((ref - p0) * 100) if p0 is not None else None
        sp0 = next((v for dd, v in ss if inicio and dd >= inicio), None)
        row["Δsb per"] = _dbps(sref, sp0)
        out.append(row)
    return out


@st.cache_data(ttl=1800)
def historico_ativos(fim, ativos, dias=7):
    """Histórico diário (últimos `dias` pregões) dos papéis selecionados, com Δ dia vs pregão anterior."""
    from collections import defaultdict
    con = _con()
    q = (f"SELECT data, identificador, taxa_compra, taxa_mercado, taxa_venda, spread_b, volume, duration, "
         f"emissor, vencimento "
         f"FROM spread WHERE identificador IN ({','.join('?'*len(ativos))}) AND data<=? "
         f"AND taxa_mercado IS NOT NULL ORDER BY data DESC")
    rows = con.execute(q, list(ativos) + [fim]).fetchall()
    con.close()
    por = defaultdict(list)
    for r in rows:
        if len(por[r[1]]) < dias + 1:   # +1 pra calcular o Δ do dia mais antigo exibido
            por[r[1]].append(r)
    out = []
    for pid, lst in por.items():        # lst em ordem DESC de data
        for i in range(min(dias, len(lst))):
            d, ident, tc, tm, tv, sb, vol, dur, em, venc = lst[i]
            prev = lst[i + 1][3] if i + 1 < len(lst) else None
            out.append({"data": d, "Papel": ident, "compra": tc, "Taxa (%)": tm, "venda": tv,
                        "spread": sb, "volr": vol, "duration": dur,
                        "emissor": em, "venc": venc,
                        "b_ref": (tm - sb) if (tm is not None and sb is not None) else None,
                        "delta": round((tm - prev) * 100, 1) if prev is not None else None})
    # ordena os papéis por duration (menor -> maior); dentro de cada papel, data desc
    dur_pap = {pid: next((x[7] for x in lst if x[7] is not None), None) for pid, lst in por.items()}
    out.sort(key=lambda r: r["data"], reverse=True)
    out.sort(key=lambda r: (dur_pap.get(r["Papel"]) is None, dur_pap.get(r["Papel"]) or 0, r["Papel"]))
    return out


@st.cache_data(ttl=1800)
def duration_media(data_ref, grupos, ativos, excluir):
    """Duration média (anos, API) do recorte na data — média simples, como todas as agregações."""
    con = _con()
    where = "s.data=? AND s.spread_b IS NOT NULL AND s.duration IS NOT NULL"
    params = [data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    r = con.execute(f"SELECT AVG(s.duration) FROM spread s "
                    f"JOIN setor g ON s.identificador=g.identificador WHERE {where}",
                    params).fetchone()[0]
    con.close()
    return r


@st.cache_data(ttl=1800)
def vol_medio_papel(data_ref):
    """Negociação média diária (R$ MM) por papel nos últimos 60 dias — proxy de liquidez.
    Divide pelo total de PREGÕES em que o papel foi marcado, não só pelos dias em que
    houve negócio: senão quem negocia 1 vez em 44 dias aparece tão líquido quanto quem
    negocia todo dia (o viés era justamente a favor do ilíquido)."""
    con = _con()
    rows = con.execute(
        "SELECT identificador, COALESCE(SUM(volume),0)/COUNT(*) FROM spread "
        "WHERE data>=date(?, '-60 day') AND data<=? AND taxa_mercado IS NOT NULL "
        "GROUP BY identificador", (data_ref, data_ref)).fetchall()
    con.close()
    return {r[0]: (r[1] or 0) / 1e6 for r in rows}


@st.cache_data(ttl=1800)
def curva_credito(data_ref, grupos, excluir):
    """Corte transversal da data final: (papel, emissor, setor, X, spread, vencimento).
    X = duration real quando existe (dez/2025+); senão cai pro prazo até o vencimento.
    Retorna (rows, modo) com modo em {"duration", "prazo"}."""
    con = _con()
    filtros, params_f = "", []
    if grupos:
        filtros += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params_f += list(grupos)
    if excluir:
        filtros += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params_f += list(excluir)
    _wb = _peso("prazo")[0]   # peso do papel: MESMA regra de todas as agregações
    base = ("FROM spread s JOIN setor g ON s.identificador=g.identificador "
            "WHERE s.data=? AND s.spread_b IS NOT NULL AND {extra}" + filtros)
    rows = con.execute(
        f"SELECT s.identificador, s.emissor, g.setor_grupo, s.duration, s.spread_b, {_wb} "
        + base.format(extra="s.duration IS NOT NULL"), [data_ref] + params_f).fetchall()
    if rows:
        con.close()
        return rows, "duration"
    rows = con.execute(
        f"SELECT s.identificador, s.emissor, g.setor_grupo, "
        f"(julianday(s.vencimento)-julianday(s.data))/365.25, s.spread_b, {_wb} "
        + base.format(extra="s.vencimento IS NOT NULL AND s.vencimento>s.data"),
        [data_ref] + params_f).fetchall()
    con.close()
    return rows, "prazo"


def _decil_inv(pctl):
    """Decil invertido: 1 = spread no topo da própria faixa (barato) · 10 = no fundo (caro)."""
    return min(10.0, max(1.0, round((100 - pctl) / 10, 1)))


@st.cache_data(ttl=1800)
def screening_historico(data_ref, inicio, grupos, excluir, min_obs=120):
    """Decil do spread ATUAL de cada papel vs a PRÓPRIA história no período.
    Decil invertido: 1 = spread no topo da própria faixa (barato); 10 = no fundo (caro)."""
    from collections import defaultdict
    con = _con()
    where = "s.data>=? AND s.data<=? AND s.spread_b IS NOT NULL"
    params = [inicio, data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.identificador, s.emissor, g.setor_grupo, s.data, s.spread_b, s.duration "
        f"FROM spread s JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"ORDER BY s.identificador, s.data", params).fetchall()
    con.close()
    hist, meta = defaultdict(list), {}
    for pid, em, setor, d, sb, dur in rows:
        hist[pid].append((d, sb))
        meta[pid] = (em, setor, dur)   # sobrescreve -> fica o mais recente
    out = []
    for pid, seq in hist.items():
        if len(seq) < min_obs or seq[-1][0] != data_ref:
            continue   # exige histórico mínimo e marcação no dia de referência
        atual = seq[-1][1]
        vals = [v for _, v in seq]
        pctl = 100 * sum(1 for x in vals if x <= atual) / len(vals)
        decil = _decil_inv(pctl)
        out.append({"Papel": pid, "Emissor": meta[pid][0], "Setor": meta[pid][1],
                    "dur": meta[pid][2], "spread": atual, "media": sum(vals) / len(vals),
                    "decil": decil})
    return out


@st.cache_data(ttl=1800)
def alertas_dia(data_ref, grupos, excluir, zmin=ALERTA_Z, min_bps=ALERTA_BPS, z5min=ALERTA_Z5, min5_bps=ALERTA_BPS5):
    """Detector de movimento ANORMAL de crédito, por papel:
    1) Δ spread do dia MENOS o Δ do setor sem o próprio papel (fallback: mercado) = residual;
    2) residual comparado ao desvio-padrão dos residuais do próprio papel (~1 ano, sem o dia);
    3) alerta se |residual| >= zmin×σ e >= min_bps. Grava histórico na tabela `alertas`."""
    from collections import defaultdict
    con = _con()
    ini = (dt.date.fromisoformat(data_ref) - dt.timedelta(days=420)).isoformat()
    where = "s.data>=? AND s.data<=? AND s.spread_b IS NOT NULL"
    params = [ini, data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.identificador, s.emissor, g.setor_grupo, s.data, s.spread_b, s.taxa_mercado "
        f"FROM spread s JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"ORDER BY s.identificador, s.data", params).fetchall()
    ser, meta = defaultdict(list), {}
    for pid, em, setor, d, sb, tx in rows:
        ser[pid].append((d, sb, tx))
        meta[pid] = (em, setor)
    # Δ diário por papel (só entre marcações próximas; gap > 5 dias corridos não é "dia")
    dif = defaultdict(dict)
    _ord = {}

    def _dord(d):
        v = _ord.get(d)
        if v is None:
            v = dt.date.fromisoformat(d).toordinal()
            _ord[d] = v
        return v

    for pid, seq in ser.items():
        for i in range(1, len(seq)):
            d0, s0, t0 = seq[i - 1]
            d1, s1, t1 = seq[i]
            if _dord(d1) - _dord(d0) <= 5:
                dtx = (t1 - t0) * 100 if (t1 is not None and t0 is not None) else None
                dif[pid][d1] = ((s1 - s0) * 100, dtx)
    # somas pro benchmark. O papel e' comparado com os pares do setor DESCONTANDO O
    # EMISSOR INTEIRO (nao so' ele mesmo): em setor concentrado (Suzano = 67% de Papel &
    # Celulose, grupo CSN = 61% de Min & Sider) os "pares" eram as outras emissoes do
    # mesmo emissor, entao um evento de credito do emissor se anulava sozinho.
    soma_set, soma_mkt = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    soma_se, soma_em = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    for pid, dd in dif.items():
        em, setor = meta[pid]
        for d, (ds, _) in dd.items():
            for _acc in (soma_set[(d, setor)], soma_se[(d, setor, em)],
                         soma_em[(d, em)], soma_mkt[d]):
                _acc[0] += ds
                _acc[1] += 1
    out = []
    for pid, dd in dif.items():
        em, setor = meta[pid]
        res = {}
        for d, (ds, _) in dd.items():
            ssum, sn = soma_set[(d, setor)]
            esum, en = soma_se[(d, setor, em)]
            npares = sn - en                     # pares do setor SEM o emissor inteiro
            if npares >= 3:
                bench = (ssum - esum) / npares
            else:                                # setor raso -> mercado sem o emissor
                msum, mn = soma_mkt[d]
                tsum, tn = soma_em[(d, em)]
                if mn - tn < 1:
                    continue
                bench = (msum - tsum) / (mn - tn)
            res[d] = ds - bench
        if data_ref not in res or len(res) < 40:
            continue
        hoje = res[data_ref]
        hist = [v for d, v in res.items() if d != data_ref]
        m = sum(hist) / len(hist)
        sd = (sum((x - m) ** 2 for x in hist) / len(hist)) ** 0.5
        if sd <= 0 or abs(hoje) < min_bps:
            continue
        z = (hoje - m) / sd
        if abs(z) >= zmin:
            ds_hoje, dtx_hoje = dif[pid][data_ref]
            out.append({"Papel": pid, "Emissor": em, "Setor": setor,
                        "dtaxa": round(dtx_hoje) if dtx_hoje is not None else None,
                        "dspread": round(ds_hoje, 1), "resid": round(hoje, 1),
                        "sd": round(sd, 1),
                        "z": round(abs(z), 1), "dir": 1 if hoje > 0 else -1,
                        "spread": ser[pid][-1][1]})
            continue
        # camada 2 — SANGRAMENTO LENTO: mov. próprio ACUMULADO nos últimos 5 pregões.
        # Pega o papel que anda 20-30 bps/dia por vários dias sem nenhum dia estourar o 2,5x
        # (caso NRTB11 fev/2025: -135 bps em 2 semanas com um único alerta diário).
        dias_res = sorted(res)
        if len(dias_res) >= 5 and dias_res[-1] == data_ref:
            ult5 = dias_res[-5:]
            acum = sum(res[d] for d in ult5)
            z5 = (acum - 5 * m) / (sd * 5 ** 0.5)
            if abs(z5) >= z5min and abs(acum) >= min5_bps:
                acum_raw = sum(dif[pid][d][0] for d in ult5)
                dtx5 = sum(dif[pid][d][1] for d in ult5 if dif[pid][d][1] is not None)
                out.append({"Papel": pid, "Emissor": em, "Setor": setor,
                            "dtaxa": round(dtx5),
                            "dspread": round(acum_raw, 1), "resid": round(acum, 1),
                            "sd": round(sd * 5 ** 0.5, 1),
                            "z": round(abs(z5), 1), "dir": 1 if acum > 0 else -1,
                            "spread": ser[pid][-1][1], "tipo": "5p"})
    out.sort(key=lambda r: -r["z"])
    # histórico persistente (alimenta consulta futura e, depois, push por e-mail/site)
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS alertas (
            data TEXT NOT NULL, identificador TEXT NOT NULL, emissor TEXT, setor TEXT,
            d_taxa REAL, d_spread REAL, residual REAL, z REAL, spread REAL,
            PRIMARY KEY (data, identificador))""")
        for r in out:
            con.execute("INSERT OR REPLACE INTO alertas VALUES (?,?,?,?,?,?,?,?,?)",
                        (data_ref, r["Papel"], r["Emissor"], r["Setor"], r["dtaxa"],
                         r["dspread"], r["resid"], r["z"] * r["dir"], r["spread"]))
        con.commit()
    except Exception:
        pass
    con.close()
    return out


@st.cache_data(ttl=1800)
def _mercado_residuo_base(fim):
    """Insumo dos residuais: Δ spread diário por papel + somas por (data, setor),
    por (data, setor, emissor), por (data, emissor) e por data — mesmo benchmark do
    alerta do dia: pares do setor DESCONTANDO o emissor inteiro."""
    from collections import defaultdict
    con = _con()
    rows = con.execute(
        "SELECT s.identificador, g.setor_grupo, s.data, s.spread_b, g.emissor "
        "FROM spread s JOIN setor g ON s.identificador=g.identificador "
        "WHERE s.spread_b IS NOT NULL AND s.data<=? ORDER BY s.identificador, s.data", (fim,)).fetchall()
    con.close()
    ser, setor_de, emis_de = defaultdict(list), {}, {}
    for pid, setor, d, sb, em in rows:
        ser[pid].append((d, sb))
        setor_de[pid] = setor
        emis_de[pid] = em
    dif = defaultdict(dict)
    soma_set, soma_mkt = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    soma_se, soma_em = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    _ord = {}   # memo: ~3 mil datas distintas vs ~1 milhão de parses no loop

    def _dord(d):
        v = _ord.get(d)
        if v is None:
            v = dt.date.fromisoformat(d).toordinal()
            _ord[d] = v
        return v

    for pid, seq in ser.items():
        setor, em = setor_de[pid], emis_de[pid]
        for i in range(1, len(seq)):
            d0, s0 = seq[i - 1]
            d1, s1 = seq[i]
            if _dord(d1) - _dord(d0) <= 5:
                ds = (s1 - s0) * 100
                dif[pid][d1] = ds
                for _acc in (soma_set[(d1, setor)], soma_se[(d1, setor, em)],
                             soma_em[(d1, em)], soma_mkt[d1]):
                    _acc[0] += ds
                    _acc[1] += 1
    return (dict(dif), dict(soma_set), dict(soma_mkt), setor_de,
            dict(soma_se), dict(soma_em), emis_de)


@st.cache_data(ttl=1800)
def historico_alertas_ativos(ativos, fim, zmin=ALERTA_Z, min_bps=ALERTA_BPS, z5min=ALERTA_Z5, min5_bps=ALERTA_BPS5):
    """Todos os dias em que os papéis selecionados dispararam alerta (vida inteira até fim).
    Mesmo motor do alerta diário: pares do setor sem o emissor, z com janela móvel de ~1 ano."""
    dif, soma_set, soma_mkt, setor_de, soma_se, soma_em, emis_de = _mercado_residuo_base(fim)
    out = []
    for pid in ativos:
        dd = dif.get(pid)
        if not dd:
            continue
        setor, em = setor_de.get(pid), emis_de.get(pid)
        res = []
        for d in sorted(dd):
            ds = dd[d]
            ssum, sn = soma_set.get((d, setor), (0.0, 0))
            esum, en = soma_se.get((d, setor, em), (0.0, 0))
            npares = sn - en                     # pares do setor SEM o emissor inteiro
            if npares >= 3:
                bench = (ssum - esum) / npares
            else:
                msum, mn = soma_mkt.get(d, (0.0, 0))
                tsum, tn = soma_em.get((d, em), (0.0, 0))
                if mn - tn < 1:
                    continue
                bench = (msum - tsum) / (mn - tn)
            res.append((d, ds, ds - bench))
        vals = [r[2] for r in res]
        for i in range(len(res)):
            hist = vals[max(0, i - 250):i]   # janela móvel: ~1 ano de residuais ANTES do dia
            if len(hist) < 40:
                continue
            m = sum(hist) / len(hist)
            sd = (sum((x - m) ** 2 for x in hist) / len(hist)) ** 0.5
            if sd <= 0:
                continue
            r = vals[i]
            if abs(r) >= min_bps and abs((r - m) / sd) >= zmin:
                out.append({"data": res[i][0], "Papel": pid, "dspread": round(res[i][1], 1),
                            "resid": round(r, 1), "sd": round(sd, 1),
                            "z": round(abs((r - m) / sd), 1), "dir": 1 if r > 0 else -1})
                continue
            # camada 2 — sangramento lento: acumulado de 5 pregões (só quando o diário não pegou)
            if i >= 4:
                acum = sum(vals[i - 4:i + 1])
                z5 = (acum - 5 * m) / (sd * 5 ** 0.5)
                if abs(z5) >= z5min and abs(acum) >= min5_bps:
                    acum_raw = sum(res[j][1] for j in range(i - 4, i + 1))
                    out.append({"data": res[i][0], "Papel": pid, "dspread": round(acum_raw, 1),
                                "resid": round(acum, 1), "sd": round(sd * 5 ** 0.5, 1),
                                "z": round(abs(z5), 1), "dir": 1 if acum > 0 else -1, "tipo": "5p"})
    out.sort(key=lambda x: x["data"], reverse=True)
    return out


@st.cache_data(ttl=1800)
def snapshot_hoje(data_ref, grupos, ativos, excluir):
    """Foto do dia de referência, papel a papel, respeitando o filtro (pro export)."""
    con = _con()
    where = "s.data=? AND s.taxa_mercado IS NOT NULL"
    params = [data_ref]
    if grupos:
        where += f" AND g.setor_grupo IN ({','.join('?'*len(grupos))})"
        params += list(grupos)
    if ativos:
        where += f" AND s.identificador IN ({','.join('?'*len(ativos))})"
        params += list(ativos)
    if excluir:
        where += f" AND s.identificador NOT IN ({','.join('?'*len(excluir))})"
        params += list(excluir)
    rows = con.execute(
        f"SELECT s.identificador, s.emissor, g.setor_grupo, s.vencimento, s.duration, "
        f"s.taxa_compra, s.taxa_mercado, s.taxa_venda, s.taxa_ntnb, s.spread_b, s.volume "
        f"FROM spread s JOIN setor g ON s.identificador=g.identificador WHERE {where} "
        f"ORDER BY s.identificador", params).fetchall()
    con.close()
    return rows


@st.cache_data(ttl=1800)
def series_papeis(inicio, fim, ativos):
    """Série diária de spread_b de cada papel selecionado (pro comparador)."""
    con = _con()
    q = (f"SELECT identificador, data, spread_b FROM spread "
         f"WHERE identificador IN ({','.join('?'*len(ativos))}) AND data>=? AND data<=? "
         f"AND spread_b IS NOT NULL ORDER BY data")
    rows = con.execute(q, list(ativos) + [inicio, fim]).fetchall()
    con.close()
    out = {}
    for pid, d, sb in rows:
        out.setdefault(pid, ([], []))
        out[pid][0].append(d)
        out[pid][1].append(sb)
    return out


# versão COMPACTA da linguagem visual da tabela histórica (cabe em meia largura, 11 colunas)
_TAB_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Aalto Sans',Tahoma,sans-serif;background:transparent}
.tw{border:1px solid #C9C5B8;border-radius:6px;overflow:hidden;background:#fff;
    box-shadow:0 1px 2px rgba(28,24,22,.04),0 8px 24px rgba(28,24,22,.06)}
.sc{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
thead th{background:#630D24;color:#E6E4DB;font-weight:500;font-size:10px;letter-spacing:.03em;
    text-transform:uppercase;padding:9px 4px;white-space:nowrap;text-align:center}
thead th.d{text-align:left;padding-left:10px}
thead th.k{color:#fff;font-weight:600}
thead th.s{color:rgba(230,228,219,.75)}
thead th small{font-weight:400;font-size:9px;opacity:.65}
tbody td{padding:9px 4px;white-space:nowrap;font-variant-numeric:tabular-nums;
    border-bottom:1px solid #EFEDE5;text-align:center;color:#3A3530}
tbody td.d{text-align:left;padding-left:10px}
tbody td.k{color:#1C1816;font-weight:600}
tbody td.s{color:#6A6864}
tbody tr:nth-child(odd) td{background:#fff}
tbody tr:nth-child(even) td{background:#FBFAF6}
tbody tr:hover td{background:#F5EEF0}
.pill{display:inline-flex;align-items:center;gap:2px;justify-content:center;
    min-width:44px;padding:1px 6px;border-radius:999px;font-weight:600;font-size:12px}
.pill i{font-style:normal;font-size:11px;line-height:1}
.pill.up{background:rgba(163,37,59,.10);color:#A3253B}
.pill.dn{background:rgba(46,125,91,.12);color:#2E7D5B}
.pill.fl{background:rgba(106,104,100,.10);color:#6A6864}
.dash{color:#B6B2A6}
"""


_TAB_HIST_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Aalto Sans',Tahoma,sans-serif;background:transparent}
.tw{border:1px solid #C9C5B8;border-radius:6px;overflow:hidden;background:#fff;
    box-shadow:0 1px 2px rgba(28,24,22,.04),0 8px 24px rgba(28,24,22,.06)}
.sc{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
thead th{position:sticky;top:0;background:#630D24;color:#E6E4DB;font-weight:500;
    font-size:11px;letter-spacing:.06em;text-transform:uppercase;padding:13px 14px;
    white-space:nowrap;text-align:center}
thead th.d{text-align:left;letter-spacing:.08em;padding-left:16px}
thead th.k{color:#fff;font-weight:600}
thead th.s{color:rgba(230,228,219,.75);font-weight:500}
thead th small{font-weight:400;font-size:9px;opacity:.65;letter-spacing:.04em}
/* nome do papel = faixa FORTE (dono do bloco); respiro cor-do-papel separando cada papel */
tbody tr.grp td{background:#630D24;padding:10px 16px;text-align:left;border-top:7px solid #F7F5EE}
tbody tr.grp b{font-weight:800;font-size:14px;color:#FF8853;letter-spacing:.02em}
tbody tr.grp span{font-weight:400;font-size:10px;color:#FF8853;margin-left:8px;
    text-transform:uppercase;letter-spacing:.04em}
/* cabeçalho de colunas = tira clara SUBORDINADA logo abaixo do papel */
tbody tr.chdr td{background:#F0ECE3;color:#8A8378;font-weight:600;font-size:9px;
    letter-spacing:.05em;text-transform:uppercase;padding:6px 14px;white-space:nowrap;
    text-align:center;border-bottom:1px solid #E0DCCF}
tbody tr.chdr td.d{text-align:left;padding-left:16px}
tbody tr.chdr small{font-weight:400;font-size:8px;opacity:.7}
tbody td{padding:11px 14px;white-space:nowrap;font-variant-numeric:tabular-nums;
    border-bottom:1px solid #EFEDE5;text-align:center;color:#3A3530}
tbody td.d{text-align:left;padding-left:16px;color:#3A3530}
tbody td.k{color:#1C1816;font-weight:600}
tbody td.s{color:#6A6864;font-weight:400}
tbody tr.r0 td{background:#fff}
tbody tr.r1 td{background:#FBFAF6}
tbody tr:hover td{background:#F5EEF0}
.pill{display:inline-flex;align-items:center;gap:3px;justify-content:center;
    min-width:58px;padding:2px 8px;border-radius:999px;font-weight:600;font-size:12px}
.pill i{font-style:normal;font-size:11px;line-height:1}
.pill.up{background:rgba(163,37,59,.10);color:#A3253B}
.pill.dn{background:rgba(46,125,91,.12);color:#2E7D5B}
.pill.fl{background:rgba(106,104,100,.10);color:#6A6864}
.dash{color:#B6B2A6}
.vol{display:inline-flex;flex-direction:column;align-items:center;gap:3px;min-width:72px}
.vol b{color:#1C1816;font-weight:500}
.vol .bar{display:block;width:56px;height:3px;border-radius:2px;background:#E6E4DB}
.vol .bar i{display:block;height:100%;border-radius:2px;background:#FF8853}
"""


_SETOR_ABREV = {"Mineração & Siderurgia": "Min & Sider", "Energia - Transmissão": "Transmissão",
                "Energia - Geração": "Geração", "Energia - Distribuição": "Distribuição",
                "Açúcar & Álcool/Agro": "Agro", "Papel & Celulose": "Papel & Cel",
                "Holding/Outros": "Holding"}


def _pct(v):
    return f"{v:.2f}".replace(".", ",") + "%" if v is not None else "—"


def _b1(v):
    return f"{v:+.1f}".replace(".", ",")


def _tab_height(n, n5=0):
    """Altura do iframe casada com o _TAB_CSS (thead 42px + linha 35px; selo 5p = +16)."""
    return 75 + n * 35 + n5 * 16


def render_tabela(rows, dcol, dlabel):
    """Tabela de movers no visual da tabela histórica: Papel, Emissor, Setor, Venc/Dur/Bref, Bid/Indic./Ask, Δ (pill), Neg."""
    trs = []
    def _pill(v):
        if v is None:
            return "<span class='dash'>—</span>"
        arr = "↑" if v > 0 else ("↓" if v < 0 else "→")
        # abriu (positivo) = vermelho, fechou (negativo) = verde — tanto taxa quanto spread
        cls = "up" if v > 0 else ("dn" if v < 0 else "fl")
        return f"<span class='pill {cls}'><i>{arr}</i>{v:+d}</span>"

    scol = "Δsb" + dcol[1:]   # coluna do Δ spread_b correspondente ao horizonte
    for r in rows:
        pill = _pill(r[dcol])
        pill_sb = _pill(r.get(scol))
        vol = r.get("vol" + dcol[1:], 0)   # "Δ dia" -> "vol dia": neg. média da MESMA janela
        if not vol:
            volf = "<span class='dash'>—</span>"          # ZERO negócio na janela
        elif vol < 0.1:
            volf = "&lt;0,1"                               # negocia migalha (não é zero)
        else:
            volf = f"{vol:.1f}".replace(".", ",")
        venc = r.get("venc")
        vencf = f"{venc[5:7]}/{venc[2:4]}" if venc else "—"      # AAAA-MM-DD -> mm/aa
        dur = r.get("dur")
        durf = f"{dur:.1f}".replace(".", ",") if dur is not None else "—"
        btk = r.get("bref")
        breff = f"B{btk[-2:]}" if btk and len(btk) >= 2 else "—"  # NTNB_..._15052031 -> B31
        trs.append(f"<tr><td class='d k'>{r['Papel']}</td><td class='d'>{(r['Emissor'] or '')[:12]}</td>"
                   f"<td class='d s'>{_SETOR_ABREV.get(r['Setor'], r['Setor'])}</td>"
                   f"<td class='s'>{vencf}</td>"
                   f"<td class='s'>{durf}</td>"
                   f"<td class='s'>{breff}</td>"
                   f"<td class='s'>{_pct(r.get('compra'))}</td>"
                   f"<td class='k'>{_pct(r['Taxa (%)'])}</td>"
                   f"<td class='s'>{_pct(r.get('venda'))}</td>"
                   f"<td>{pill}</td>"
                   f"<td>{pill_sb}</td>"
                   f"<td>{volf}</td></tr>")
    head = (f"<th class='d'>Papel</th><th class='d'>Emissor</th><th class='d s'>Setor</th>"
            f"<th class='s'>Venc.</th><th class='s'>Dur.<br><small>anos</small></th><th class='s'>B ref</th>"
            f"<th class='s'>Bid</th><th class='k'>Indic.</th><th class='s'>Ask</th>"
            f"<th>Δ taxa<br><small>{dlabel} · bps</small></th><th>Δ spread<br><small>{dlabel} · bps</small></th>"
            f"<th>Neg.<br><small>méd {dlabel} · R$ MM</small></th>")
    html = ("<!DOCTYPE html><html><head><style>" + _TAB_CSS + "</style></head><body>"
            f"<div class='tw'><div class='sc'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div></div></body></html>")
    components.html(html, height=_tab_height(len(rows)), scrolling=False)


def render_tabela_hist(rows):
    """Histórico diário agrupado por papel: Data, Duration, Bid/Indic./Ask, Δ dia, B ref, Spread, Volume."""
    _dur = lambda v: (f"{v:.1f}".replace(".", ",")) if v is not None else "—"
    maxvol = max([(r.get("volr") or 0) for r in rows] + [1])

    _chdr = ("<tr class='chdr'><td class='d'>Data</td>"
             "<td>Bid</td><td>Indicativa</td><td>Ask</td><td>Δ dia<br><small>bps</small></td>"
             "<td>B ref</td><td>Spread</td><td>Volume<br><small>R$ MM</small></td></tr>")
    trs, last_papel, n_grp, zebra = [], None, 0, 0
    for r in rows:
        if r["Papel"] != last_papel:
            n_grp += 1
            _venc = r.get("venc")
            _MES = {"01": "jan", "02": "fev", "03": "mar", "04": "abr", "05": "mai", "06": "jun",
                    "07": "jul", "08": "ago", "09": "set", "10": "out", "11": "nov", "12": "dez"}
            _vencf = f"{_MES.get(_venc[5:7], _venc[5:7])}/{_venc[2:4]}" if _venc else "—"
            _durf = _dur(r.get("duration"))   # 1ª linha do grupo = dia mais recente -> duration atual
            _info = (f"{(r.get('emissor') or '').strip()} · Vencimento: {_vencf} · "
                     f"Duration: {_durf} anos")
            trs.append(f"<tr class='grp'><td colspan='8'><b>{r['Papel']}</b>"
                       f"<span>{_info}</span></td></tr>")
            trs.append(_chdr)   # cabeçalho de colunas repetido em cada papel
            last_papel, zebra = r["Papel"], 0

        dlt = r["delta"]
        if dlt is None:
            pill = "<span class='dash'>—</span>"
        else:
            cls, arr = ("up", "↑") if dlt > 0 else (("dn", "↓") if dlt < 0 else ("fl", "→"))
            txt = f"{dlt:+.1f}".replace(".", ",")
            pill = f"<span class='pill {cls}'><i>{arr}</i>{txt}</span>"

        vol = r.get("volr")
        if vol:
            w = max(4, round(vol / maxvol * 100))
            volf = f"{vol/1e6:.1f}".replace(".", ",")
            volc = (f"<span class='vol'><b>{volf}</b>"
                    f"<span class='bar'><i style='width:{w}%'></i></span></span>")
        else:
            volc = "<span class='dash'>—</span>"

        d = r["data"]
        trs.append(f"<tr class='r{zebra}'>"
                   f"<td class='d'>{d[8:]}/{d[5:7]}/{d[2:4]}</td>"
                   f"<td class='s'>{_pct(r.get('compra'))}</td>"
                   f"<td class='k'>{_pct(r['Taxa (%)'])}</td>"
                   f"<td class='s'>{_pct(r.get('venda'))}</td>"
                   f"<td>{pill}</td>"
                   f"<td class='s'>{_pct(r.get('b_ref'))}</td>"
                   f"<td>{_pct(r.get('spread'))}</td>"
                   f"<td>{volc}</td></tr>")
        zebra ^= 1

    html = ("<!DOCTYPE html><html><head><style>" + _TAB_HIST_CSS + "</style></head><body>"
            f"<div class='tw'><div class='sc'><table>"
            f"<tbody>{''.join(trs)}</tbody></table></div></div></body></html>")
    components.html(html, height=30 + n_grp * 74 + len(rows) * 44, scrolling=False)


def render_alertas(rows):
    """Tabela de alertas: Δ do dia (taxa e spread), quantas vezes o movimento normal, liquidez."""
    # emissor com 2+ papéis alertando no dia = destaque (movimento de emissor, não de marcação)
    from collections import Counter
    _n_em = Counter(r["Emissor"] for r in rows)
    trs = []
    for r in rows:
        cls = "up" if r["dir"] > 0 else "dn"
        arr = "↑" if r["dir"] > 0 else "↓"
        pill = f"<span class='pill {cls}'><i>{arr}</i>{_b1(r['dspread'])}</span>"
        if r.get("tipo") == "5p":
            pill += "<br><span style='font-size:9px;color:#8a8783;letter-spacing:.03em'>ACUM. 5 PREGÕES</span>"
        _dtx = f"{r['dtaxa']:+d}" if r["dtaxa"] is not None else "—"
        _zc = "#A3253B" if r["dir"] > 0 else "#2E7D5B"
        _zf = f"{r['z']:.1f}".replace(".", ",")
        _em = (r["Emissor"] or "")[:16]
        if _n_em[r["Emissor"]] >= 2:
            _em = f"<span style='color:#E66B33;font-weight:700'>{_em}</span>"
        vol = r.get("vol")
        volf = f"{vol:.1f}".replace(".", ",") if vol else "<span class='dash'>—</span>"
        _pares = _b1(r["dspread"] - r["resid"])                    # o que o benchmark andou no dia
        _resid = f"<span style='color:{_zc};font-weight:600'>{_b1(r['resid'])}</span>"
        _sd = ("±" + f"{r['sd']:.1f}".replace(".", ",")) if r.get("sd") else "—"
        trs.append(f"<tr><td class='d k'>{r['Papel']}</td><td class='d'>{_em}</td>"
                   f"<td class='d s'>{_SETOR_ABREV.get(r['Setor'], r['Setor'])}</td>"
                   f"<td class='s'>{_dtx}</td>"
                   f"<td>{pill}</td>"
                   f"<td class='s'>{_pares}</td>"
                   f"<td>{_resid}</td>"
                   f"<td class='s'>{_sd}</td>"
                   f"<td style='color:{_zc};font-weight:700'>{_zf}×</td>"
                   f"<td class='s'>{_pct(r['spread'])}</td>"
                   f"<td>{volf}</td></tr>")
    head = ("<th class='d'>Papel</th><th class='d'>Emissor</th><th class='d s'>Setor</th>"
            "<th class='s'>Δ taxa<br><small>dia · bps</small></th><th>Δ spread<br><small>dia · bps</small></th>"
            "<th class='s'>Δ do setor<br><small>dia · bps</small></th>"
            "<th>Mov. próprio<br><small>spread − setor</small></th>"
            "<th class='s'>Passo típico<br><small>do papel · bps</small></th>"
            "<th>vs. normal<br><small>próprio ÷ típico</small></th><th class='s'>Spread</th>"
            "<th>Neg.<br><small>méd · R$ MM</small></th>")
    _n5 = sum(1 for r in rows if r.get("tipo") == "5p")
    html = ("<!DOCTYPE html><html><head><style>" + _TAB_CSS + "</style></head><body>"
            f"<div class='tw'><div class='sc'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div></div></body></html>")
    components.html(html, height=_tab_height(len(rows), _n5), scrolling=False)


def render_alertas_hist(rows):
    """Histórico de alertas da seleção, 1 linha por DIA (o alerta mais forte do dia + nº de papéis),
    com todas as variáveis da conta: Δ spread, Δ pares, resíduo, σ normal, z."""
    trs = []
    for r in rows:
        d = r["data"]
        cls = "up" if r["dir"] > 0 else "dn"
        arr = "↑" if r["dir"] > 0 else "↓"
        pill = f"<span class='pill {cls}'><i>{arr}</i>{_b1(r['dspread'])}</span>"
        if r.get("tipo") == "5p":
            pill += "<br><span style='font-size:9px;color:#8a8783;letter-spacing:.03em'>ACUM. 5 PREGÕES</span>"
        _zc = "#A3253B" if r["dir"] > 0 else "#2E7D5B"
        _zf = f"{r['z']:.1f}".replace(".", ",")
        _np = f"{r['n']} papéis" if r["n"] > 1 else "1 papel"
        _pares = _b1(r["dspread"] - r["resid"]) if r.get("resid") is not None else "—"
        _resid = (f"<span style='color:{_zc};font-weight:600'>{_b1(r['resid'])}</span>"
                  if r.get("resid") is not None else "—")
        _sd = ("±" + f"{r['sd']:.1f}".replace(".", ",")) if r.get("sd") else "—"
        trs.append(f"<tr><td class='d'>{d[8:]}/{d[5:7]}/{d[2:4]}</td>"
                   f"<td class='d k'>{r['Papel']}</td><td class='s'>{_np}</td>"
                   f"<td>{pill}</td>"
                   f"<td class='s'>{_pares}</td>"
                   f"<td>{_resid}</td>"
                   f"<td class='s'>{_sd}</td>"
                   f"<td style='color:{_zc};font-weight:700'>{_zf}×</td></tr>")
    head = ("<th class='d'>Data</th><th class='d'>Papel (líder)</th><th class='s'>Alertaram</th>"
            "<th>Δ spread<br><small>dia · bps</small></th>"
            "<th class='s'>Δ do setor<br><small>dia · bps</small></th>"
            "<th>Mov. próprio<br><small>spread − setor</small></th>"
            "<th class='s'>Passo típico<br><small>do papel · bps</small></th>"
            "<th>vs. normal<br><small>próprio ÷ típico</small></th>")
    _n5 = sum(1 for r in rows if r.get("tipo") == "5p")
    html = ("<!DOCTYPE html><html><head><style>" + _TAB_CSS + "</style></head><body>"
            f"<div class='tw'><div class='sc'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div></div></body></html>")
    components.html(html, height=_tab_height(len(rows), _n5), scrolling=False)


def render_screening(rows):
    """Tabela do screening: decil da própria história (pill: verde = barato, vermelho = caro)."""
    trs = []
    for r in rows:
        dc = r["decil"]
        cls = "dn" if dc <= 3 else ("up" if dc >= 8 else "fl")
        pill = f"<span class='pill {cls}'>{f'{dc:.1f}'.replace('.', ',')}</span>"
        durf = f"{r['dur']:.1f}".replace(".", ",") if r.get("dur") is not None else "—"
        vol = r.get("vol")
        volf = f"{vol:.1f}".replace(".", ",") if vol else "<span class='dash'>—</span>"
        trs.append(f"<tr><td class='d k'>{r['Papel']}</td><td class='d'>{(r['Emissor'] or '')[:12]}</td>"
                   f"<td class='d s'>{_SETOR_ABREV.get(r['Setor'], r['Setor'])}</td>"
                   f"<td class='s'>{durf}</td>"
                   f"<td class='k'>{_pct(r['spread'])}</td>"
                   f"<td class='s'>{_pct(r['media'])}</td>"
                   f"<td>{pill}</td>"
                   f"<td>{volf}</td></tr>")
    _dt = f"{data_ref_mkt[8:]}/{data_ref_mkt[5:7]}/{data_ref_mkt[2:4]}"   # âncora de mercado (global, em runtime)
    head = ("<th class='d'>Papel</th><th class='d'>Emissor</th><th class='d s'>Setor</th>"
            f"<th class='s'>Dur.<br><small>anos</small></th><th class='k'>Spread<br><small>{_dt}</small></th>"
            "<th class='s'>Média<br><small>período</small></th><th>Decil<br><small>1 = barato</small></th>"
            "<th>Neg.<br><small>méd · R$ MM</small></th>")
    html = ("<!DOCTYPE html><html><head><style>" + _TAB_CSS + "</style></head><body>"
            f"<div class='tw'><div class='sc'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div></div></body></html>")
    components.html(html, height=_tab_height(len(rows)), scrolling=False)


def br(v, c=2):
    return f"{v:.{c}f}".replace(".", ",")


# ── Auto-atualização na abertura (no máx. 1x/dia; à prova de falha) ─────────────
def _ultimo_pregao_esperado():
    """Último pregão que a base JÁ deveria ter: o dia útil anterior a hoje (a ANBIMA
    publica após o fechamento, então durante o dia D a base fica em D-1)."""
    d = dt.date.today() - dt.timedelta(days=1)
    while d.weekday() >= 5:          # 5 = sábado, 6 = domingo
        d -= dt.timedelta(days=1)
    return d.isoformat()


def _estado_base():
    """(dmax_taxa, dmax_spread, completo). Completo exige DUAS coisas:
    1) coerência: o último dia com taxa também tem spread (a NTN-B saiu);
    2) FRESCOR: a base alcançou o último pregão esperado (D-1 útil).
    Sem (2), uma base parada se declarava 'completa', gravava o marcador do dia e
    ficava travada sem nem tentar atualizar — foi o que segurou a base em 06/08/2026."""
    con = _con()
    a = con.execute("SELECT MAX(data) FROM spread WHERE taxa_mercado IS NOT NULL").fetchone()[0]
    b = con.execute("SELECT MAX(data) FROM spread WHERE spread_b IS NOT NULL").fetchone()[0]
    con.close()
    return a, b, (a == b and b is not None and b >= _ultimo_pregao_esperado())


def _auto_atualizar():
    marker = os.path.join(DADOS, ".ultima_atualizacao")
    hoje = dt.date.today().isoformat()
    if st.session_state.get("_base_ok_dia") == hoje:
        return  # base confirmada completa hoje — sem queries/IO a cada clique
    last = ""
    if os.path.exists(marker):
        try:
            last = open(marker).read().strip()
        except Exception:
            pass
    dmax_tx, dmax_sp, completo = _estado_base()
    # só pula se já checou hoje E a base está completa (evita ficar "travado" sem a NTN-B do dia)
    if last == hoje and completo:
        st.session_state["_base_ok_dia"] = hoje
        return
    if completo and dmax_sp and dmax_sp >= hoje:
        st.session_state["_base_ok_dia"] = hoje
        return  # base já cobre hoje
    # 1 tentativa por sessão/dia: cliques em filtros re-executam o script e NÃO devem re-chamar a API
    if st.session_state.get("_upd_dia") == hoje:
        return
    st.session_state["_upd_dia"] = hoje
    with st.spinner("Buscando os dados mais recentes no Comdinheiro…"):
        try:
            import pipeline
            pipeline.cmd_ntnb()                  # NTN-B de referência até hoje (1 chamada)
            pipeline.atualizar_leve(timeout=120)  # ponte de debêntures até hoje (1 chamada)
            pipeline.recompute_spread_local()     # preenche o spread que faltava — LOCAL, sem API
            # a B de referência de um papel pode ter VENCIDO (a B26 morreu em 15/08/2026 e
            # órfanou NRTB11/21). O upsert regrava spread_b=NULL a cada re-download dos
            # últimos pregões, então o remap tem que rodar TODO DIA, não uma vez na mão.
            pipeline.cmd_remapear()               # LOCAL, sem API
            # papéis novos sem setor? (checagem local; API só se houver)
            _c = _con()
            _novos = _c.execute(
                "SELECT COUNT(DISTINCT s.identificador) FROM spread s "
                "LEFT JOIN setor g ON s.identificador=g.identificador "
                "WHERE g.identificador IS NULL").fetchone()[0]
            _c.close()
            if _novos:
                pipeline._atualiza_setor([dt.date.today().strftime("%d/%m/%Y")], verbose=False)
            st.cache_data.clear()                 # gráficos leem a base nova
        except Exception as e:
            st.session_state["_upd_erro"] = str(e)[:300]
    # confere se o pregão esperado REALMENTE entrou na base (gravar != persistir:
    # o .db mora no Drive, e já houve caso de escrita perdida por sincronização)
    _, _dsp, _ok = _estado_base()
    if _ok:
        try:
            open(marker, "w").write(hoje)   # só trava o dia quando a base ficou completa
        except Exception:
            pass
    else:
        st.session_state["_base_atrasada"] = (_dsp, _ultimo_pregao_esperado())


_auto_atualizar()


def _sincroniza_setor_manual():
    """Aplica o dados/remap_emissores.xlsx na tabela setor (1x por sessão) — editar o
    xlsx e recarregar o dashboard já reclassifica, sem rodar pipeline na mão."""
    if st.session_state.get("_mapa_setor_ok"):
        return
    st.session_state["_mapa_setor_ok"] = True
    try:
        import pipeline
        m = pipeline._mapa_manual()
        if not m:
            return
        con = _con()
        n = 0
        for _pid, _g in m.items():
            n += con.execute("UPDATE setor SET setor_grupo=? WHERE identificador=? AND setor_grupo<>?",
                             (_g, _pid, _g)).rowcount
        con.commit()
        if n:
            st.cache_data.clear()
            st.toast(f"Mapa de setor aplicado: {n} papéis reclassificados")
    except Exception:
        pass


_sincroniza_setor_manual()

# ── Sidebar (filtros) ──────────────────────────────────────────────────────────
with st.sidebar:
    _logo = os.path.join(IMG, "logo.png")
    if os.path.exists(_logo):
        st.image(_logo, width=170)
    else:
        st.markdown("<p style='text-align:center;font-size:1.4rem;font-weight:700;margin:0.3rem 0 1rem;'>TAG</p>", unsafe_allow_html=True)
    st.markdown("<div style='margin:0.6rem 0'></div>", unsafe_allow_html=True)

    def _reset_filtros():
        # atribui os defaults explicitamente (pop não re-inicializa date_input no Streamlit)
        _a, _b = intervalo_datas()
        st.session_state["k_di"] = max(dt.date.fromisoformat(_a), dt.date(2024, 1, 1))
        st.session_state["k_df"] = dt.date.fromisoformat(_b)
        for _k in ("k_set", "k_emi", "k_pap", "k_exc"):
            st.session_state[_k] = []
        st.session_state["k_scr_min"] = None
        st.session_state["k_scr_max"] = None

    st.button("Limpar filtros", on_click=_reset_filtros, use_container_width=True)
    st.markdown("<div style='margin:0.4rem 0'></div>", unsafe_allow_html=True)
    _dmin, _dmax = intervalo_datas()
    d_min, d_max = dt.date.fromisoformat(_dmin), dt.date.fromisoformat(_dmax)
    _ci, _cf = st.columns(2)
    with _ci:
        st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin-bottom:0.2rem;'>DATA INICIAL</p>", unsafe_allow_html=True)
        di = st.date_input("Data inicial", value=max(d_min, dt.date(2024, 1, 1)), key="k_di",
                           min_value=d_min, max_value=d_max, format="DD/MM/YYYY", label_visibility="collapsed")
    with _cf:
        st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin-bottom:0.2rem;'>DATA FINAL</p>", unsafe_allow_html=True)
        dfim = st.date_input("Data final", value=d_max, min_value=d_min, max_value=d_max, key="k_df",
                             format="DD/MM/YYYY", label_visibility="collapsed")
    inicio, fim = di.isoformat(), dfim.isoformat()
    min_pap = 1 if di < dt.date(2019, 1, 1) else 20
    periodo = f"{di.strftime('%d/%m/%Y')} → {dfim.strftime('%d/%m/%Y')}"

    st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin:1rem 0 0.2rem;'>SETORES</p>", unsafe_allow_html=True)
    grupos_sel = st.multiselect("Setores", grupos_setor(), key="k_set", label_visibility="collapsed", placeholder="Todos")

    _emis, _paps, _emap = opcoes_filtro()
    st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin:1rem 0 0.2rem;'>EMISSOR</p>", unsafe_allow_html=True)
    emis_sel = st.multiselect("Emissor", _emis, key="k_emi", label_visibility="collapsed", placeholder="Todos")
    st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin:1rem 0 0.2rem;'>PAPEL</p>", unsafe_allow_html=True)
    pap_sel = st.multiselect("Papel", _paps, key="k_pap", label_visibility="collapsed", placeholder="Todos")
    _ativos = set(pap_sel)
    for _e in emis_sel:
        _ativos |= set(_emap.get(_e, []))
    ativos_sel = tuple(sorted(_ativos))
    if ativos_sel or grupos_sel:
        min_pap = 1  # com QUALQUER recorte (setor/emissor/papel), nao exigir amostra minima por dia

    st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin:1rem 0 0.2rem;'>EXCLUIR EMISSOR (outliers)</p>", unsafe_allow_html=True)
    excl_sel = st.multiselect("Excluir emissor", _emis, key="k_exc", label_visibility="collapsed", placeholder="Nenhum")
    _excl = set()
    for _e in excl_sel:
        _excl |= set(_emap.get(_e, []))
    excluir_sel = tuple(sorted(_excl))

    # Ponderacao fixa em prazo ate o vencimento (volume nao faz sentido; valor de emissao vira depois)
    peso_mode = "prazo"


# papel/emissor selecionado -> os dados DO PAPEL abrem até a 1ª marcação dele (vida inteira);
# os blocos de MERCADO (Por setor, Screening) continuam respeitando o filtro de datas da sidebar.
inicio_dados = inicio
if ativos_sel:
    _prim = primeira_data_ativos(tuple(ativos_sel))
    if _prim and _prim < inicio:
        inicio_dados = _prim
        periodo = f"{_prim[8:]}/{_prim[5:7]}/{_prim[:4]} → {dfim.strftime('%d/%m/%Y')}"

dados = serie(inicio_dados, fim, min_pap, tuple(grupos_sel), peso_mode, tuple(ativos_sel), tuple(excluir_sel))
if not dados:
    st.warning("Sem dados para o filtro selecionado.")
    st.stop()

datas = [dt.datetime.fromisoformat(r[0]) for r in dados]
spr = [r[1] for r in dados]
yld = [r[2] for r in dados]
bref = [r[3] for r in dados]
media = sum(spr) / len(spr)
atual, data_ref = spr[-1], dados[-1][0]
n_pap = dados[-1][4]
# âncora de MERCADO: blocos de mercado (Alertas, Curva, Screening, Por setor) usam o último
# pregão do mercado, mesmo quando o papel filtrado parou de ser marcado (data_ref regride)
data_ref_mkt = data_max_mercado(fim)
_volm = vol_medio_papel(data_ref_mkt)   # negociação média 60d: Alertas, Curva e Screening

# Volume diario (R$ MM) alinhado as datas -> eixo secundario nos graficos de spread/yield
_vd_rows = volume_diario(inicio_dados, fim, tuple(grupos_sel), tuple(ativos_sel), tuple(excluir_sel))
_volmap = {r[0]: r[1] / 1e6 for r in _vd_rows}
vol_y = [_volmap.get(dados[i][0]) for i in range(len(dados))]
vol_max = max([v for v in vol_y if v is not None], default=0)


def add_volume(fig):
    """Sobrepoe o volume negociado como barras translucidas num eixo secundario (direita).
    A escala usa o PERCENTIL 97 (nao o maximo): um unico dia de pico nao achata todo o
    resto da serie. Dias acima do p97 estouram o topo do eixo — e' proposital."""
    if vol_max <= 0:
        return
    _vv = sorted(v for v in vol_y if v)
    _topo = _vv[min(len(_vv) - 1, int(len(_vv) * 0.97))] * 2.4 if _vv else vol_max * 2.4
    fig.add_trace(go.Bar(x=datas, y=vol_y, yaxis="y2", name="Volume (R$ MM)",
                         marker_color="#c7c0b4", opacity=0.85,
                         marker_line_width=0,
                         hovertemplate="Vol R$ %{y:.0f} MM<extra></extra>"))
    fig.update_layout(margin=dict(r=55),
                      yaxis2=dict(overlaying="y", side="right", showgrid=False,
                                  range=[0, _topo], nticks=4,
                                  title=dict(text="Vol R$ MM", font=dict(size=10, color="#9a9186")),
                                  tickfont=dict(size=9, color="#9a9186")))


def add_sigma_bands(fig, serie, unidade="%", casas=2):
    """Desenha faixas SOMBREADAS de media ±1σ (mais forte) e ±2σ (mais clara),
    com a linha da media por cima. Bem mais visual que linhas pontilhadas."""
    if not serie:
        return
    m = sum(serie) / len(serie)
    sd = (sum((x - m) ** 2 for x in serie) / len(serie)) ** 0.5
    if sd <= 0:
        return
    # faixa externa ±2σ (bem clara) e interna ±1σ (um pouco mais forte)
    fig.add_hrect(y0=m - 2 * sd, y1=m + 2 * sd, fillcolor="rgba(99,13,36,0.05)",
                  line_width=0, layer="below")
    fig.add_hrect(y0=m - sd, y1=m + sd, fillcolor="rgba(99,13,36,0.12)",
                  line_width=0, layer="below")
    # limites das faixas (sem rotulo -> nao colide com o eixo de volume a direita)
    for _k in (1, 2):
        for _s in (1, -1):
            fig.add_hline(y=m + _s * _k * sd, line=dict(color="rgba(44,44,44,0.28)", width=0.7, dash="dot"))
    m_fmt = f"{m:.{casas}f}".replace(".", ",") + unidade
    fig.add_hline(y=m, line=dict(color=LARANJA, width=1.8, dash="dash"),
                  annotation_text=f"média {m_fmt}  (±1σ · ±2σ)", annotation_position="top left",
                  annotation_font=dict(size=10, color=LARANJA))

# ── Cabeçalho + eco dos filtros ativos (junto dos dados, não só na sidebar) ─────
cabecalho()
_fch = []
for _g in grupos_sel:
    _fch.append(f"<span class='fchip'>{_g}</span>")
for _e in emis_sel:
    _fch.append(f"<span class='fchip'>{_e}</span>")
for _p in pap_sel:
    _fch.append(f"<span class='fchip'>{_p}</span>")
for _e in excl_sel:
    _fch.append(f"<span class='fchip' style='text-decoration:line-through'>{_e}</span>")
_sem_setor = ativos_sem_setor(data_ref_mkt)
if _sem_setor:
    _lst = ", ".join(_sem_setor[:5]) + (f" +{len(_sem_setor) - 5}" if len(_sem_setor) > 5 else "")
    _fch.append(f"<span class='fchip' style='border-color:{LARANJA_DEEP};color:{LARANJA_DEEP};"
                f"background:rgba(230,107,51,.07)'>⚠ sem setor: {_lst} · mapear no remap_emissores.xlsx</span>")
if not _fch:
    _fch.append("<span class='fchip neutra'>Todos os setores</span>")
_fch.append(f"<span class='fchip neutra'>{periodo}</span>")
st.markdown(f"<div class='fchips'>{''.join(_fch)}</div>", unsafe_allow_html=True)

# aviso PERSISTENTE de base atrasada (antes era só um toast que sumia em 4s e o
# número desatualizado passava por dado bom)
_atr = st.session_state.get("_base_atrasada")
if _atr and _atr[0] and _atr[0] < _atr[1]:
    _b_br = f"{_atr[0][8:]}/{_atr[0][5:7]}"
    _e_br = f"{_atr[1][8:]}/{_atr[1][5:7]}"
    _msg = (f"**Base atrasada: último pregão na base é {_b_br}, esperado {_e_br}.** "
            f"Os números abaixo são de {_b_br}. Feche e reabra o dashboard para tentar de novo "
            f"(evite deixar duas janelas do dashboard abertas ao mesmo tempo).")
    if st.session_state.get("_upd_erro"):
        _msg += f"\n\nErro da última tentativa: `{st.session_state['_upd_erro']}`"
    st.warning(_msg)

# papéis órfãos: marcados no dia mas sem spread porque a B de referência deles secou
_orf = papeis_sem_spread(data_ref_mkt)
if _orf:
    _lin = []
    for _tk, _n, _ex in _orf:
        _b = f"B{_tk[-2:]} (venc. {_tk[-8:-6]}/{_tk[-6:-4]}/{_tk[-4:]})" if _tk != "(sem B)" else "sem B de referência"
        _lin.append(f"- **{_n} papéis** sem spread — {_b} não tem cotação: {(_ex or '')[:80]}")
    st.warning("**NTN-B de referência sem cotação** (a B provavelmente venceu). Estes papéis "
               "estão fora de todos os agregados, alertas, curva e screening:\n\n"
               + "\n".join(_lin)
               + "\n\nConserto local, sem API: `python app/pipeline.py remapear`")

# ── KPIs ──────────────────────────────────────────────────────────────────────
# percentil do spread atual no período exibido: 0 = mínimo histórico (apertado/rico),
# 100 = máximo (largo/barato). Ajuda a responder "está caro ou barato vs. a própria história?"
# decil invertido: 1 = spread mais LARGO (crédito barato, boa entrada); 10 = apertado (caro).
_pctl = 100 * sum(1 for x in spr if x <= atual) / len(spr)
_decil = _decil_inv(_pctl)
_decil_txt = f"{_decil:.1f}".replace(".", ",")


def _var_dia(cur, prev):
    """Variação vs pregão anterior, em bps, colorida (linha de delta dos KPIs)."""
    if prev is None:
        return ""
    b = (cur - prev) * 100
    cor = VERMELHO_UP if b > 0.005 else (VERDE if b < -0.005 else "#9a978f")
    arr = "▲" if b > 0.005 else ("▼" if b < -0.005 else "•")
    return (f"<span style='color:{cor}'>{arr} {f'{b:+.1f}'.replace('.', ',')} bps</span>"
            f"<span style='color:#9a978f;font-weight:400'> no dia</span>")


_prev = dados[-2] if len(dados) >= 2 else None
_durm = duration_media(data_ref, tuple(grupos_sel), tuple(ativos_sel), tuple(excluir_sel))
_durm_txt = f"duration média: {br(_durm, 1)} anos" if _durm else "taxa real"
kpis([
    ("Spread atual",        f"{br(atual)}%",   f"{_decil_txt}º Decil do Período", _var_dia(atual, _prev[1] if _prev else None)),
    ("Média do período",    f"{br(media)}%",   periodo, ""),
    ("Yield total atual",   f"{br(yld[-1])}%", f"IPCA + {br(yld[-1])}%", _var_dia(yld[-1], _prev[2] if _prev else None)),
    ("NTN-B de ref. atual", f"{br(bref[-1])}%", _durm_txt, _var_dia(bref[-1], _prev[3] if _prev else None)),
])

# ── Δs da taxa agregada por horizonte (renderizados como chips junto do gráfico
#    de spread, na seção Evolução — é ele que eles contextualizam) ────────────────
_fimd = dt.date.fromisoformat(fim)
_ds = serie((_fimd - dt.timedelta(days=430)).isoformat(), fim, min_pap, tuple(grupos_sel), peso_mode, tuple(ativos_sel), tuple(excluir_sel))
_ds = [(r[0], r[2]) for r in _ds]  # (data, taxa indicativa agregada) — Δ é sempre de TAXA
_chips_deltas = []
if len(_ds) >= 2:
    _ref = _ds[-1][1]

    def _idx(k):  # k pregões atrás
        return _ds[-1 - k][1] if len(_ds) > k else None

    def _at(target_iso):  # último spread em/antes de uma data-alvo
        cand = [v for d, v in _ds if d <= target_iso]
        return cand[-1] if cand else None

    _ano = _fimd.year
    _ytd = next((v for d, v in _ds if d >= f"{_ano}-01-01"), None)
    _deltas = [
        ("1 dia", _idx(1)),
        ("5 dias", _idx(5)),
        ("7 dias", _idx(7)),
        ("1 mês", _at((_fimd - dt.timedelta(days=30)).isoformat())),
        ("No ano", _ytd),
        ("12 meses", _at((_fimd - dt.timedelta(days=365)).isoformat())),
    ]
    _chips_deltas = [(lbl, None if past is None else (_ref - past) * 100) for lbl, past in _deltas]

# ── Conteúdo (página única, em sequência) ────────────────────────────────────────
COR_SETOR = {s: SETOR_CORES[i % len(SETOR_CORES)] for i, s in enumerate(grupos_setor())}

# ===== ALERTAS (movimentos anormais de crédito no dia) =====
bloco("Alertas")
_al = alertas_dia(data_ref_mkt, tuple(grupos_sel), tuple(excluir_sel))
_dref_al = f"{data_ref_mkt[8:]}/{data_ref_mkt[5:7]}/{data_ref_mkt[2:4]}"
if _al:
    st.markdown(f"<p class='section-title'>Spread fora do padrão do próprio papel ({_dref_al})</p>",
                unsafe_allow_html=True)
    for _r in _al:
        _r["vol"] = round(_volm.get(_r["Papel"], 0), 1)
    render_alertas(_al[:20])
else:
    st.caption(f"Sem alertas em {_dref_al}.")

# emissor/papel selecionado -> histórico de alertas DELE (quando disparou, na vida inteira)
if ativos_sel:
    _ha = historico_alertas_ativos(tuple(ativos_sel), fim)
    if _ha:
        # agrega por DIA: 1 linha por data (o alerta mais forte do dia + quantos papéis dispararam)
        _por_dia = {}
        for _r in _ha:
            _d = _por_dia.setdefault(_r["data"], {"data": _r["data"], "n": 0, "forte": _r})
            _d["n"] += 1
            if _r["z"] > _d["forte"]["z"]:
                _d["forte"] = _r
        _hd = [{"data": v["data"], "n": v["n"], "Papel": v["forte"]["Papel"],
                "dspread": v["forte"]["dspread"], "resid": v["forte"].get("resid"),
                "sd": v["forte"].get("sd"), "z": v["forte"]["z"], "dir": v["forte"]["dir"],
                "tipo": v["forte"].get("tipo")}
               for v in sorted(_por_dia.values(), key=lambda x: x["data"], reverse=True)]
        st.markdown("<p class='section-title'>Histórico de alertas da seleção</p>", unsafe_allow_html=True)
        _c1, _c2 = st.columns([1, 1])
        with _c1:
            render_alertas_hist(_hd[:30])
    else:
        st.caption("A seleção nunca disparou alerta.")

# ===== MAIORES VARIAÇÕES (logo abaixo dos KPIs) =====
bloco("Maiores variações")
# papel selecionado direto -> só o histórico; emissor -> mantém aberturas/fechamentos + histórico
_so_papel = bool(pap_sel) and not emis_sel
_mv = None if (ativos_sel and _so_papel) else top_movers(data_ref, tuple(grupos_sel), tuple(ativos_sel), tuple(excluir_sel), inicio_dados)
if _mv:
    _specs = [("Δ dia", "dia"), ("Δ sem", "semana"), ("Δ mês", "mês"),
              ("Δ YTD", "ytd"), ("Δ 12m", "12m"), ("Δ per", "periodo")]
    # data contra a qual está comparando
    _fmt = lambda iso: f"{iso[8:]}/{iso[5:7]}/{iso[:4]}"
    _hor_cur = st.session_state.get("hor_mov", "dia")
    if _hor_cur == "periodo":
        _cmp = inicio_dados  # janela exibida (expandida se houver papel selecionado)
    elif _hor_cur == "ytd":
        _jan1 = f"{data_ref[:4]}-01-01"
        _cmp = min([d for d, _v in _ds if d >= _jan1], default=_jan1) if _ds else _jan1
    elif _hor_cur == "mês":
        _mes1 = f"{data_ref[:7]}-01"
        _cmp = min([d for d, _v in _ds if d >= _mes1], default=_mes1) if _ds else _mes1
    elif _hor_cur == "semana":
        _refd = dt.date.fromisoformat(data_ref)
        _seg1 = (_refd - dt.timedelta(days=_refd.weekday())).isoformat()
        _cmp = min([d for d, _v in _ds if d >= _seg1], default=_seg1) if _ds else _seg1
    else:
        _off = {"dia": 1, "12m": 365}[_hor_cur]
        _alvo = (dt.date.fromisoformat(data_ref) - dt.timedelta(days=_off)).isoformat()
        _cmp = max([d for d, _v in _ds if d <= _alvo], default=None) if _ds else None
    _cmptxt = f"<b>{_fmt(_cmp)}</b> → <b>{_fmt(data_ref)}</b>" if _cmp else ""
    st.markdown(f"<div style='display:flex;align-items:baseline;gap:1.1rem;margin:.2rem 0 -.6rem;'>"
                f"<span style='font-size:.94rem;font-weight:600;color:{INK2};'>Horizonte</span>"
                f"<span style='font-size:.8rem;color:#8a8783;'>{_cmptxt}</span></div>", unsafe_allow_html=True)
    _hor = st.radio("Horizonte", [s[1] for s in _specs], horizontal=True, key="hor_mov",
                    format_func=lambda x: {"dia": "Dia", "semana": "Semana", "mês": "Mês",
                                           "ytd": "YTD", "12m": "12 meses", "periodo": "Período"}[x],
                    label_visibility="collapsed")
    _col = next(c for c, l in _specs if l == _hor)
    _hlbl = {"dia": "dia", "semana": "semana", "mês": "mês",
             "ytd": "YTD", "12m": "12 meses", "periodo": "período"}[_hor]
    # card-resumo: quantos abriram (taxa subiu) x fecharam (taxa caiu)
    _com = [r for r in _mv if r[_col] is not None]
    _sob = sum(1 for r in _com if r[_col] > 0)
    _cai = sum(1 for r in _com if r[_col] < 0)
    _est = sum(1 for r in _com if r[_col] == 0)
    _tot = len(_com)
    _pcent = lambda x: f"{x / _tot * 100:.0f}%" if _tot else "—"
    st.markdown(
        f"<div style='display:flex;gap:.75rem;margin:.5rem 0 1rem;'>"
        f"<div class='delta-card' style='flex:1;text-align:center'><div class='delta-lbl'>▲ Abriram · taxa subiu</div>"
        f"<div class='delta-val' style='color:{VERMELHO_UP}'>{_sob} <span style='font-size:.72rem;color:#9a978f'>({_pcent(_sob)})</span></div></div>"
        f"<div class='delta-card' style='flex:1;text-align:center'><div class='delta-lbl'>▼ Fecharam · taxa caiu</div>"
        f"<div class='delta-val' style='color:{VERDE}'>{_cai} <span style='font-size:.72rem;color:#9a978f'>({_pcent(_cai)})</span></div></div>"
        f"<div class='delta-card' style='flex:1;text-align:center'><div class='delta-lbl'>• Estáveis</div>"
        f"<div class='delta-val' style='color:#9a978f'>{_est}</div></div>"
        f"<div class='delta-card' style='flex:1;text-align:center'><div class='delta-lbl'>Total de papéis</div>"
        f"<div class='delta-val' style='color:{INK}'>{_tot}</div></div>"
        f"</div>", unsafe_allow_html=True)
    _pos = sorted([r for r in _mv if (r[_col] or 0) > 0], key=lambda r: -r[_col])[:15]
    _neg = sorted([r for r in _mv if (r[_col] or 0) < 0], key=lambda r: r[_col])[:15]
    _ca, _cf = st.columns(2)
    with _ca:
        st.markdown(f"<p style='font-size:0.8rem;font-weight:700;color:#c0392b;margin:0 0 0.3rem;'>▲ Maiores aberturas ({_hlbl})</p>", unsafe_allow_html=True)
        if _pos:
            render_tabela(_pos, _col, _hlbl)
        else:
            st.caption("Sem aberturas.")
    with _cf:
        st.markdown(f"<p style='font-size:0.8rem;font-weight:700;color:#2e8b57;margin:0 0 0.3rem;'>▼ Maiores fechamentos ({_hlbl})</p>", unsafe_allow_html=True)
        if _neg:
            render_tabela(_neg, _col, _hlbl)
        else:
            st.caption("Sem fechamentos.")
elif not ativos_sel:
    st.info("Sem dados para a tabela de variações no período.")

# histórico diário (últimos 7 pregões) quando há papel/emissor selecionado
if ativos_sel:
    _h = historico_ativos(data_ref, tuple(ativos_sel))
    if _h:
        st.markdown("<div style='margin-top:0.8rem'></div>", unsafe_allow_html=True)
        render_tabela_hist(_h)
    else:
        st.info("Sem histórico para a seleção.")

# ===== EVOLUÇÃO =====
bloco("Evolução")
st.markdown("<p class='section-title'>Spread médio ao longo do tempo</p>", unsafe_allow_html=True)
if _chips_deltas:
    delta_chips(_chips_deltas)
f1 = go.Figure()
# seleção de emissor/papel -> traz a média do setor (setor inteiro, sem o filtro de papel,
# mas RESPEITANDO o "excluir emissor" — outlier excluído sai de todas as médias)
_setores_sel = setor_dos_ativos(tuple(ativos_sel)) if ativos_sel else ()
if _setores_sel:
    _ss = serie(inicio_dados, fim, 1, _setores_sel, peso_mode, (), tuple(excluir_sel))
    _smap = {r[0]: r[1] for r in _ss}
    _sy = [_smap.get(dados[i][0]) for i in range(len(dados))]
    _slbl = "Média do setor" if len(_setores_sel) == 1 else "Média dos setores"
    f1.add_trace(go.Scatter(x=datas, y=_sy, line=dict(color=INK3, width=1.6, dash="dash"),
                            name=f"{_slbl} ({' · '.join(_setores_sel)})", connectgaps=True,
                            hovertemplate="%{x|%d/%m/%Y}<br>setor %{y:.2f}%<extra></extra>"))
_nome_spr = "Spread do filtro" if ativos_sel else "Spread médio"
f1.add_trace(go.Scatter(x=datas, y=spr, line=dict(color=VINHO, width=2.2), name=_nome_spr,
                        hovertemplate="%{x|%d/%m/%Y}<br>%{y:.2f}%<extra></extra>"))
if not ativos_sel:
    add_sigma_bands(f1, spr)
f1.update_layout(template="plotly_white", height=380, margin=dict(l=40, r=20, t=40, b=30),
                 font=dict(family=FONT), yaxis=dict(ticksuffix="%"), hovermode="x unified", showlegend=True)
add_volume(f1)
tag_layout(f1)
st.plotly_chart(f1, use_container_width=True, key="spread")

# volume diário como painel COMPLEMENTAR do gráfico de spread (mesma seção, altura reduzida)
vd = _vd_rows   # mesma consulta do eixo de volume do gráfico de spread
if vd:
    st.markdown("<p class='section-title'>Volume negociado diário</p>", unsafe_allow_html=True)
    vx = [dt.datetime.fromisoformat(r[0]) for r in vd]
    vy = [r[1] / 1e6 for r in vd]
    fv = go.Figure(go.Bar(x=vx, y=vy, marker_color=VINHO, marker_line_width=0,
                          hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:.0f} MM<extra></extra>"))
    _vmed = sum(vy) / len(vy)
    fv.add_hline(y=_vmed, line=dict(color=LARANJA, width=1.4, dash="dash"),
                 annotation_text=f"média {_vmed:,.0f} MM/dia".replace(",", "."),
                 annotation_position="top left", annotation_font=dict(size=9, color=LARANJA))
    fv.update_layout(template="plotly_white", height=200, font=dict(family=FONT),
                     yaxis=dict(title=None), showlegend=False)
    tag_layout(fv, height=200, margin=dict(t=12, b=24))
    st.plotly_chart(fv, use_container_width=True, key="volume")

# ── Comparador: 2 a 6 papéis selecionados -> uma linha de spread por papel ──────
if 2 <= len(ativos_sel) <= 6:
    st.markdown("<p class='section-title'>Comparador — spread por papel</p>", unsafe_allow_html=True)
    _sp = series_papeis(inicio_dados, fim, tuple(ativos_sel))
    _CORES_CMP = [VINHO, LARANJA, "#002A6E", "#477C88", "#A485F2", "#FFBB00"]
    fc = go.Figure()
    for _i, _pid in enumerate(sorted(_sp)):
        _dx = [dt.datetime.fromisoformat(x) for x in _sp[_pid][0]]
        fc.add_trace(go.Scatter(x=_dx, y=_sp[_pid][1], name=_pid,
                                line=dict(color=_CORES_CMP[_i % len(_CORES_CMP)], width=1.8),
                                hovertemplate=f"{_pid}<br>%{{x|%d/%m/%Y}}: %{{y:.2f}}%<extra></extra>"))
    if _setores_sel:
        _ss2 = _ss   # mesma série já buscada pro gráfico de spread
        fc.add_trace(go.Scatter(x=[dt.datetime.fromisoformat(r[0]) for r in _ss2],
                                y=[r[1] for r in _ss2], name="Média do setor",
                                line=dict(color=INK3, width=1.4, dash="dash"),
                                hovertemplate="setor %{y:.2f}%<extra></extra>"))
    fc.update_layout(template="plotly_white", height=380, margin=dict(l=40, r=20, t=30, b=30),
                     font=dict(family=FONT), yaxis=dict(ticksuffix="%"),
                     hovermode="x unified", showlegend=True)
    tag_layout(fc)
    st.plotly_chart(fc, use_container_width=True, key="comparador")

st.markdown("<p class='section-title'>Yield Total</p>", unsafe_allow_html=True)
# banda do spread: VERDE quando o yield está acima da B (spread positivo),
# VERMELHO quando cai abaixo da B (spread negativo), sobre a area cinza da NTN-B
_gup = [yld[i] if yld[i] >= bref[i] else bref[i] for i in range(len(datas))]
_rup = [yld[i] if yld[i] < bref[i] else bref[i] for i in range(len(datas))]
f3 = go.Figure()
f3.add_trace(go.Scatter(x=datas, y=bref, fill="tozeroy", fillcolor=OFFWHITE,
                        line=dict(color="#d3cfc5", width=0.8), name="NTN-B de referência",
                        hovertemplate="%{x|%d/%m/%Y}<br>B %{y:.2f}%<extra></extra>"))
f3.add_trace(go.Scatter(x=datas, y=bref, line=dict(width=0), hoverinfo="skip", showlegend=False))
f3.add_trace(go.Scatter(x=datas, y=_gup, fill="tonexty", fillcolor="rgba(110,193,72,0.88)",
                        line=dict(width=0), name="Spread positivo (acima da B)", hoverinfo="skip"))
f3.add_trace(go.Scatter(x=datas, y=bref, line=dict(width=0), hoverinfo="skip", showlegend=False))
f3.add_trace(go.Scatter(x=datas, y=_rup, fill="tonexty", fillcolor="rgba(226,80,72,0.88)",
                        line=dict(width=0), name="Spread negativo (abaixo da B)", hoverinfo="skip"))
f3.add_trace(go.Scatter(x=datas, y=yld, line=dict(color=LARANJA, width=1.8), name="Yield total",
                        hovertemplate="%{x|%d/%m/%Y}<br>yield %{y:.2f}%<extra></extra>"))
f3.update_layout(template="plotly_white", height=400,
                 font=dict(family=FONT), yaxis=dict(ticksuffix="%", range=[min(bref) - 0.4, max(yld) + 0.3]),
                 hovermode="x unified", showlegend=True)
tag_layout(f3)
st.plotly_chart(f3, use_container_width=True, key="yield")

# ===== CURVA DE CRÉDITO (spread × duration, hoje) =====
bloco("Curva de crédito")
_cc, _modo_x = curva_credito(data_ref_mkt, tuple(grupos_sel), tuple(excluir_sel))
_rot_x = "duration (anos)" if _modo_x == "duration" else "prazo até o vencimento (anos)"
_dref_br = f"{data_ref_mkt[8:]}/{data_ref_mkt[5:7]}/{data_ref_mkt[2:4]}"
_titulo_curva = "duration" if _modo_x == "duration" else "prazo"
st.markdown(f"<p class='section-title'>Spread × {_titulo_curva} ({_dref_br})</p>", unsafe_allow_html=True)
if _cc:
    _visao = st.radio("Visão da curva", ["Por papel", "Por setor"], horizontal=True,
                      key="curva_visao", label_visibility="collapsed")
    fcc = go.Figure()
    # mediana da curva por bucket (referência rich/cheap) — nas duas visões
    _bk = {}
    for pid, em, setor, dur, sb, _w in _cc:
        _bk.setdefault(round(dur), []).append(sb)
    _bx = sorted(b for b in _bk if len(_bk[b]) >= 3)
    _by = [sorted(_bk[b])[len(_bk[b]) // 2] for b in _bx] if _bx else []

    if _visao == "Por setor":
        # um ponto por setor: média ponderada pela B REF (mesma regra de TODAS as agregações)
        _agg = {}
        for pid, em, setor, dur, sb, _w in _cc:   # _w = peso do papel (vem da query, regra do _peso)
            a = _agg.setdefault(setor, [0.0, 0.0, 0.0, 0.0, 0])  # Σw·dur, Σw·sb, Σw, Σvol, n
            a[0] += _w * dur
            a[1] += _w * sb
            a[2] += _w
            a[3] += _volm.get(pid, 0)
            a[4] += 1
        for _s in sorted(_agg):
            a = _agg[_s]
            fcc.add_trace(go.Scatter(
                x=[a[0] / a[2]], y=[a[1] / a[2]], mode="markers+text", name=_s,
                text=[_s], textposition="top center", textfont=dict(size=10, color=INK2),
                marker=dict(color=COR_SETOR.get(_s, "#999"), opacity=0.9,
                            size=max(14, min(38, 12 + (a[3] ** 0.5) * 3.2)),
                            line=dict(color="rgba(28,24,22,0.35)", width=1)),
                hovertemplate=(f"{_s}<br>%{{x:.1f}} anos · spread %{{y:.2f}}%"
                               f"<br>{a[4]} papéis · R$ {a[3]:.0f} MM/dia<extra></extra>")))
        if _bx:
            fcc.add_trace(go.Scatter(x=_bx, y=_by, mode="lines", name="Mediana da curva",
                                     line=dict(color=VINHO, width=2, dash="dash"),
                                     hovertemplate="mediana %{y:.2f}%<extra></extra>"))
        # papel selecionado aparece como losango também na visão por setor
        _sel = [(pid, dur, sb) for pid, em, setor, dur, sb, _w in _cc if pid in ativos_sel] if ativos_sel else []
        if _sel:
            fcc.add_trace(go.Scatter(x=[p[1] for p in _sel], y=[p[2] for p in _sel],
                                     mode="markers+text", name="Seleção",
                                     text=[p[0] for p in _sel], textposition="top center",
                                     textfont=dict(size=10, color=INK),
                                     marker=dict(color=LARANJA, size=13, symbol="diamond",
                                                 line=dict(color=INK, width=1.2)),
                                     hovertemplate="%{text}<br>%{x:.1f}a · %{y:.2f}%<extra></extra>"))
        _ysA = sorted(a[1] / a[2] for a in _agg.values())
        _lo, _hi = _ysA[0], _ysA[-1]
        if _sel:   # garante que a seleção não fica cortada fora do eixo
            _lo = min(_lo, min(p[2] for p in _sel))
            _hi = max(_hi, max(p[2] for p in _sel))
        _rng = [_lo - 0.35, _hi + 0.45]
        _alt = 440
    else:
        # pontos por papel (cor = setor) · tamanho = liquidez (neg. média 60d)
        _por_setor = {}
        for pid, em, setor, dur, sb, _w in _cc:
            _por_setor.setdefault(setor, []).append((pid, em, dur, sb, _volm.get(pid, 0)))
        for _s in sorted(_por_setor):
            pts = _por_setor[_s]
            fcc.add_trace(go.Scatter(
                x=[p[2] for p in pts], y=[p[3] for p in pts], mode="markers", name=_s,
                marker=dict(color=COR_SETOR.get(_s, "#999"), opacity=0.75,
                            size=[max(6, min(22, 6 + (p[4] ** 0.5) * 6)) for p in pts],
                            line=dict(color="rgba(28,24,22,0.25)", width=0.5)),
                text=[f"{p[0]} · {(p[1] or '')[:24]}" for p in pts],
                hovertemplate="%{text}<br>%{x:.1f} anos · spread %{y:.2f}%<extra></extra>"))
        if _bx:
            fcc.add_trace(go.Scatter(x=_bx, y=_by, mode="lines", name="Mediana da curva",
                                     line=dict(color=VINHO, width=2, dash="dash"),
                                     hovertemplate="mediana %{y:.2f}%<extra></extra>"))
        # papéis selecionados em destaque
        if ativos_sel:
            _sel = [(pid, dur, sb) for pid, em, setor, dur, sb, _w in _cc if pid in ativos_sel]
            if _sel:
                fcc.add_trace(go.Scatter(x=[p[1] for p in _sel], y=[p[2] for p in _sel],
                                         mode="markers+text", name="Seleção",
                                         text=[p[0] for p in _sel], textposition="top center",
                                         textfont=dict(size=10, color=INK),
                                         marker=dict(color=LARANJA, size=13, symbol="diamond",
                                                     line=dict(color=INK, width=1.2)),
                                         hovertemplate="%{text}<br>%{x:.1f}a · %{y:.2f}%<extra></extra>"))
        # eixo Y clampado nos percentis (outliers em default não esmagam a curva)
        _ys = sorted(sb for _, _, _, _, sb, _ in _cc)
        _lo, _hi = _ys[max(0, len(_ys) // 50)], _ys[min(len(_ys) - 1, len(_ys) * 49 // 50)]
        _rng = [_lo - 0.3, _hi + 0.4]
        _alt = 460

    fcc.update_layout(template="plotly_white", height=_alt, margin=dict(l=40, r=20, t=30, b=40),
                      font=dict(family=FONT),
                      xaxis=dict(title=_rot_x),
                      yaxis=dict(ticksuffix="%", range=_rng),
                      showlegend=True)
    tag_layout(fcc)
    st.plotly_chart(fcc, use_container_width=True, key="curva")
else:
    st.info("Sem papéis com spread na data final do filtro.")

# ===== SCREENING HISTÓRICO (decil por papel) =====
bloco("Screening histórico")
_sc = screening_historico(data_ref_mkt, inicio, tuple(grupos_sel), tuple(excluir_sel))
# busca por faixa de spread (bps) — filtra SÓ estas tabelas, não mexe no resto do dash
_csc1, _csc2, _csc3 = st.columns([1, 1, 4])
with _csc1:
    _scr_min = st.number_input("Spread mínimo (bps)", value=None, step=25.0, format="%.0f",
                               key="k_scr_min", label_visibility="collapsed", placeholder="Spread mín (bps)")
with _csc2:
    _scr_max = st.number_input("Spread máximo (bps)", value=None, step=25.0, format="%.0f",
                               key="k_scr_max", label_visibility="collapsed", placeholder="Spread máx (bps)")
if _sc and (_scr_min is not None or _scr_max is not None):
    _sc = [r for r in _sc if (_scr_min is None or r["spread"] * 100 >= _scr_min)
           and (_scr_max is None or r["spread"] * 100 <= _scr_max)]
    with _csc3:
        st.markdown(f"<p style='margin:.55rem 0 0;font-size:.85rem;color:{INK3};'>"
                    f"{len(_sc)} papéis na faixa</p>", unsafe_allow_html=True)
if _sc:
    for _r in _sc:
        _r["vol"] = round(_volm.get(_r["Papel"], 0), 1)
    _baratos = sorted(_sc, key=lambda r: (r["decil"], -(r["vol"] or 0)))[:15]
    _caros = sorted(_sc, key=lambda r: (-r["decil"], -(r["vol"] or 0)))[:15]
    _cb, _cc2 = st.columns(2)
    with _cb:
        st.markdown("<p style='font-size:0.8rem;font-weight:700;color:#2e8b57;margin:0 0 0.3rem;'>▼ Mais baratos vs. própria história</p>", unsafe_allow_html=True)
        render_screening(_baratos)
    with _cc2:
        st.markdown("<p style='font-size:0.8rem;font-weight:700;color:#c0392b;margin:0 0 0.3rem;'>▲ Mais caros vs. própria história</p>", unsafe_allow_html=True)
        render_screening(_caros)
else:
    st.info("Sem papéis com histórico suficiente no recorte.")

# ===== POR SETOR =====
# visão de MERCADO: ignora o filtro de emissor/papel (senão degenera num setor só
# com o valor do emissor). Respeita filtro de setor e exclusões.
bloco("Por setor")
_set_destaque = setor_dos_ativos(tuple(ativos_sel)) if ativos_sel else ()
ps = por_setor(data_ref_mkt, tuple(grupos_sel), peso_mode, (), tuple(excluir_sel))
# MESMA ordem (spread desc; invertida pq barra horizontal desenha de baixo pra cima)
nomes = [r[0] for r in ps][::-1]
vals = [r[1] for r in ps][::-1]
# visual sóbrio (off-white, vinho no destaque) — igual ao resto do dash
cores_sp = [(VINHO if nomes[i] in _set_destaque else OFFWHITE) if vals[i] >= 0 else "#7a1020"
            for i in range(len(vals))]
_c_sp, _c_pw = st.columns(2)
with _c_sp:
    st.markdown(f"<p class='section-title'>Spread por setor ({_dref_br})</p>", unsafe_allow_html=True)
    fb = go.Figure(go.Bar(x=vals, y=nomes, orientation="h", marker_color=cores_sp,
                          marker_line=dict(color="rgba(28,24,22,0.22)", width=1),
                          text=[f"{br(v)}%" for v in vals], textposition="outside",
                          hovertemplate="%{y}<br>%{x:.2f}%<extra></extra>"))
    # folga no eixo pro rótulo externo não cortar na borda
    _vmin, _vmax = min(vals + [0]), max(vals + [0])
    fb.update_layout(template="plotly_white", height=420, font=dict(family=FONT),
                     xaxis=dict(ticksuffix="%", range=[_vmin - (_vmax - _vmin) * 0.14,
                                                       _vmax + (_vmax - _vmin) * 0.14]),
                     showlegend=False)
    tag_layout(fb, height=420, margin=dict(l=10, r=20, t=10))
    st.plotly_chart(fb, use_container_width=True, key="setor")
with _c_pw:
    st.markdown(f"<p class='section-title'>Peso na carteira ({_dref_br})</p>", unsafe_allow_html=True)
    psg = peso_por_setor(data_ref_mkt, tuple(grupos_sel), peso_mode, (), tuple(excluir_sel))
    fps = go.Figure(go.Pie(labels=[r[0] for r in psg], values=[r[1] for r in psg], hole=0.5,
                           marker_colors=[COR_SETOR.get(r[0], "#999") for r in psg], sort=False,
                           hovertemplate="%{label}<br>%{value:.1f}%<extra></extra>",
                           textinfo="label+percent", textfont_size=10))
    fps.update_layout(template="plotly_white", height=420, font=dict(family=FONT), showlegend=False)
    tag_layout(fps, height=420, margin=dict(l=10, r=20, t=10))
    st.plotly_chart(fps, use_container_width=True, key="pesosetor")

st.markdown("<p class='section-title'>Peso por setor ao longo do tempo</p>", unsafe_allow_html=True)
dts_a, area = peso_setor_tempo(inicio, fim, min_pap, tuple(grupos_sel), peso_mode, (), tuple(excluir_sel))
if dts_a:
    xdt = [dt.datetime.fromisoformat(d) for d in dts_a]
    _ordem_area = sorted(area, key=lambda x: -sum(area[x]))
    _top_area = set(_ordem_area[:4])   # 4 maiores: rótulo direto na faixa, fora da legenda
    fa = go.Figure()
    for s in _ordem_area:
        fa.add_trace(go.Scatter(x=xdt, y=area[s], mode="lines", stackgroup="one", name=s,
                                showlegend=(s not in _top_area),
                                line=dict(width=0.4, color=COR_SETOR.get(s, "#999")),
                                fillcolor=COR_SETOR.get(s, "#999"),
                                hovertemplate=f"{s}<br>%{{x|%d/%m/%Y}}: %{{y:.1f}}%<extra></extra>"))
    # rótulo direto no meio da faixa, borda direita, na cor legível sobre a série
    _cum = 0.0
    for s in _ordem_area:
        _v = area[s][-1]
        if s in _top_area and _v > 4:
            fa.add_annotation(x=xdt[-1], y=_cum + _v / 2, text=s, xanchor="right", xshift=-6,
                              showarrow=False,
                              font=dict(size=10.5, color=_txt_on(COR_SETOR.get(s, "#999")), family=FONT))
        _cum += _v
    fa.update_layout(template="plotly_white", height=360,
                     font=dict(family=FONT), yaxis=dict(ticksuffix="%", range=[0, 100]),
                     hovermode="x unified")
    tag_layout(fa, margin=dict(t=56))
    st.plotly_chart(fa, use_container_width=True, key="areasetortempo")

st.markdown(f"<p class='section-title'>Composição — NTN-B ref. × Setor ({_dref_br})</p>", unsafe_allow_html=True)
anos, porsetor = peso_b_setor(data_ref_mkt, tuple(grupos_sel), peso_mode, (), tuple(excluir_sel))
ordem = sorted(porsetor, key=lambda s: -sum(porsetor[s].values()))
fpb = go.Figure()
for s in ordem:
    fpb.add_trace(go.Bar(name=s, x=anos, y=[porsetor[s].get(a, 0) for a in anos],
                         marker_color=COR_SETOR.get(s, "#999"),
                         hovertemplate=f"{s}<br>NTN-B %{{x}}: %{{y:.1f}}%<extra></extra>"))
# rótulo direto dos 3 maiores setores, na barra em que cada um mais pesa
_top_b = set(ordem[:3])
_acum = {a: 0.0 for a in anos}
_lbl_pos = {}
for s in ordem:
    for a in anos:
        v = porsetor[s].get(a, 0)
        if s in _top_b and v > 0 and (s not in _lbl_pos or v > _lbl_pos[s][2]):
            _lbl_pos[s] = (a, _acum[a] + v / 2, v)
        _acum[a] += v
for s, (a, y, v) in _lbl_pos.items():
    if v > 2.5:
        # eixo de CATEGORIA: x numérico = índice da categoria (string "2035" viraria índice 2035!)
        fpb.add_annotation(x=anos.index(a), y=y, text=_SETOR_ABREV.get(s, s), showarrow=False,
                           font=dict(size=10, color=_txt_on(COR_SETOR.get(s, "#999")), family=FONT))
fpb.update_layout(barmode="stack", template="plotly_white", height=360,
                  font=dict(family=FONT),
                  yaxis=dict(ticksuffix="%"), xaxis=dict(title="vencimento da NTN-B"), showlegend=False)
tag_layout(fpb, margin=dict(t=12, b=40))
st.plotly_chart(fpb, use_container_width=True, key="pesob")

# ── Exportar o recorte filtrado (CSV pt-BR, abre direto no Excel) ───────────────
def _num_br(v, c=4):
    return (f"{v:.{c}f}".replace(".", ",")) if v is not None else ""


with st.sidebar:
    st.markdown("<p style='font-size:0.72rem;font-weight:700;letter-spacing:1px;opacity:0.6;margin:1.4rem 0 0.4rem;'>EXPORTAR</p>", unsafe_allow_html=True)
    _csv_serie = "data;spread;yield;ntnb_ref;papeis\n" + "\n".join(
        f"{r[0]};{_num_br(r[1])};{_num_br(r[2])};{_num_br(r[3])};{r[4]}" for r in dados)
    st.download_button("Série do filtro (CSV)", _csv_serie.encode("utf-8-sig"),
                       file_name=f"spread_serie_{inicio_dados}_a_{fim}.csv", mime="text/csv",
                       use_container_width=True)
    _snap = snapshot_hoje(data_ref, tuple(grupos_sel), tuple(ativos_sel), tuple(excluir_sel))
    _csv_snap = ("papel;emissor;setor;vencimento;duration;bid;indicativa;ask;ntnb_ref;spread;volume\n"
                 + "\n".join(f"{r[0]};{r[1]};{r[2]};{r[3]};{_num_br(r[4], 2)};{_num_br(r[5])};"
                             f"{_num_br(r[6])};{_num_br(r[7])};{_num_br(r[8])};{_num_br(r[9])};"
                             f"{_num_br(r[10], 0)}" for r in _snap))
    st.download_button(f"Papéis de {data_ref[8:]}/{data_ref[5:7]} (CSV)", _csv_snap.encode("utf-8-sig"),
                       file_name=f"papeis_{data_ref}.csv", mime="text/csv",
                       use_container_width=True)
