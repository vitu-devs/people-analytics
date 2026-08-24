# nstech People Analytics ETL

Pipeline de **consolidação de dados de pessoas** de uma holding com 3 empresas,
partindo de fontes propositalmente divergentes (formatos, idiomas e vocabulários
diferentes) e entregando um **star schema** pronto para Power BI + um dashboard
one-page de indicadores de RH.

Projeto de estudo/portfólio simulando um cenário real de RH: unificar cadastros
de colaboradores que vêm de sistemas distintos e calcular métricas de People
Analytics (headcount, turnover, diversidade, custo de pessoal).

---

## Stack

| Camada | Ferramenta |
|---|---|
| Extract | **pandas** (adaptador por fonte: SQL dump, CSV, XLSX) |
| Transform | **DuckDB** (SQL: de-para → base única → dimensões → fato) |
| Load | **DuckDB** (banco `.duckdb`) + export **Parquet** |
| Observabilidade | **logging** (stdlib) → `logs/etl.log` |
| Extras | openpyxl (leitura xlsx), numpy (geração de dados) |

`pip install duckdb pandas openpyxl numpy`

---

## Arquitetura (E-T-L)

```
EXTRACT (pandas)          TRANSFORM (DuckDB SQL)        LOAD (DuckDB)
─────────────────         ──────────────────────       ─────────────
stg_empresa_a_nexus.sql ┐  de-para por fonte            nstech_people.duckdb
empresa_B_transdata.csv ├─► base_unica (canônica)  ──►  data/star/*.parquet
empresa_C_cargoprime.xlsx┘  dimensões + fato_vinculo    (pronto p/ Power BI)
receita_por_empresa.csv
```

- **Extract em pandas** porque as 3 fontes são heterogêneas de propósito, inclusive
  um **dump SQL (INSERTs MySQL)** para o Nexus, que o DuckDB não lê nativamente.
  Cada fonte tem seu adaptador; o pandas absorve a "borda suja".
- **Transform em DuckDB SQL** porque o de-para, os `UNION ALL`, as dimensões e o
  fato ficam expressivos e rápidos em SQL. Os DataFrames extraídos são registrados
  como `stg_empresa_*` e consumidos pela query.
- **Logging por fase**: cada etapa registra sucesso/erro em `logs/etl.log`. Falha em
  Extract/Transform/Load é capturada com traceback e contexto, e o pipeline sai com
  código ≠ 0. A validação final usa `assert` (FKs nulas quebram a execução).

---

## Como rodar

```bash
pip install -r requirements.txt
python etl_completo.py
```

Reconstrói tudo do zero: extrai as 3 fontes → transforma no DuckDB → grava o banco
e os Parquet em `data/star/` → valida os números-chave → registra em `logs/etl.log`.

> `gerar_dados.py` é opcional: só recria as fontes fictícias (seed fixo) e os
> agregados do dashboard. Os dados já estão versionados em `data/`.

---

## Estrutura

```
.
├─ etl_completo.py        # pipeline E-T-L (rode este)
├─ gerar_dados.py         # gerador das fontes fictícias (opcional)
├─ data/                  # entradas + saídas de dados
│  ├─ stg_empresa_a_nexus.sql     # Empresa A (Nexus): dump SQL/MySQL
│  ├─ empresa_B_transdata.csv     # Empresa B (TransData): CSV
│  ├─ empresa_C_cargoprime.xlsx   # Empresa C (Cargo Prime): Excel
│  ├─ receita_por_empresa.csv     # receita anual (indicador financeiro)
│  ├─ star/                       # SAÍDA: star schema em Parquet
│  └─ nstech_people.duckdb        # SAÍDA: banco DuckDB
├─ dashboard/
│  ├─ dashboard_exemplo.html      # painel one-page (dados embutidos)
│  └─ agg.json / rows.json        # agregados / linha-a-linha
└─ logs/etl.log           # log de cada execução
```

---

## As 3 fontes divergentes

Simulam 3 empresas da holding com sistemas de RH distintos:

| Empresa | Formato | Peculiaridades |
|---|---|---|
| **Nexus Logística** | Dump SQL (MySQL) | PT-BR, data `dd/mm/aaaa`, salário `7.529,77`, CPF sem máscara |
| **TransData** | CSV | Inglês (`department`, `seniority`), data ISO, decimal com ponto |
| **Cargo Prime** | XLSX | PT-BR outro vocabulário (`Faixa`, `Lider`), CPF mascarado, data tipada |

O de-para converte tudo para um padrão canônico: `cpf, nome, empresa, area, nivel,
gestor, data_admissao, data_desligamento, tipo_desligamento, salario_mensal,
genero, raca`.

---

## Modelo de dados (star schema)

- **Fato**: `fato_vinculo`, 1 linha por vínculo colaborador × empresa (salário,
  custo estimado, datas como surrogate keys, tipo de desligamento).
- **Dimensões**: `dim_colaborador` (grão = CPF distinto, resolve pessoas em 2
  empresas), `dim_empresa` (+ receita anual), `dim_area`, `dim_cargo` (com flags de
  liderança/senioridade), `dim_gestor`, `dim_calendario` (spine diário 2015-2026).

No **Power BI**: importe os `.parquet` de `data/star/`, ligue o fato às dimensões e
conecte `dim_calendario` duas vezes (admissão e desligamento).

---

## Validação (reproduzível, seed 42)

O pipeline confere e loga os números-chave a cada execução:

- **460** vínculos consolidados
- **455** CPFs distintos (460 − 5 pessoas que aparecem em 2 empresas)
- **Headcount ativo** em 2026-07-31: **359**
- **Massa salarial** dos ativos: **R$ 3.376.843,62**
- **0** FKs nulas no fato (integridade referencial)

---

## Dashboard

`dashboard/dashboard_exemplo.html`: painel one-page autocontido (dados embutidos)
com headcount por mês/área/empresa, turnover (voluntário/involuntário, 90 dias),
diversidade (gênero e raça, geral e em liderança) e custo de pessoal. Basta abrir
no navegador.
