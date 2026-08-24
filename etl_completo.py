# -*- coding: utf-8 -*-
"""
ETL — Pessoas / Holding nstech
Arquitetura:
  EXTRACT   (pandas)  : le as 3 fontes divergentes (SQL dump, CSV, XLSX)
  TRANSFORM (DuckDB)  : de-para -> base unica -> dimensoes -> fato (SQL)
  LOAD      (DuckDB)  : grava no nstech_people.duckdb + exporta Parquet
Logging de E/T/L em logs/etl.log (e no console). Reproduzivel do zero.
"""
import re
import sys
import logging
import pathlib
import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent
SRC = ROOT / "data"
STAR = SRC / "star"; STAR.mkdir(parents=True, exist_ok=True)
DB = SRC / "nstech_people.duckdb"
LOG_DIR = ROOT / "logs"; LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    handlers=[logging.FileHandler(LOG_DIR / "etl.log", encoding="utf-8"),
              logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("etl")


# ============================================================
# EXTRACT (pandas) — cada fonte tem seu adaptador
# ============================================================
def _ler(nome, fn):
    """Executa um leitor e registra sucesso/falha por fonte."""
    try:
        df = fn()
        log.info("  extraido %-16s %4d linhas", nome, len(df))
        return df
    except Exception:
        log.exception("  FALHA na extracao de %s", nome)
        raise


def _ler_dump_sql(caminho, colunas):
    """Nexus: dump MySQL (DDL + INSERTs). Le so a regiao apos VALUES;
    cada campo e NULL ou '...'. Robusto a virgula dentro de aspas (ex: salario)."""
    txt = pathlib.Path(caminho).read_text(encoding="utf-8")
    valores = txt[txt.index("VALUES"):]
    campos = [None if m.group(1) is None else m.group(1).replace("''", "'")
              for m in re.finditer(r"NULL|'((?:[^']|'')*)'", valores)]
    linhas = [campos[i:i + len(colunas)] for i in range(0, len(campos), len(colunas))]
    return pd.DataFrame(linhas, columns=colunas)


def extract():
    log.info("EXTRACT: inicio")
    fontes = {}

    def nexus():
        df = _ler_dump_sql(SRC / "stg_empresa_a_nexus.sql", [
            "CPF", "Nome", "Matricula", "Depto", "Funcao", "Nivel_Cargo", "Gestor_Direto",
            "Dt_Admissao", "Dt_Deslig", "Situacao", "Motivo_Deslig", "Salario_Base", "Sexo", "Cor_Raca"])
        df["origem_arquivo"] = "stg_empresa_a_nexus.sql"
        return df

    def transdata():
        df = pd.read_csv(SRC / "empresa_B_transdata.csv", sep=",", dtype=str, keep_default_na=False)
        df["origem_arquivo"] = "empresa_B_transdata.csv"
        return df

    def cargoprime():
        df = pd.read_excel(SRC / "empresa_C_cargoprime.xlsx", dtype=str)
        # datas do Excel chegam tipadas -> normaliza p/ ISO (texto) antes do SQL
        for col in ["Admissao", "Desligamento"]:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.strftime("%Y-%m-%d")
        df["origem_arquivo"] = "empresa_C_cargoprime.xlsx"
        return df.astype(object).where(pd.notnull(df), None)

    fontes["stg_empresa_a"] = _ler("stg_empresa_a", nexus)
    fontes["stg_empresa_b"] = _ler("stg_empresa_b", transdata)
    fontes["stg_empresa_c"] = _ler("stg_empresa_c", cargoprime)
    fontes["receita"] = _ler("receita", lambda: pd.read_csv(SRC / "receita_por_empresa.csv"))
    log.info("EXTRACT: ok")
    return fontes


# ============================================================
# TRANSFORM (DuckDB SQL) — de-para -> base unica -> dims -> fato
# ============================================================
SQL_BASE_UNICA = r"""
CREATE OR REPLACE TABLE base_unica AS
-- ---------- Empresa A (Nexus) ----------
SELECT
  regexp_replace(CPF,'[^0-9]','','g')                                  AS cpf,
  Nome                                                                 AS nome,
  'Nexus Logistica'                                                    AS empresa,
  CASE Depto WHEN 'Tecnologia da Informacao' THEN 'Tecnologia'
             WHEN 'Logistica' THEN 'Operacoes' ELSE Depto END          AS area,
  Nivel_Cargo                                                          AS nivel,
  Gestor_Direto                                                        AS gestor,
  try_strptime(Dt_Admissao,'%d/%m/%Y')::DATE                           AS data_admissao,
  try_strptime(NULLIF(trim(Dt_Deslig),''),'%d/%m/%Y')::DATE            AS data_desligamento,
  CASE Motivo_Deslig WHEN 'Pedido de demissao' THEN 'Voluntario'
       WHEN 'Demissao sem justa causa' THEN 'Involuntario' END         AS tipo_desligamento,
  replace(replace(Salario_Base,'.',''),',','.')::DECIMAL(12,2)         AS salario_mensal,
  CASE Sexo WHEN 'M' THEN 'Masculino' WHEN 'F' THEN 'Feminino' END     AS genero,
  Cor_Raca                                                             AS raca,
  origem_arquivo
FROM stg_empresa_a
UNION ALL
-- ---------- Empresa B (TransData) ----------
SELECT
  regexp_replace(cpf,'[^0-9]','','g'),
  employee_name,
  'TransData',
  CASE department WHEN 'IT' THEN 'Tecnologia' WHEN 'Operations' THEN 'Operacoes'
       WHEN 'Sales' THEN 'Comercial' WHEN 'Finance' THEN 'Financeiro'
       WHEN 'HR' THEN 'Recursos Humanos' WHEN 'Customer Service' THEN 'Atendimento'
       WHEN 'Marketing' THEN 'Marketing' END,
  CASE seniority WHEN 'Jr' THEN 'Junior' WHEN 'Mid' THEN 'Pleno' WHEN 'Sr' THEN 'Senior'
       WHEN 'Coordinator' THEN 'Coordenador' WHEN 'Manager' THEN 'Gerente' WHEN 'Director' THEN 'Diretor' END,
  manager,
  hire_date::DATE,
  NULLIF(trim(termination_date),'')::DATE,
  CASE termination_type WHEN 'Voluntary' THEN 'Voluntario' WHEN 'Involuntary' THEN 'Involuntario' END,
  monthly_salary::DECIMAL(12,2),
  CASE gender WHEN 'Male' THEN 'Masculino' WHEN 'Female' THEN 'Feminino' END,
  CASE ethnicity WHEN 'White' THEN 'Branca' WHEN 'Brown' THEN 'Parda' WHEN 'Black' THEN 'Preta'
       WHEN 'Asian' THEN 'Amarela' WHEN 'Indigenous' THEN 'Indigena' END,
  origem_arquivo
FROM stg_empresa_b
UNION ALL
-- ---------- Empresa C (Cargo Prime) ----------
SELECT
  regexp_replace(Documento,'[^0-9]','','g'),
  Colaborador,
  'Cargo Prime',
  CASE Area WHEN 'TI' THEN 'Tecnologia' WHEN 'Operacoes' THEN 'Operacoes'
       WHEN 'Vendas' THEN 'Comercial' WHEN 'Fin' THEN 'Financeiro'
       WHEN 'Gente e Gestao' THEN 'Recursos Humanos' WHEN 'SAC' THEN 'Atendimento'
       WHEN 'Mkt' THEN 'Marketing' END,
  CASE Faixa WHEN 'I' THEN 'Junior' WHEN 'II' THEN 'Pleno' WHEN 'III' THEN 'Senior'
       WHEN 'Coord' THEN 'Coordenador' WHEN 'Ger' THEN 'Gerente' WHEN 'Dir' THEN 'Diretor' END,
  Lider,
  Admissao::DATE,
  NULLIF(trim(Desligamento),'')::DATE,
  CASE "Tipo Saida" WHEN 'Espontanea' THEN 'Voluntario' WHEN 'Involuntaria' THEN 'Involuntario' END,
  Remuneracao::DECIMAL(12,2),
  Genero,
  "Raca/Cor",
  origem_arquivo
FROM stg_empresa_c;
"""

SQL_DIMENSOES = r"""
-- Empresa (+ receita)
CREATE OR REPLACE TABLE dim_empresa AS
SELECT row_number() OVER (ORDER BY b.empresa) AS sk_empresa, b.empresa,
       r.receita_anual_brl::DECIMAL(15,2) AS receita_anual
FROM (SELECT DISTINCT empresa FROM base_unica) b
LEFT JOIN receita r ON r.empresa = b.empresa;

-- Area
CREATE OR REPLACE TABLE dim_area AS
SELECT row_number() OVER (ORDER BY area) AS sk_area, area
FROM (SELECT DISTINCT area FROM base_unica WHERE area IS NOT NULL);

-- Cargo/Nivel (grao = nivel; guarda flags de negocio)
CREATE OR REPLACE TABLE dim_cargo AS
SELECT row_number() OVER (ORDER BY ordem) AS sk_cargo, nivel, ordem AS nivel_ordem,
       (nivel IN ('Coordenador','Gerente','Diretor')) AS flag_lideranca,
       (nivel IN ('Senior','Coordenador','Gerente','Diretor')) AS flag_senior_plus
FROM (SELECT DISTINCT nivel,
        CASE nivel WHEN 'Junior' THEN 1 WHEN 'Pleno' THEN 2 WHEN 'Senior' THEN 3
             WHEN 'Coordenador' THEN 4 WHEN 'Gerente' THEN 5 WHEN 'Diretor' THEN 6 END AS ordem
      FROM base_unica WHERE nivel IS NOT NULL);

-- Gestor
CREATE OR REPLACE TABLE dim_gestor AS
SELECT row_number() OVER (ORDER BY gestor) AS sk_gestor, gestor
FROM (SELECT DISTINCT gestor FROM base_unica WHERE gestor IS NOT NULL);

-- Colaborador (grao = CPF distinto -> resolve os 5 CPFs em 2 empresas)
CREATE OR REPLACE TABLE dim_colaborador AS
SELECT row_number() OVER (ORDER BY cpf) AS sk_colaborador, cpf,
       any_value(nome) AS nome, any_value(genero) AS genero, any_value(raca) AS raca
FROM base_unica GROUP BY cpf;

-- Calendario (spine diario)
CREATE OR REPLACE TABLE dim_calendario AS
SELECT (year(d)*10000+month(d)*100+day(d)) AS sk_data, d AS data,
       year(d) AS ano, month(d) AS mes, monthname(d) AS mes_nome,
       quarter(d) AS trimestre, strftime(d,'%Y-%m') AS ano_mes
FROM (SELECT unnest(generate_series(DATE '2015-01-01', DATE '2026-12-31', INTERVAL 1 DAY)) AS d);
"""

SQL_FATO = r"""
CREATE OR REPLACE TABLE fato_vinculo AS
SELECT row_number() OVER () AS sk_vinculo,
       col.sk_colaborador, emp.sk_empresa, ar.sk_area, cg.sk_cargo, ge.sk_gestor,
       (year(b.data_admissao)*10000+month(b.data_admissao)*100+day(b.data_admissao)) AS sk_data_admissao,
       CASE WHEN b.data_desligamento IS NULL THEN NULL
            ELSE (year(b.data_desligamento)*10000+month(b.data_desligamento)*100+day(b.data_desligamento)) END AS sk_data_desligamento,
       b.data_admissao,
       b.data_desligamento,
       b.tipo_desligamento,
       b.salario_mensal,
       round(b.salario_mensal*1.7,2) AS custo_estimado_mensal,
       b.origem_arquivo
FROM base_unica b
LEFT JOIN dim_colaborador col ON col.cpf = b.cpf
LEFT JOIN dim_empresa emp ON emp.empresa = b.empresa
LEFT JOIN dim_area ar ON ar.area = b.area
LEFT JOIN dim_cargo cg ON cg.nivel = b.nivel
LEFT JOIN dim_gestor ge ON ge.gestor = b.gestor;
"""


def transform(con, fontes):
    log.info("TRANSFORM: inicio")
    try:
        for nome, df in fontes.items():
            con.register(nome, df)
        con.execute(SQL_BASE_UNICA)
        con.execute(SQL_DIMENSOES)
        con.execute(SQL_FATO)
    except Exception:
        log.exception("  FALHA na transformacao")
        raise
    log.info("TRANSFORM: ok - base_unica=%d fato=%d",
             con.execute("SELECT count(*) FROM base_unica").fetchone()[0],
             con.execute("SELECT count(*) FROM fato_vinculo").fetchone()[0])


# ============================================================
# LOAD (DuckDB) — export Parquet
# ============================================================
TABELAS = ["base_unica", "dim_colaborador", "dim_empresa", "dim_area",
           "dim_cargo", "dim_gestor", "dim_calendario", "fato_vinculo"]


def load(con):
    log.info("LOAD: inicio")
    try:
        for t in TABELAS:
            con.execute(f"COPY {t} TO '{STAR / (t + '.parquet')}' (FORMAT PARQUET)")
    except Exception:
        log.exception("  FALHA no load/export")
        raise
    log.info("LOAD: ok - Parquet em %s", STAR)


# ============================================================
# VALIDACAO
# ============================================================
def validar(con):
    q = lambda sql: con.execute(sql).fetchone()[0]
    log.info("=== VALIDACAO ===")
    log.info("dim_colaborador (CPFs distintos): %d | esperado 455 (460 - 5 duplicados)",
             q("SELECT count(*) FROM dim_colaborador"))
    log.info("colaboradores em 2 empresas: %d",
             q("SELECT count(*) FROM (SELECT cpf FROM base_unica GROUP BY cpf HAVING count(DISTINCT empresa)>1)"))
    hc = q("""SELECT count(*) FROM fato_vinculo WHERE sk_data_admissao<=20260731
              AND (sk_data_desligamento IS NULL OR sk_data_desligamento>20260731)""")
    log.info("Headcount ativo em 2026-07-31: %d | esperado 359", hc)
    log.info("Massa salarial dos ativos: R$ %.2f",
             q("""SELECT sum(salario_mensal) FROM fato_vinculo WHERE sk_data_admissao<=20260731
                  AND (sk_data_desligamento IS NULL OR sk_data_desligamento>20260731)"""))
    nulos = q("SELECT count(*) FROM fato_vinculo WHERE sk_colaborador IS NULL OR sk_empresa IS NULL OR sk_area IS NULL OR sk_cargo IS NULL")
    log.info("Nulos em FKs criticas (deve ser 0): %d", nulos)
    assert nulos == 0, "FKs criticas nulas no fato_vinculo"


def main():
    log.info("========== ETL nstech: inicio ==========")
    try:
        fontes = extract()
        DB.unlink(missing_ok=True)
        con = duckdb.connect(str(DB))
        transform(con, fontes)
        load(con)
        validar(con)
        con.close()
    except Exception:
        log.error("========== ETL abortado com erro ==========")
        sys.exit(1)
    log.info("========== ETL nstech: concluido ==========")


if __name__ == "__main__":
    main()
