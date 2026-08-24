# Governança de Dados: People Analytics

Este documento descreve como a confiabilidade e a conformidade dos dados de Pessoas são sustentadas: dicionário de dados, contratos por fonte, regras de qualidade, linhagem, papéis e privacidade. É o pilar que dá confiança aos indicadores e viabiliza a automação por Área (ver `CASE - 2 AUTOMACAO.md`).

---

## 1. Por que governança

Dado de Pessoas exige confiança, porque a gestão toma decisões de headcount, custo e diversidade com base nele, e exige conformidade, porque é dado pessoal e parte dele é sensível pela LGPD. A governança garante que o número apresentado seja correto, rastreável e acessado por quem pode.

---

## 2. Dicionário de dados (base canônica)

Campos da `base_unica` e chaves do star schema:

| Campo | Tipo | Descrição | Origem / de-para | Sensível |
|---|---|---|---|---|
| `cpf` | texto (11 díg.) | Chave única da pessoa | de-para: remove máscara/pontos | Sim (pessoal) |
| `nome` | texto | Nome do colaborador | direto da fonte | Sim (pessoal) |
| `empresa` | texto | Empresa da holding | direto / normalizado | Não |
| `area` | texto | Área organizacional | de-para (`department`, `Faixa`) para `area` | Não |
| `nivel` | texto | Nível/senioridade | de-para (`seniority`) para `nivel` | Não |
| `gestor` | texto | Gestor responsável | direto da fonte | Não |
| `data_admissao` | data | Início do vínculo | de-para de formatos de data | Não |
| `data_desligamento` | data (nulo=ativo) | Fim do vínculo | de-para de formatos de data | Não |
| `tipo_desligamento` | domínio | Voluntário / Involuntário / (vazio=ativo) | de-para de códigos/textos | Não |
| `salario_mensal` | numérico | Salário mensal | normalização decimal (`,` para `.`) | Sim (pessoal) |
| `genero` | domínio | Gênero | direto / normalizado | Sim (art. 11) |
| `raca` | domínio | Raça/cor | direto / normalizado | Sim (art. 11) |

Chaves do star: `fato_vinculo` (grão vínculo) referencia `dim_colaborador` (CPF), `dim_empresa`, `dim_area`, `dim_cargo`, `dim_gestor` e `dim_calendario` (admissão e desligamento). A integridade referencial é garantida por FK não nula.

---

## 3. Contrato de dados (data contract) por fonte

Cada fonte adere a um contrato: o que a plataforma espera receber e o que acontece se algo mudar.

| Item | Definição |
|---|---|
| Schema esperado | Conjunto de colunas e tipos que o adaptador da fonte sabe ler. |
| Campos obrigatórios | `cpf`, `nome`, `empresa`, `data_admissao`, `salario_mensal`, `area`, `nivel`. Sem eles, o registro vai para quarentena. |
| SLA de entrega | A fonte disponibiliza o extrato até um horário acordado (ex.: 02h), para caber na janela de carga. |
| Se a fonte mudar | Mudança de schema é detectada na validação (coluna faltando ou novo tipo). Isso gera alerta ao data owner e bloqueia a carga daquela fonte, sem contaminar as demais. |
| Se a fonte quebrar ou atrasar | O pipeline segue com as demais fontes; a fonte ausente mantém o último dado válido e é sinalizada no dashboard de saúde. |

---

## 4. Qualidade de dados

Regras aplicadas na carga, com os asserts do pipeline como gate (se falharem, a execução para e retorna código diferente de zero):

| Regra | Verificação |
|---|---|
| Unicidade | `cpf + empresa` único (um vínculo por pessoa por empresa). |
| Integridade referencial | 0 FKs nulas no fato (validado a cada execução). |
| Coerência de datas | `data_admissao` menor ou igual a `data_desligamento` (quando desligado). |
| Domínio de status | `tipo_desligamento` pertence a {Voluntário, Involuntário, vazio}. |
| Domínio gênero/raça | Valores dentro do domínio canônico esperado. |
| Contagens-âncora | 460 vínculos, 455 CPFs distintos; desvio inesperado dispara alerta. |

Registros que violam regras vão para quarentena. Eles não são descartados nem travam a carga boa, e são revisados com o data owner da fonte.

---

## 5. Linhagem e rastreabilidade

- Cada registro carrega colunas de proveniência desde o Staging: fonte de origem e data de carga.
- É possível partir de um número no dashboard e voltar até a linha original na fonte: `indicador → fato → base_unica → staging → landing (bruto)`.
- A camada Landing imutável preserva o dado exatamente como chegou, para auditoria e reprocessamento.

---

## 6. Papéis e responsabilidades (RACI)

| Atividade | Data Owner (fonte/empresa) | Data Steward (plataforma) | Consumidor (gestor de área) |
|---|---|---|---|
| Qualidade do dado na origem | R/A | C | I |
| De-para e modelagem canônica | C | R/A | I |
| Regras de qualidade e quarentena | C | R/A | I |
| Definição de indicadores | C | R | A |
| Acesso por área (RLS) | I | R | A |
| Uso e interpretação | I | C | R/A |

*(R=Responsável, A=Aprova, C=Consultado, I=Informado)*

---

## 7. Privacidade e LGPD

| Tema | Tratamento |
|---|---|
| Dado pessoal x sensível | Pessoal: CPF, nome, salário. Sensível (art. 11): raça e gênero. |
| Base legal / finalidade | Uso restrito a People Analytics agregado para gestão; não para decisão individual automatizada. |
| Minimização | Cada gestor acessa só o necessário à sua área (via RLS). |
| Agregação obrigatória | Raça e gênero nunca individualizados; k-anonimato (recorte com menos de cerca de 5 pessoas não é exibido). |
| Anonimização / pseudonimização | CPF não é exposto no consumo; identificadores diretos ficam na camada técnica. |
| Retenção | Política por tipo de dado; expurgo controlado da Landing. |
| Auditoria de acesso | Trilha de quem acessou o quê e quando (logs do Power BI Service mais Azure AD). |

---

## 8. Gestão de mudanças e versionamento

- De-para versionado: os mapeamentos por fonte (config YAML ou CSV) ficam sob controle de versão, então toda alteração é rastreável e reversível.
- Modelo versionado: mudanças no star schema passam por controle de alteração (o que mudou, por quê e o impacto nos indicadores).
- Mudança de schema na fonte: detectada pela validação e avaliada pelo Data Steward antes de entrar em produção.
- Reprocessamento: como a Landing é imutável e o pipeline é idempotente, qualquer correção de regra pode ser reaplicada ao histórico sem perda.
