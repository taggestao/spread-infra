# Spread de Debêntures de Infraestrutura (IPCA+)

Monitor do **spread de crédito** das debêntures incentivadas de infra (Lei 12.431),
medido **vs. a NTN-B de referência** de cada papel. Fonte: Comdinheiro. Dashboard em Streamlit (estilo TAG).

## Como usar (dia a dia)

**Dois cliques no `Dashboard Spread Infra.bat`.** Ele abre o dashboard (http://localhost:8501),
e o próprio dashboard se atualiza na abertura: verifica as datas da base e, se falta pregão,
puxa **NTN-B + papéis juntos, na mesma tacada** (2 chamadas, no máx. 1x/dia).
Se a ANBIMA ainda não publicou a B do dia, ele fica no último dia íntegro e
completa sozinho na próxima abertura.

Ou seja: **abriu = atualizado.** Nada mais a fazer.

## Estrutura

```
├── Dashboard Spread Infra.bat   # abre o dashboard (a atualização acontece dentro dele)
├── Abrir Dashboard.py           # launcher alternativo em Python (procura venv; senão Python do sistema)
├── app/
│   ├── dashboard.py             # app Streamlit (com auto-update embutido)
│   └── pipeline.py              # pipeline de dados (Comdinheiro -> SQLite) — uso manual/one-off
├── dados/                       # spread_infra.db (tabelas: spread, setor, ntnb, alertas)
└── img/                         # logo TAG
```

> Fonte Aalto Sans: se um dia tiverem os OTF licenciados, criar `fonts/` na raiz com
> `AaltoSans-*.otf` que o app carrega sozinho; sem eles, usa Tahoma (regra da marca).

## Base (`dados/spread_infra.db`)

- **spread** — `data, identificador, emissor, spread, taxa_mercado, vencimento, ntnb_ticker, taxa_ntnb, spread_b, volume`
  - **`spread_b` = taxa_mercado − taxa_ntnb** → o spread de crédito correto (vs NTN-B de referência). **Usar este.**
  - `spread` = taxa_mercado − cupom de emissão (NÃO é spread de crédito; ignorar)
  - `volume` = volume negociado no dia (R$); disponível de 2018 em diante
- **setor** — `identificador, emissor, cnae, setor_grupo` (dicionário estático por papel; grupos macro)
- **ntnb** — `data, ticker, taxa` (taxas ANBIMA das 14 NTN-Bs de referência)
- **alertas** — histórico dos alertas disparados pelo motor do dashboard
- Metodologia completa (spread, decil, curva, screening, alertas): `Metodologia - Spread Infra.docx`

**Cobertura:** 2014 → hoje. spread_b confiável de **2019+** (ótimo 2021+). Volume de **2018+**.
2014-2015 não têm spread (NTN-Bs de ref. sem taxa na época) — limite do dado, não é buscável.

## Metodologia

- Spread agregado = **média simples** dos papéis do dia (cada papel conta 1; o peso de cada NTN-B de referência vira automaticamente a quantidade de papéis nela).
- A NTN-B de referência (taxa real) de cada papel vem do endpoint `HistoricoCotacao002` (`.taxa_anb`).
- Yield total = NTN-B de referência + spread. Tudo em **taxa real** (IPCA+); o IPCA se cancela no spread.
- Filtro por setor / emissor / papel recompõe **todas** as fórmulas só com o que está selecionado.

## Comandos (`python pipeline.py <cmd>`)

```bash
python pipeline.py atualizar      # ROTINA (1x/dia, com trava): NTN-B + debentures + setor
python pipeline.py backfill 06/07/2026 3200   # histórico (chunks de 150 du) — one-off
python pipeline.py ntnb            # (re)baixa taxa ANBIMA das NTN-Bs de referência
python pipeline.py corrige         # recalcula spread_b cruzando com as NTN-Bs
python pipeline.py setor           # (re)constrói dicionário de setor + agrupamento
python pipeline.py export          # gera o spread_infra.csv (SÓ sob demanda — nenhuma rotina grava o CSV)
```

`atualizar` tem trava de **1x por dia** (marcador `dados/.ultima_atualizacao`). Pra forçar, apague esse arquivo.

## Notas Comdinheiro (macetes)

- Relatório `EXPLODE(debs_relatorio_TAG)`; a URL interna precisa começar com `/`; `ordenar` vazio.
- Tempo escala com nº de períodos → **150 du por chamada** é o teto seguro (250 = timeout).
- **Teto mensal de ~8.000 pageviews** na conta. Backfill histórico consome muito; o `atualizar` diário é leve (~60/dia). Se bloquear, o pipeline degrada sem crashar (espera reset ou aumento via comercial).
- ANBIMA divulga a marcação **após o fechamento** → a base fica em D-1 durante o dia e completa D quando publica.
- Usuário e senha via variáveis de ambiente `COMDINHEIRO_USER` e `COMDINHEIRO_PASS` (nunca no código: o repositório é público).

## Repositório (GitHub) e dados

O repositório guarda **só o código**. A pasta `dados/` (base SQLite com dados do Comdinheiro/ANBIMA
e o `remap_emissores.xlsx`) **não vai para o Git**: os dados são licenciados e a base passa do
limite de 100 MB do GitHub. Ela fica no Drive compartilhado.

Quem clonar o repositório em outra pasta aponta para a base do Drive com a variável de ambiente:

```powershell
[Environment]::SetEnvironmentVariable('SPREAD_INFRA_DADOS', 'G:\Drives compartilhados\Gestao\Projetos Abdalla\SPREAD INFRA\dados', 'User')
[Environment]::SetEnvironmentVariable('COMDINHEIRO_USER', '<usuario>', 'User')
[Environment]::SetEnvironmentVariable('COMDINHEIRO_PASS', '<senha>', 'User')
```

Sem `SPREAD_INFRA_DADOS`, o código usa a pasta `dados/` ao lado do projeto.

## Streamlit Cloud

O app na nuvem não enxerga o Drive. Ele usa uma **foto da base** (`nuvem/base.zip`, ~17 MB):
ao iniciar, descompacta a foto e completa sozinho os pregões que faltam (senha do Comdinheiro
nos *Secrets* do app: `COMDINHEIRO_USER = "..."` e `COMDINHEIRO_PASS = "..."`). A base do Drive nunca é tocada por isso.

O app da nuvem só abre pelo portal da gestão (cartão "Termômetro das Debêntures de Infra"). Para isso
precisa de `SSO_SECRET = "..."` nos *Secrets*, com o mesmo valor do portal; sem ele, fica travado.
No PC nada muda: o `.bat` abre direto.

Para a foto não ficar muito para trás (cada reinício da nuvem volta a ela), rodar de vez em quando:

```powershell
python app/publicar_base.py
```
