# -*- coding: utf-8 -*-
"""
Gera 3 fontes de dados de Pessoas PROPOSITALMENTE DIVERGENTES (simulando
3 empresas de uma holding) + tabela de receita por empresa.
Tambem calcula os agregados canonicos que vao alimentar o mockup do dashboard.
"""
import numpy as np
import pandas as pd
from datetime import date, timedelta
import calendar, json, random, pathlib, os
BASE = str(pathlib.Path(__file__).resolve().parent)

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

REF_END = date(2026, 7, 31)   # data de referencia (fim do mes mais recente)

# ---------- pools canonicos ----------
DEPTS = ["Tecnologia","Operacoes","Comercial","Financeiro","Recursos Humanos","Atendimento","Marketing"]
DEPT_W = [0.14, 0.34, 0.16, 0.08, 0.06, 0.15, 0.07]  # Operacoes domina (logistica)

NIVEIS = ["Junior","Pleno","Senior","Coordenador","Gerente","Diretor"]
NIVEL_W = [0.30, 0.34, 0.18, 0.09, 0.07, 0.02]
SALARIO = {  # (min,max) BRL mensal bruto
    "Junior":(2800,4500),"Pleno":(4500,8000),"Senior":(8000,14000),
    "Coordenador":(12000,20000),"Gerente":(18000,30000),"Diretor":(30000,55000)
}
SENIOR_PLUS = {"Senior","Coordenador","Gerente","Diretor"}

RACAS = ["Branca","Parda","Preta","Amarela","Indigena"]
RACA_W = [0.50, 0.32, 0.11, 0.05, 0.02]

NOMES_M = ["Carlos","Rafael","Bruno","Thiago","Lucas","Felipe","Rodrigo","Gustavo","Marcelo","Andre",
           "Diego","Vinicius","Fabio","Leandro","Eduardo","Paulo","Marcos","Gabriel","Ricardo","Daniel"]
NOMES_F = ["Ana","Juliana","Fernanda","Camila","Patricia","Mariana","Beatriz","Larissa","Amanda","Bruna",
           "Carla","Vanessa","Renata","Aline","Priscila","Tatiane","Bianca","Leticia","Sabrina","Debora"]
SOBRENOMES = ["Silva","Santos","Oliveira","Souza","Lima","Pereira","Ferreira","Costa","Rodrigues","Almeida",
              "Nascimento","Carvalho","Araujo","Ribeiro","Gomes","Martins","Rocha","Barbosa","Mendes","Freitas"]

GESTORES = [f"{random.choice(NOMES_M+NOMES_F)} {random.choice(SOBRENOMES)}" for _ in range(18)]

def rand_cpf():
    return "".join(str(random.randint(0,9)) for _ in range(11))

def rand_date(y0, y1):
    start = date(y0,1,1); end = date(y1,7,31)
    return start + timedelta(days=random.randint(0,(end-start).days))

def month_end(y,m):
    return date(y,m,calendar.monthrange(y,m)[1])

# 13 fins-de-mes: 2025-07 .. 2026-07
MONTHS = []
y,m = 2025,7
for _ in range(13):
    MONTHS.append(month_end(y,m))
    m += 1
    if m>12: m=1; y+=1

# ---------- gera populacao canonica ----------
def gen_people(n, empresa):
    rows=[]
    for _ in range(n):
        sexo = "F" if random.random()<0.44 else "M"
        nome = f"{random.choice(NOMES_F if sexo=='F' else NOMES_M)} {random.choice(SOBRENOMES)}"
        nivel = np.random.choice(NIVEIS, p=NIVEL_W)
        # lideranca puxa mais homens (para a historia de diversidade por nivel)
        if nivel in {"Coordenador","Gerente","Diretor"} and random.random()<0.35:
            sexo="M"; nome=f"{random.choice(NOMES_M)} {random.choice(SOBRENOMES)}"
        dept = np.random.choice(DEPTS, p=DEPT_W)
        smin,smax = SALARIO[nivel]
        salario = round(random.uniform(smin,smax), -1) + round(random.uniform(0,99),2)
        adm = rand_date(2015,2026)
        rows.append(dict(
            cpf=rand_cpf(), nome=nome, matricula=f"{empresa[:2].upper()}{random.randint(10000,99999)}",
            empresa=empresa, departamento=dept, cargo=f"Analista de {dept.split()[0]}" if nivel in {"Junior","Pleno","Senior"} else nivel,
            nivel=nivel, gestor=random.choice(GESTORES), data_admissao=adm,
            data_desligamento=None, tipo_desligamento=None, salario=round(salario,2),
            genero=sexo, raca=np.random.choice(RACAS, p=RACA_W)
        ))
    return rows

ROWS = gen_people(180,"Nexus Logistica") + gen_people(150,"TransData") + gen_people(130,"Cargo Prime")
df = pd.DataFrame(ROWS)

# injeta ~5 CPFs que aparecem em DUAS empresas (mesma pessoa em 2 empresas da holding)
nexus_idx = df.index[df.empresa=="Nexus Logistica"].tolist()
trans_idx = df.index[df.empresa=="TransData"].tolist()
for i in range(5):
    src = random.choice(nexus_idx); dst = random.choice(trans_idx)
    df.at[dst,"cpf"] = df.at[src,"cpf"]
    df.at[dst,"nome"] = df.at[src,"nome"]
    df.at[dst,"genero"] = df.at[src,"genero"]
    df.at[dst,"raca"] = df.at[src,"raca"]

# ---------- desligamentos ----------
# ~22% da base desligada em algum momento; garante ~55 eventos dentro da janela de 12m
window_start = date(2025,8,1)
n_term = int(len(df)*0.22)
term_idx = random.sample(list(df.index), n_term)
in_window_target = 56
early_target = 9  # <=90 dias de casa

for k,idx in enumerate(term_idx):
    adm = df.at[idx,"data_admissao"]
    if k < in_window_target:
        # desligamento dentro da janela de 12 meses
        dt = window_start + timedelta(days=random.randint(0,(REF_END-window_start).days))
        if dt <= adm:  # coerencia
            dt = adm + timedelta(days=random.randint(30,120))
    else:
        dt = adm + timedelta(days=random.randint(120, 2500))
        if dt > REF_END: dt = REF_END - timedelta(days=random.randint(1,300))
    if dt <= adm:
        dt = adm + timedelta(days=random.randint(20,90))
    df.at[idx,"data_desligamento"] = dt
    df.at[idx,"tipo_desligamento"] = "Voluntario" if random.random()<0.58 else "Involuntario"

# alguns desligamentos <=90 dias de casa (dentro da janela)
short_pool = [i for i in term_idx if df.at[i,"data_desligamento"] and df.at[i,"data_desligamento"]>=window_start]
for idx in random.sample(short_pool, min(early_target,len(short_pool))):
    adm = df.at[idx,"data_admissao"]
    df.at[idx,"data_desligamento"] = adm + timedelta(days=random.randint(20,88))
    if df.at[idx,"data_desligamento"] > REF_END:
        df.at[idx,"data_admissao"] = REF_END - timedelta(days=random.randint(90,150))
        df.at[idx,"data_desligamento"] = df.at[idx,"data_admissao"] + timedelta(days=random.randint(20,88))

# ---------- AGREGADOS canonicos (alimentam o dashboard) ----------
def ativo_em(ref):
    adm = df["data_admissao"]
    des = df["data_desligamento"]
    return (adm <= ref) & (des.isna() | (des > ref))

hc_mes = [int(ativo_em(me).sum()) for me in MONTHS]

def term_no_mes(me):
    des = df["data_desligamento"]
    return int(((des.notna()) & (des.apply(lambda d: d is not None and d.year==me.year and d.month==me.month))).sum())
def adm_no_mes(me):
    adm = df["data_admissao"]
    return int((adm.apply(lambda d: d.year==me.year and d.month==me.month)).sum())

adm_mes = [adm_no_mes(me) for me in MONTHS]
des_mes = [term_no_mes(me) for me in MONTHS]

hc_atual = int(ativo_em(REF_END).sum())
hc_medio_12 = round(np.mean(hc_mes[1:]),1)   # 12 fins de mes fechados
term_12 = sum(des_mes[1:])
turnover_12 = round(term_12/hc_medio_12*100,1)

des_win = df[df["data_desligamento"].apply(lambda d: d is not None and d>=window_start and d<=REF_END)]
vol = int((des_win["tipo_desligamento"]=="Voluntario").sum())
invol = int((des_win["tipo_desligamento"]=="Involuntario").sum())
turnover_vol = round(vol/hc_medio_12*100,1)
turnover_invol = round(invol/hc_medio_12*100,1)
retencao = round(100-turnover_12,1)

# turnover 90 dias
term_all_win = des_win.copy()
term_all_win["dias_casa"] = (term_all_win["data_desligamento"]-term_all_win["data_admissao"]).apply(lambda x: x.days)
tx90 = round((term_all_win["dias_casa"]<=90).mean()*100,1) if len(term_all_win) else 0.0

# ativos atuais
ativos = df[ativo_em(REF_END)].copy()
ativos["dias_casa"] = (pd.Timestamp(REF_END)-pd.to_datetime(ativos["data_admissao"])).dt.days
tempo_medio_anos = round(ativos["dias_casa"].mean()/365,1)
massa = round(ativos["salario"].sum(),2)
custo_total = round(massa*1.7,2)       # premissa: encargos 70%
custo_func = round(custo_total/hc_atual,2)

hc_dept = ativos.groupby("departamento").size().sort_values(ascending=False)
hc_emp = ativos.groupby("empresa").size()
mulheres = round((ativos["genero"]=="F").mean()*100,1)
negros = round(ativos["raca"].isin(["Parda","Preta"]).mean()*100,1)
lid = ativos[ativos["nivel"].isin(["Coordenador","Gerente","Diretor"])]
mulheres_lid = round((lid["genero"]=="F").mean()*100,1)
negros_lid = round(lid["raca"].isin(["Parda","Preta"]).mean()*100,1)

# turnover por gestor (top 6 por nº de saidas na janela)
tg = des_win.groupby("gestor").size().sort_values(ascending=False).head(6)

# receita por empresa (nivel empresa) - barato de fabricar
receita = {"Nexus Logistica": 210_000_000, "TransData": 96_000_000, "Cargo Prime": 74_000_000}

agg = dict(
    ref=REF_END.isoformat(),
    meses=[me.strftime("%b/%y") for me in MONTHS],
    hc_mes=hc_mes, adm_mes=adm_mes, des_mes=des_mes,
    hc_atual=hc_atual, hc_medio_12=hc_medio_12,
    turnover_12=turnover_12, turnover_vol=turnover_vol, turnover_invol=turnover_invol,
    retencao=retencao, tx90=tx90, tempo_medio_anos=tempo_medio_anos,
    massa=massa, custo_total=custo_total, custo_func=custo_func,
    hc_dept={k:int(v) for k,v in hc_dept.items()},
    hc_emp={k:int(v) for k,v in hc_emp.items()},
    mulheres=mulheres, negros=negros, mulheres_lid=mulheres_lid, negros_lid=negros_lid,
    vol=vol, invol=invol,
    turnover_gestor={k:int(v) for k,v in tg.items()},
    total_registros=len(df), cpfs_duplicados=5
)
os.makedirs(BASE+"/dashboard", exist_ok=True)
with open(BASE+"/dashboard/agg.json","w") as f:
    json.dump(agg,f,ensure_ascii=False,indent=2)

# ---------- ESCREVE AS 3 FONTES DIVERGENTES ----------
OUT = f"{BASE}/data"; os.makedirs(OUT, exist_ok=True)

def br_money(v):  # 3500.5 -> "3.500,50"
    return f"{v:,.2f}".replace(",","X").replace(".",",").replace("X",".")

# ---- Empresa A: Nexus Logistica ---- dump SQL (MySQL): DDL + INSERTs, dd/mm/aaaa, decimal virgula, PT-BR
A = df[df.empresa=="Nexus Logistica"].copy()
depA={"Tecnologia":"Tecnologia da Informacao","Operacoes":"Logistica","Comercial":"Comercial","Financeiro":"Financeiro","Recursos Humanos":"Recursos Humanos","Atendimento":"Atendimento","Marketing":"Marketing"}
nivA={"Junior":"Junior","Pleno":"Pleno","Senior":"Senior","Coordenador":"Coordenador","Gerente":"Gerente","Diretor":"Diretor"}
motA={"Voluntario":"Pedido de demissao","Involuntario":"Demissao sem justa causa"}
recA=pd.DataFrame({
    "CPF":A.cpf, "Nome":A.nome, "Matricula":A.matricula, "Depto":A.departamento.map(depA),
    "Funcao":A.cargo, "Nivel_Cargo":A.nivel.map(nivA), "Gestor_Direto":A.gestor,
    "Dt_Admissao":A.data_admissao.apply(lambda d:d.strftime("%d/%m/%Y")),
    "Dt_Deslig":A.data_desligamento.apply(lambda d:d.strftime("%d/%m/%Y") if d else ""),
    "Situacao":A.data_desligamento.apply(lambda d:"Desligado" if d else "Ativo"),
    "Motivo_Deslig":A.tipo_desligamento.map(motA).fillna(""),
    "Salario_Base":A.salario.apply(br_money), "Sexo":A.genero, "Cor_Raca":A.raca
})

def sql_val(v):  # celula -> literal SQL ('...' ou NULL); vazio vira NULL
    if v is None or (isinstance(v, str) and v == ""): return "NULL"
    return "'" + str(v).replace("'", "''") + "'"

_colsA = list(recA.columns)
_linhas = ",\n  ".join("(" + ", ".join(sql_val(v) for v in row) + ")"
                       for row in recA.itertuples(index=False, name=None))
_sql = f"""-- ============================================================
-- CAMADA STAGING (raw) -- Empresa A (Nexus Logistica)
-- Espelha a fonte 1:1. Tudo VARCHAR de proposito. Dialeto: MySQL.
-- ============================================================
DROP TABLE IF EXISTS `stg_empresa_a_nexus`;
CREATE TABLE `stg_empresa_a_nexus` (
  `stg_id` INT AUTO_INCREMENT PRIMARY KEY,
{chr(10).join(f'  `{c}` VARCHAR(120),' for c in _colsA)}
  `origem_arquivo` VARCHAR(60) DEFAULT 'stg_empresa_a_nexus.sql',
  `carregado_em` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO `stg_empresa_a_nexus` ({', '.join(f'`{c}`' for c in _colsA)}) VALUES
  {_linhas};
"""
with open(f"{OUT}/stg_empresa_a_nexus.sql", "w", encoding="utf-8") as f:
    f.write(_sql)

# ---- Empresa B: TransData ---- CSV , virgula, ISO date, decimal ponto, EN
B = df[df.empresa=="TransData"].copy()
depB={"Tecnologia":"IT","Operacoes":"Operations","Comercial":"Sales","Financeiro":"Finance","Recursos Humanos":"HR","Atendimento":"Customer Service","Marketing":"Marketing"}
nivB={"Junior":"Jr","Pleno":"Mid","Senior":"Sr","Coordenador":"Coordinator","Gerente":"Manager","Diretor":"Director"}
motB={"Voluntario":"Voluntary","Involuntario":"Involuntary"}
recB=pd.DataFrame({
    "cpf":B.cpf, "employee_name":B.nome, "emp_id":B.matricula, "department":B.departamento.map(depB),
    "job_title":B.cargo, "seniority":B.nivel.map(nivB), "manager":B.gestor,
    "hire_date":B.data_admissao.apply(lambda d:d.strftime("%Y-%m-%d")),
    "termination_date":B.data_desligamento.apply(lambda d:d.strftime("%Y-%m-%d") if d else ""),
    "status":B.data_desligamento.apply(lambda d:"T" if d else "A"),
    "termination_type":B.tipo_desligamento.map(motB).fillna(""),
    "monthly_salary":B.salario.round(2), "gender":B.genero.map({"M":"Male","F":"Female"}),
    "ethnicity":B.raca.map({"Branca":"White","Parda":"Brown","Preta":"Black","Amarela":"Asian","Indigena":"Indigenous"})
})
recB.to_csv(f"{OUT}/empresa_B_transdata.csv", sep=",", index=False, encoding="utf-8")

# ---- Empresa C: Cargo Prime ---- XLSX, CPF formatado, data real Excel, Sim/Nao, PT-BR outro vocab
C = df[df.empresa=="Cargo Prime"].copy()
depC={"Tecnologia":"TI","Operacoes":"Operacoes","Comercial":"Vendas","Financeiro":"Fin","Recursos Humanos":"Gente e Gestao","Atendimento":"SAC","Marketing":"Mkt"}
nivC={"Junior":"I","Pleno":"II","Senior":"III","Coordenador":"Coord","Gerente":"Ger","Diretor":"Dir"}
motC={"Voluntario":"Espontanea","Involuntario":"Involuntaria"}
def fmt_cpf(c): return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}"
recC=pd.DataFrame({
    "Documento":C.cpf.apply(fmt_cpf), "Colaborador":C.nome, "Registro":C.matricula,
    "Area":C.departamento.map(depC), "Cargo":C.cargo, "Faixa":C.nivel.map(nivC), "Lider":C.gestor,
    "Admissao":pd.to_datetime(C.data_admissao),
    "Desligamento":pd.to_datetime(C.data_desligamento),
    "Ativo?":C.data_desligamento.apply(lambda d:"Nao" if d else "Sim"),
    "Tipo Saida":C.tipo_desligamento.map(motC).fillna(""),
    "Remuneracao":C.salario.round(2), "Genero":C.genero.map({"M":"Masculino","F":"Feminino"}),
    "Raca/Cor":C.raca
})
with pd.ExcelWriter(f"{OUT}/empresa_C_cargoprime.xlsx", engine="openpyxl", datetime_format="dd-mm-yyyy") as xw:
    recC.to_excel(xw, index=False, sheet_name="Colaboradores")

# ---- Receita por empresa ----
pd.DataFrame({"empresa":list(receita),"receita_anual_brl":list(receita.values())}).to_csv(
    f"{OUT}/receita_por_empresa.csv", index=False, encoding="utf-8")

print("Arquivos gerados em", OUT)
print(json.dumps({k:agg[k] for k in ["hc_atual","hc_medio_12","turnover_12","turnover_vol","turnover_invol","retencao","tx90","tempo_medio_anos","massa","custo_func","mulheres","negros","mulheres_lid","negros_lid","total_registros"]}, ensure_ascii=False, indent=2))
print("HC por mes:", agg["hc_mes"])
print("HC por dept:", agg["hc_dept"])
print("HC por empresa:", agg["hc_emp"])

# ---- dump linha-a-linha (canonico) para alimentar o dashboard interativo ----
rows_json = []
for _,r in df.iterrows():
    rows_json.append(dict(
        emp=r["empresa"], dep=r["departamento"], niv=r["nivel"], ges=r["gestor"],
        adm=r["data_admissao"].isoformat(),
        des=(r["data_desligamento"].isoformat() if r["data_desligamento"] else None),
        tipo=r["tipo_desligamento"], sal=float(r["salario"]),
        gen=r["genero"], rac=r["raca"]
    ))
with open(BASE+"/dashboard/rows.json","w") as f:
    json.dump(dict(ref=REF_END.isoformat(),
                   meses=[me.isoformat() for me in MONTHS],
                   rows=rows_json), f, ensure_ascii=False)
print("rows.json:", len(rows_json), "linhas")
