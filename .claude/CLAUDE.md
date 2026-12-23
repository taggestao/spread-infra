# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## O que é

Monitor de spread de crédito de debêntures incentivadas de infraestrutura (Lei 12.431, IPCA+),
medido papel a papel contra a NTN-B de referência. Dashboard Streamlit + base SQLite alimentada
pela API do Comdinheiro (taxas indicativas ANBIMA). Usuário: Gabriel Abdalla (Tag Investimentos).
Idioma do projeto, comentários e UI: português.

## Comandos

```bash
streamlit run app/dashboard.py            # rodar o dashboard (ou o .bat na raiz)
python -m py_compile app/dashboard.py app/pipeline.py   # checagem de sintaxe após editar
python app/pipeline.py atualizar          # atualização manual (trava 1x/dia via dados/.ultima_atualizacao)
python app/pipeline.py ntnb               # (re)baixa taxas das 14 NTN-Bs de referência
python app/pipeline.py remapear           # LOCAL, sem API: preenche spread de B refs que não existiam na data
python app/pipeline.py corrige            # ~52 chamadas de API — NUNCA colocar em caminho automático
```

Não há testes automatizados. Validação = `py_compile` + abrir o preview (`.claude/launch.json`,
porta 8510) e conferir exceções/render no browser.

**Git**: repositório PÚBLICO `taggestao/spread-infra` (GitHub). A pasta `.git` NÃO fica no Drive: é um
arquivo apontando para `C:\Users\gustavo.barboza\git\spread-infra.git` (`--separate-git-dir`).
`dados/` fica fora do git (dados licenciados do Comdinheiro/ANBIMA + base > 100 MB); outro clone
aponta para a base do Drive via `SPREAD_INFRA_DADOS`. Usuário e senha só em `COMDINHEIRO_USER`/`COMDINHEIRO_PASS`, nunca no código (repo PÚBLICO;
o usuário foi apagado também do histórico em 22/12/2026 — não reintroduzir).
**Streamlit Cloud**: usa `nuvem/base.zip` (foto da base, gerada por `app/publicar_base.py`);
`_restaura_foto()` no topo do dashboard descompacta SÓ se a base não existe ou se ela veio de
foto (marcador `.foto_base`) — nunca toca a base real do Drive. Usuário e senha via Secrets (viram env var).
O app na nuvem é PÚBLICO (Community Cloud: só 1 app privado por conta, já usado pelo
monitor-tarefas-gestao) → `_portao()` exige vir do portal da gestão (tag-gestao.streamlit.app, cartão
"Termômetro das Debêntures de Infra"): `app/sso_auth.py` confere o token e põe a marca d'água com nome
e e-mail. É cópia idêntica de `Gestao_AI/Romulo/_infra/pacote_sso_monitor/sso_auth.py`: não editar aqui.
Secret obrigatório: `SSO_SECRET`, o mesmo do portal; sem ele o app TRAVA. Desde 23/12/2026, a pedido
do Rômulo Corcino; substitui o login Google e o `[acesso] publico = true` de 22/12 (podem sair dos
Secrets). No PC (Windows + base real do Drive) segue abrindo direto.
Login do GitHub salvo no Git Credential Manager (se expirar, o push precisa do terminal interativo).

## Arquitetura (o que não se vê num arquivo só)

- **Fluxo de dados**: Comdinheiro (`FixedIncomeScreener001` com `EXPLODE(debs_relatorio_TAG)` +
  indicadores `PU_TAXA(...)` anexados; NTN-Bs via `HistoricoCotacao002`) → `app/pipeline.py` →
  `dados/spread_infra.db` (tabelas `spread`, `setor`, `ntnb`, `alertas`) → `app/dashboard.py`.
- **Auto-update mora no dashboard** (`_auto_atualizar`), não no .bat: na abertura, se falta pregão,
  baixa NTN-B + papéis juntos (2 chamadas, máx. 1x/dia, com auto-cura se a B do dia ainda não saiu).
  O marcador só é gravado quando a base fica completa.
- **Setor**: hierarquia manual > CNAE > Holding/Outros. O `dados/remap_emissores.xlsx` é a
  AUTORIDADE — papel listado nele usa o setor do usuário; `_atualiza_setor` consulta o mapa antes
  das regras de CNAE (nunca sobrescrever o mapa por código). Holding/Outros restante = só papéis mortos.
- **spread_b = taxa_mercado − taxa_ntnb** é O spread de crédito. A coluna `spread` (vs. cupom de
  emissão) existe por legado e deve ser ignorada.
- **Performance**: o .db (~130 MB) mora no Google Drive. A leitura é acelerada por UMA conexão
  compartilhada com page cache em RAM (`_raw_con` + `_NoCloseCon`; `close()` é no-op). NÃO criar
  cópia local em disco — decisão explícita do usuário (pensando no futuro site).
- **Duas âncoras de data**: `data_ref` (do filtro; regride se o papel selecionado parou de ser
  marcado) e `data_ref_mkt` (último pregão do MERCADO ≤ data final; usada por Alertas, Curva,
  Screening e Por setor). Confundir as duas reintroduz bugs já corrigidos.
- **Papel selecionado**: as séries DELE abrem desde a 1ª marcação (`inicio_dados`); os blocos de
  mercado continuam respeitando a janela da sidebar. "Por setor" ignora filtro de emissor/papel.
- **Motor de alertas** (2 camadas, gatilhos nas constantes `ALERTA_*` calibradas por backtest):
  diária (|z|≥3,0 e |mov. próprio|≥8 bps) e acumulada de 5 pregões (≥2,5 e ≥15 bps, só quando a
  diária não disparou). "Mov. próprio" = Δ spread − Δ médio dos pares do setor DESCONTANDO O EMISSOR INTEIRO
  (não só o papel — em setor concentrado os "pares" eram o próprio emissor e o evento se
  anulava sozinho); se sobram <3 pares, usa o mercado sem o emissor. Limitação conhecida:
  agrupa por emissor LEGAL, não por grupo econômico (CSN e CSN Mineração são separados). A lógica existe em `alertas_dia` (dia, janela ~420d) e
  `historico_alertas_ativos` (janela móvel 250) — são parecidas mas as janelas diferem POR DESIGN.
  Casos de validação: RESA17 (susto), NRTB11 (movimento gradual), Light (default). Backtest em
  scratchpad (`backtest_alertas.py` da sessão de calibração).
- **Tabelas HTML** são renderizadas via `components.html` (iframes) com CSS próprio (`_TAB_CSS`);
  a altura vem de `_tab_height()` e está casada com o CSS — mudar padding/fonte exige recalibrar.
- **Gráficos**: sempre `tag_layout(fig, height=..., margin=...)` por último (ele mescla a margem
  sobre o padrão l=44/r=48 que mantém os eixos dos cards alinhados verticalmente).

## Leis do usuário (não negociar sem perguntar)

1. **Ponderação: média simples — cada papel conta 1.** Nada de duration, prazo, vencimento ou
   volume nas agregações (`_peso()` retorna 1.0). A duration da API é SÓ exibição + eixo X da
   curva. Histórico de rejeições no memory do projeto — não propor de novo.
2. **Sem disclaimers/rodapés** no dashboard. Números centralizados nas tabelas.
3. **Terminologia dos alertas sem jargão**: "mov. próprio" (não residual), "passo típico" (não σ),
   "vs. normal" (não z).
4. **Δ (delta) = variação de TAXA; "spread" = nível vs. B.** A única variação de spread exibida
   se chama "Δ spread" por extenso.
5. **Docx sincronizado**: mexeu em metodologia → regerar `Metodologia - Spread Infra.docx` na
   mesma hora (gerador em scratchpad `gera_metodologia.py`; sem travessão, sem hífen em termo
   perto de fórmula — "desvio padrão", nunca "desvio-padrão").
6. **Avisar proativamente** quando existir ferramenta/skill útil pra tarefa em curso.

## Pegadinhas

- `st.cache_data` NÃO invalida quando uma função auxiliar (ex.: `_peso`) muda — só quando o corpo
  da própria função cacheada muda. Após mexer em lógica compartilhada: reiniciar o processo do
  Streamlit ou esperar o TTL (30 min).
- Comdinheiro: URL interna começa com `/`; máx. ~150 dias úteis por chamada; teto mensal ~8.000
  pageviews; usuário/senha em `COMDINHEIRO_USER`/`COMDINHEIRO_PASS`. `EXPLODE` só traz colunas salvas no template.
- ANBIMA publica após o fechamento → base em D-1 durante o dia (não é bug).
- Papéis que saem da amostra de marcação (default/RJ) congelam na última data (ex.: Light
  14/04/2023, Raízen 09/02/2026) — a série "morre", e é assim mesmo.
- Eixo de categoria no Plotly: annotation com x numérico vira ÍNDICE da categoria (usar
  `anos.index(a)`), senão o range explode.
