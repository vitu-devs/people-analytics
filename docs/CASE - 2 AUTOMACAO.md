# Case 2: Automação da disponibilização das informações por Área

**Objetivo:** como automatizar a entrega das informações de Pessoas por Área para a gestão, a partir da base única consolidada. Cada gestor deve conseguir acompanhar os indicadores da sua área, com dados atualizados automaticamente e sob governança.

---

## 1. Princípio da solução: um relatório, muitas áreas

Em vez de gerar um relatório por área (38 empresas × 7 áreas dá centenas de artefatos para manter), publica-se um único modelo de dados e um único relatório, e a segurança decide o que cada pessoa enxerga.

- O gestor de Operações abre o relatório e vê apenas Operações.
- O RH corporativo abre o mesmo relatório e vê a holding inteira.
- O visual é idêntico; muda só o recorte de dados, controlado por RLS (segurança em nível de linha).

Isso entrega auto-serviço com governança: um só ponto de manutenção, atualização automática e acesso segregado.

---

## 2. Definição de "Área"

Área é a unidade organizacional já modelada em `dim_area` (Atendimento, Comercial, Financeiro, Marketing, Operações, Recursos Humanos, Tecnologia). É o grão de entrega da automação.

O elo entre a pessoa que acessa e a área que ela pode ver é uma tabela de mapeamento `gestor ↔ área` (e-mail corporativo para área). Essa tabela é o que a RLS consulta em tempo de execução.

| usuario (e-mail) | area |
|---|---|
| gestor.operacoes@nstech.com.br | Operacoes |
| gestor.tecnologia@nstech.com.br | Tecnologia |
| rh.corporativo@nstech.com.br | (todas) |

---

## 3. Arquitetura de automação (end-to-end)

```mermaid
flowchart LR
    subgraph F["Fontes: 38 empresas"]
        F1[(Nexus<br/>dump SQL)]
        F2[/TransData<br/>CSV/]
        F3[/Cargo Prime<br/>XLSX/]
        F4["+ empresas"]
    end

    F1 & F2 & F3 & F4 --> ING["Ingestão agendada<br/>1 adaptador por fonte<br/>(pandas)"]
    ING --> L[(Landing<br/>bruto imutável)]
    L --> STG[(Staging<br/>texto + lineage)]
    STG --> DP["De-para<br/>base_unica canônica"]
    DP --> STAR["Star schema<br/>fato_vinculo + 6 dims<br/>(DuckDB)"]
    STAR --> PUB[(Publicação<br/>Parquet / warehouse)]
    PUB --> PBI["Power BI Service<br/>refresh agendado"]
    PBI --> RLS{{"RLS por Área"}}
    RLS --> G1["Gestor<br/>Operações"]
    RLS --> G2["Gestor<br/>Tecnologia"]
    RLS --> G3["RH<br/>corporativo"]

    QA["Validação / Qualidade<br/>(asserts, quarentena)"] -.gate.-> STAR
    LOG["Logging + alertas"] -.observa.-> ING
```

**Estágios:**

1. **Fontes.** Cada uma das 38 empresas expõe seu extrato de RH (dump SQL, CSV, XLSX, API).
2. **Ingestão agendada.** Um adaptador por fonte (em pandas) lê o formato específico e absorve a "borda suja". É o único ponto que conhece o formato original.
3. **Landing.** Cópia bruta e imutável do que chegou, para auditoria e reprocessamento.
4. **Staging.** Dados como texto, com colunas de linhagem (fonte, data de carga) para rastreabilidade.
5. **De-para para `base_unica`.** Tradução de vocabulário, idioma, data e decimal para o padrão canônico único.
6. **Star schema.** `fato_vinculo` mais 6 dimensões, construído em DuckDB (SQL).
7. **Publicação.** Export em Parquet (ou carga em warehouse) pronto para consumo.
8. **Power BI Service.** Dataset publicado, com refresh agendado.
9. **Consumo por Área.** A RLS entrega a cada gestor apenas o recorte da sua área.

A validação de qualidade funciona como *gate*: se as regras (FKs nulas, contagens) falharem, a carga não avança. O logging observa cada etapa e dispara alerta em caso de falha.

---

## 4. Orquestração e agendamento

| Item | Proposta |
|---|---|
| Orquestrador | Um scheduler dispara o pipeline em janela definida (ex.: diária, de madrugada). As opções dependem do ambiente da nstech: Azure Data Factory, Databricks Jobs ou Apache Airflow no cenário cloud; Windows Task Scheduler ou cron numa versão enxuta on-premise. |
| Frequência | Diária para o quadro e os indicadores, já que RH não muda de minuto a minuto. Áreas críticas podem ter refresh mais frequente. |
| Idempotência | Reexecutar a mesma janela produz o mesmo resultado (Landing imutável mais reconstrução do star). Uma falha no meio reprocessa sem duplicar. |
| Refresh do relatório | O dataset no Power BI Service faz refresh agendado (via *gateway* quando a fonte é on-premise), logo após o pipeline concluir. |

Sequência: o pipeline de dados roda de madrugada, publica o Parquet ou warehouse, o gateway aciona o refresh agendado do dataset, e os gestores abrem o relatório atualizado pela manhã.

---

## 5. Disponibilização por Área com RLS (Row-Level Security)

A segregação por área é feita com um papel (role) dinâmico no modelo do Power BI, que filtra os dados pelo usuário autenticado.

Como funciona:
1. Cria-se a tabela de mapeamento `map_usuario_area` (usuario para area).
2. Define-se um papel RLS com um filtro em DAX que usa `USERPRINCIPALNAME()` (o e-mail de quem está logado).
3. Publica-se um relatório; cada gestor autenticado no Service vê apenas a sua área.

Exemplo de expressão RLS (na `dim_area`):

```dax
[area] IN
    CALCULATETABLE (
        VALUES ( map_usuario_area[area] ),
        map_usuario_area[usuario] = USERPRINCIPALNAME ()
    )
```

Para o RH corporativo, basta mapear o usuário a todas as áreas (ou isentá-lo do papel). A vantagem é a ausência de duplicação: um modelo, um relatório, N áreas, manutenção única.

---

## 6. Segurança e LGPD

Dado de Pessoas é dado pessoal, e parte dele é sensível. A automação já nasce com privacidade embutida.

| Aspecto | Tratamento |
|---|---|
| CPF | Dado pessoal. Usado como chave técnica; não é exposto nos relatórios de gestão (só agregados). |
| Raça e gênero | Dado sensível (art. 11 da LGPD). Exibidos apenas de forma agregada, nunca individualizados. |
| k-anonimato | Recortes com menos de cerca de 5 pessoas não são exibidos, para evitar reidentificação em áreas pequenas. |
| Minimização | Cada gestor recebe só o necessário para gerir sua área (princípio da finalidade). |
| Controle de acesso | RLS mais autenticação corporativa (Azure AD). O acesso é concedido por papel, não por pessoa. |
| Retenção | Política de retenção definida por tipo de dado; Landing com expurgo controlado. |
| Auditoria | Trilha de acesso (quem viu o quê e quando) via logs do Service. |

---

## 7. Escalabilidade: de 3 para 38 empresas

O ponto forte da arquitetura é que crescer não exige reescrever o core.

- Para cada empresa nova: 1 adaptador de ingestão mais 1 bloco de de-para. Só isso.
- Os de-para ficam dirigidos por configuração (um arquivo YAML ou CSV por fonte), não hardcoded. Mudar um mapeamento é editar config, não código.
- As camadas Staging, base_unica e Star não mudam: consomem o padrão canônico independentemente da origem.

Exemplo de de-para por configuração:

```yaml
transdata:
  formato: csv
  mapa_colunas:
    department: area
    seniority: nivel
    hire_date: data_admissao
  status:
    "resignation": Voluntario
    "dismissal": Involuntario
```

O resultado é um custo marginal baixo por empresa nova e um padrão replicável para as 38.

---

## 8. Operação e monitoramento

| Prática | O que faz |
|---|---|
| Logging por fase | Cada etapa registra sucesso ou erro (já implementado no pipeline). |
| Alertas | Falha em Extract, Transform ou Load notifica o time (e-mail ou Teams). |
| Quarentena | Registros que violam regras de qualidade vão para uma área de quarentena, sem travar a carga boa. |
| Dashboard de saúde | Painel de observabilidade do pipeline (última carga, volumes, falhas, SLA). |
| SLA de atualização | Compromisso de dados atualizados até um horário definido para a gestão. |

---

## 9. Roadmap

- Novos domínios: clima, desempenho e ponto (mesma arquitetura de adaptador mais de-para).
- Catálogo de dados e dicionário publicado para auto-serviço.
- Near-real-time para indicadores que exijam, como movimentação do dia.
- Alertas de negócio: quando o turnover de uma área ultrapassa o limite, o gestor é notificado.

---

## Como funciona, em 5 passos (resumo executivo)

1. **Ingere** automaticamente as fontes das 38 empresas (1 adaptador por fonte).
2. **Consolida** tudo na base única canônica e no star schema (DuckDB), com validação de qualidade como gate.
3. **Publica** o modelo e faz refresh agendado no Power BI Service.
4. **Segrega por Área** com RLS: um relatório, cada gestor vê só a sua área.
5. **Governa e monitora**: LGPD (dado sensível só agregado), logs, alertas e trilha de auditoria.
