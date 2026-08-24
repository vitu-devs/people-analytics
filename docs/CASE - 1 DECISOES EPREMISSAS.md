# Case 1: Decisões e Premissas

**Projeto:** People Analytics, consolidação de dados de Pessoas de uma holding
**Escopo deste documento:** apresentar de forma breve as principais decisões de modelagem e as premissas adotadas na construção da base única e dos indicadores.

---

## 1. Contexto e objetivo

Para o teste, criei 3 fontes fictícias que representam a diversidade das 38 empresas. Elas são deliberadamente diferentes entre si, para provar que a consolidação resolve o caso geral, e não um caso fácil.

---

## 2. Fontes de dados criadas

| Empresa | Formato | Receita anual | Divergências propositais |
|---|---|---|---|
| Nexus Logística | Dump SQL (MySQL) | R$ 210 M | PT-BR; data `dd/mm/aaaa`; salário `7.529,77` (vírgula decimal); CPF sem máscara; `INSERT INTO` |
| TransData | CSV | R$ 96 M | Inglês (`department`, `seniority`); data ISO `aaaa-mm-dd`; decimal com ponto |
| Cargo Prime | XLSX (Excel) | R$ 74 M | PT-BR, outro vocabulário (`Faixa`, `Lider`); CPF mascarado `000.000.000-00`; data tipada |

Receita total consolidada: R$ 380 M.

---

## 3. Regras de consolidação e tratamento

| Tema | Regra adotada |
|---|---|
| Chave de pessoa | CPF, apenas dígitos (remove máscara, pontos e traços). É o identificador natural e único de uma pessoa entre empresas diferentes. |
| Vocabulário / idioma | Camada de de-para traduz cada fonte para um padrão canônico único (ex.: `department`, `Faixa`, `setor` viram `area`). |
| Datas | Todos os formatos (`dd/mm/aaaa`, ISO, data tipada) convertidos para `DATE`. |
| Decimal | `7.529,77` e `7529.77` normalizados para o mesmo tipo numérico. |
| Status de desligamento | Códigos e textos divergentes reduzidos a um domínio fechado: Voluntário, Involuntário ou ativo (em branco). |
| Mesma pessoa em 2 empresas | 5 CPFs aparecem em 2 empresas. A regra é 1 pessoa igual a 1 colaborador com N vínculos: a pessoa é única na dimensão e cada emprego é uma linha no fato. |

Base canônica (`base_unica`): `cpf, nome, empresa, area, nivel, gestor, data_admissao, data_desligamento, tipo_desligamento, salario_mensal, genero, raca`.

---

## 4. Modelo de dados (star schema)

- Grão do fato igual a vínculo (colaborador × empresa), não a pessoa.
- Fato: `fato_vinculo` (460 linhas).
- Dimensões (6): `dim_colaborador` (455 CPFs distintos), `dim_empresa` (com receita), `dim_area` (7 áreas), `dim_cargo` (com flags de liderança e sênior+), `dim_gestor`, `dim_calendario` (spine diário).

Por que o grão é vínculo e não pessoa? Porque a mesma pessoa pode ter dois empregos ativos na holding (5 casos). Se o grão fosse a pessoa, perderíamos massa salarial, custo e headcount do segundo vínculo. O grão de vínculo mede corretamente custo e quadro por empresa e por área, e a `dim_colaborador` (grão de CPF) permite contar pessoas distintas quando necessário.

---

## 5. Premissas declaradas

| # | Premissa | Justificativa |
|---|---|---|
| 1 | Custo estimado igual a salário × 1,7 | Aproxima encargos e benefícios (cerca de 70%) sem dados de folha detalhada. Fica declarado como premissa e é fácil de recalibrar. |
| 2 | Janela de referência de 01/08/2025 a 31/07/2026 (12 meses) | Turnover e movimentação precisam de uma janela anual fechada; sem ela o cálculo distorce. |
| 3 | Headcount ao longo do tempo é calculado (ponto-no-tempo) em DAX | Evita congelar o quadro numa tabela; a medida recompõe o headcount ativo em qualquer data. |
| 4 | Foco no núcleo de indicadores | Clima, desempenho e ponto ficam no roadmap; o essencial (quadro, turnover, diversidade, custo) foi entregue completo. |
| 5 | 3 fontes representam as 38 empresas | Amostra que cobre todos os padrões de divergência; a arquitetura escala para as demais sem reescrita. |

---

## 6. Indicadores entregues

**Estoque / Headcount**
- Headcount ativo (31/07/2026): 359
- Tempo médio de casa: 5,7 anos

**Movimentação / Turnover** (janela 12m)
- Turnover: 17,5%. Retenção: 82,5%
- Voluntário: 11,1%. Involuntário: 6,5%. Até 90 dias: 6,15%
- Talentos críticos (sênior+): 19,1%, acima da média geral
- Área de maior turnover: Recursos Humanos (22,5%)

**Diversidade**
- Mulheres: 40,11% no geral, mas só 21,54% na liderança (gap de gênero)
- Negros/pardos: 42,06% no geral e 43,08% na liderança (sem gap racial na liderança)
- Total de líderes: 65

**Custo / Financeiro**
- Massa salarial: R$ 3.376.843,62/mês
- Custo estimado de pessoas: R$ 5,74 M/mês
- Receita por funcionário: R$ 1,06 M

---

## 7. Validação e qualidade

O pipeline confere e registra os números-chave a cada execução (seed fixo, reproduzível):

- 460 vínculos consolidados
- 455 CPFs distintos (460 menos 5 pessoas em 2 empresas)
- Headcount ativo em 31/07/2026: 359
- Massa salarial dos ativos: R$ 3.376.843,62
- 0 FKs nulas no fato. A integridade referencial é garantida por `assert`: se falhar, o pipeline quebra.

---

## Resumo das premissas

| Premissa | Decisão | Justificativa |
|---|---|---|
| Chave de pessoa | CPF (só dígitos) | Identificador único entre empresas |
| Pessoa em 2 empresas | 1 colaborador, N vínculos | Não perde custo/quadro do 2º vínculo |
| Grão do fato | Vínculo (colaborador × empresa) | Mede custo e quadro por empresa/área |
| Custo de pessoal | Salário × 1,7 | Encargos cerca de 70%, recalibrável |
| Janela de análise | 12 meses (ago/25 a jul/26) | Turnover anual fechado |
| Headcount temporal | Calculado em DAX (ponto-no-tempo) | Flexível, não congelado |
| Cobertura | 3 fontes como amostra das 38 | Cobre todos os padrões de divergência |
