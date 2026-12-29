# memory

**Propósito:** armazenamento e gestão do estado do projeto. Atualizar **no fim de cada dia de trabalho**; manter um único processo `[~]` ativo.

## 6.1 Estado atual

| Campo | Valor |
|-------|-------|
| Última alteração | 2026-12-19 |
| Fase | Fase 4 — v2.0 (T4.1 concluída; T3.1 e T3.2 à espera de dados do utilizador) |
| Versão | 1.2.0 |
| Processo ativo | Release v1.2.0 para o `main` (à espera do utilizador) |
| Bloqueios | T3.1/T3.2 sem dados regionais; histórico de migrações do Supabase diferente do repositório (acertar com `supabase migration repair` antes do próximo `db push`) |
| Risco principal | Staging no plano gratuito do Render (p95 > 3 s); licença da camada DGT por confirmar |

## 6.2 Registo diário

### 2026-10-06 (terça-feira)
- [x] Documentação inicial criada (PRD, Architecture, Design, Rules, Tasks, memory)
- [x] Stack definida; fontes priorizadas por fase

**Decisões**
- **D1** Frontend Streamlit (integração Python/ML)
- **D2** Backend FastAPI + Celery/Redis
- **D3** Supabase (PostgreSQL + PostGIS + Auth + Storage)
- **D4** Deploy: Streamlit Cloud/HF Spaces + Render/Fly.io (Vercel só se frontend for Next.js)
- **D5** MVP usa GBIF, regime florestal da DGT e TimoDS; The Well fora do MVP (D20); restantes datasets em v1.0+
- **D6** *Fine-tuning* regional adiado para v1.1
- **D7** ML é camada de estimativa; cálculo estrutural usa motores de engenharia validados

- [x] T0.1 Repositório local criado: estrutura, `.gitignore`, MIT, README, docs/ separados, branches `main` e `develop`

**Pendente (ação do utilizador):** criar o repositório remoto no GitHub, fazer push de `main` e `develop`, ativar branch protection.

### 2026-10-06 (terça-feira), continuação
- [x] T0.2 Ambiente de desenvolvimento: Poetry (`poetry.lock`), ruff, black, mypy (strict), pytest (cobertura mínima 70%), pre-commit, `.env.example`, smoke test
- Branch: `feature/dev-environment` (aguarda PR para `develop`)

**Decisões**
- **D8** Sem dependências de runtime no `pyproject.toml` até serem necessárias (cada uma entra com a sua tarefa, conforme Rules 3.3)
- **D9** Linha de 100 caracteres em ruff e black; docstrings Google Style via regras `D` do ruff
- **D10** Hook mypy limitado a `backend|frontend|shared` (alinhado com `pyproject.toml`)

### 2026-10-06 (terça-feira), T0.3
- [x] T0.3 CI: `.github/workflows/ci.yml` (job `checks`: ruff, black, mypy, pytest em PR para `main`/`develop`)
- Branch: `feature/ci`

**Decisões**
- **D11** Job único em Python 3.12 (nome estável `checks` para a branch protection); sem matriz 3.11/3.12
- **D12** Workflow só em `pull_request`; CD/deploy fica para a T0.6

**Pendente (ação do utilizador):** depois da primeira execução do workflow, em Settings → Branches exigir o status check `checks` em `main` e `develop`.

### 2026-10-06 (terça-feira), T0.4
- [x] T0.4 Supabase: migrações PostGIS, `projects`, `analysis_areas` (RLS, GIST) e 5 buckets privados; testes pgTAP (22 verificações, todas a passar numa base PostgreSQL 16 + PostGIS local que imita o Supabase)
- Branch: `feature/supabase-setup`

**Decisões**
- **D13** `users` = `auth.users`; só `projects` e `analysis_areas` no esquema inicial, as outras tabelas entram com as suas tarefas
- **D14** Soft delete: utilizadores não têm `DELETE` (sem grant nem policy); apagam com `deleted_at`
- **D15** `analysis_areas.geom` é `Polygon` 4326 com `ST_IsValid` obrigatório (Rules R1)
- **D16** Storage: buckets privados, acesso por pasta `<user_id>/…`
- **D18** Chaves Supabase: `publishable`/`secret` (as `anon`/`service_role` estão em descontinuação); variáveis `SUPABASE_PUBLISHABLE_KEY` e `SUPABASE_SECRET_KEY`
- **D17** Testes de BD em pgTAP (`supabase test db`); a segurança foi validada por mutação (5 quebras deliberadas, todas apanhadas)

**Verificado pelo utilizador:** `db push` aplicado; query de verificação devolveu `1 | 2 | 1 | 5 | 6 | 4` (PostGIS, 2 tabelas com RLS, índice GIST, 5 buckets privados, 6 policies em `public`, 4 em `storage`); `curl` com a publishable key recusado (HTTP 401, `42501`) e com a secret key `[]` (HTTP 200); `.env` preenchido. **Advisors → Security** não foi reportado.

**Por testar:** as migrações foram testadas num PostgreSQL local com um mock de `auth`/`storage`, não no Supabase real. Policies de UPDATE/DELETE do Storage sem teste dedicado.

### 2026-10-06 (terça-feira), T0.5
- [x] T0.5 Auditoria de fontes do MVP: `docs/data_sources.md` (GBIF, regime florestal, TimoDS, The Well)
- Branch: `docs/data-sources-audit`

**Achados**
- GBIF: sem limite de taxa fixo (HTTP 429 possível); `limit` máx. 300 e `offset` máx. 100 000; licença por registo. O "100 pedidos/min" do rascunho inicial era do iNaturalist
- O serviço OGC API da DGT encontrado tem uma só coleção de conteúdo desconhecido; o regime florestal está num **ArcGIS REST FeatureServer** (2000 registos por pedido, SRS 3857)
- TimoDS (CC BY 4.0, 60 000 vigas) é sintético e só tem cargas unitárias: valida contra outro software FEM, não contra ensaios
- The Well (16 datasets de PDE genéricas) **não tem dados de edifícios, microclima ou geografia**; F4 e F6 do PRD ficam sem base de dados

**Decisões (aprovadas pelo utilizador em 2026-10-06)**
- **D19** (P1) Serviço florestal usa o ArcGIS REST FeatureServer da DGT, não "OGC API InterGeoPT"
- **D20** (P2) The Well fora do MVP; estrutural usa PyNite/anastruct validado com TimoDS
- **D21** (P3) F6 sem fonte pública; depende de dados regionais reais do utilizador
- **D22** (P4) GBIF filtrado por lista de permitidos (só CC0 e CC BY 4.0; o GBIF também tem `UNSPECIFIED` e `UNSUPPORTED`); licença de cada registo no relatório
- **D23** (P5) O3 mede concordância com *benchmark* sintético; os relatórios di-lo

**Testes ao vivo (2026-10-06):** GBIF devolveu 19 965 ocorrências num polígono de ~3,8 km² (17 146 com licença permitida); facetas por espécie funcionam num só pedido; camada florestal 1562 tem só **209 polígonos** (cabe num pedido: sincronizar para PostGIS); a coleção `0` da OGC API da DGT é `PTP_AIGP` (não é regime florestal)

**Pendente (passa para a T1.5):** licença da camada florestal (bloqueia a redistribuição); PROF e corredores ecológicos não localizados; confirmar se os 209 polígonos são a cobertura completa

**Próximo passo:** T0.6

### 2026-11-01 (domingo)
- [x] CI `checks` verde (ruff, black, mypy strict, pytest): 199 testes, cobertura ≥ 85% (PR #12)
- [x] Backend T1.1–T1.7, frontend T1.8–T1.11 e relatório T1.12 implementados; T2.1 (morfologia) com dados simulados
- [x] Autorização (PR #13): relatórios em `<user_id>/<report_id>.pdf`, tarefas Celery com dono, `report_id` UUID, erros 500 genéricos
- [x] JWT Supabase (PR #13): JWKS (ES256/RS256) e HS256, `exp`/`sub`/`aud`/`iss` obrigatórios, JWKS indisponível → 503
- [x] Rotas `/geo`, `/ecology`, `/forest`, `/structural` autenticadas (PR #14)
- [x] Morfologia: área em m² via EPSG:3763, 400 fora de Portugal continental (PR #15, R1)
- [x] Painel ecológico ligado a `POST /ecology/area-species`: primeiro resultado real para o objetivo O2

**Decisões**
- **D24** CORS restrito por defeito; `*` rejeitado na configuração
- **D25** O algoritmo do cabeçalho do JWT só escolhe a fonte da chave (evita confusão de algoritmos)
- **D26** Estado de tarefas só em cache quando final (SUCCESS/FAILURE)
- **D27** Áreas fora da zona de validade do EPSG:3763 são rejeitadas em vez de calculadas com distorção; Angola exige outra projeção (P6–P10)
- **D28** Staging: backend no Render (Docker, deploy automático do `develop` depois de o CI passar), frontend no Streamlit Community Cloud, Sentry sem PII; migrações do Supabase aplicadas à mão com `supabase db push` até haver necessidade de automatizar
- **D29** Estrutural: motor FEM (PyNite) para viga de secção retangular em flexão plana, peso próprio incluído por defeito; validado só contra soluções analíticas. A comparação com o TimoDS (O3) exige descarregar os CSV do Zenodo e conhecer as colunas
- **D30** Estrutural: o motor da API passou de PyNite (Euler-Bernoulli) para um solver próprio de Timoshenko (`timoshenko.py`). Comparação com 2000 instâncias do TimoDS (2026-11-02): flexão e axial com erro máximo 0,011 % (casos 1, 2, 3, 5, 6); Euler-Bernoulli chegava a 203 % em vigas curtas (L/i < 20). Torção (caso 4) com erro mediano 79 % nos dois motores: o veio e a mola `c_x_A` batem com o TimoDS, mas a rotação em B é incompatível com `c_x_B`, logo a convenção do benchmark nesse extremo é diferente e a torção fica fora do O3 até à T1.6b. A API aceita secção retangular (área de corte de Cowper) ou propriedades explícitas, com `include_shear_deformation` opcional
- **D31** Torção (T1.6b, 2026-11-02): em 2364 instâncias do caso 4 do TimoDS, a mola de A inferida das rotações coincide com `c_x_A` e o binário aplicado é 1 kN·m, mas a mola implícita em B não coincide com `c_x_B` (mediana da razão 0,0002; percentis 5 e 95 em -0,65 e 1,59; negativa nalgumas, o que nenhum apoio passivo permite) e correlaciona com a posição da carga (Spearman 0,56 com `a`). Só a viga simétrica (a = 0,5) bate. Decisão: não usar o caso 4 como referência; a API não calcula torção. Hipóteses abertas: coluna `c_x_B` do conjunto de dados não é a usada no cálculo, ou convenção diferente no apoio de torção em B
- **D32** Staging no ar (2026-11-02): backend no Render (`city-planner-geo-api`), frontend no Streamlit Cloud. Dois erros de configuração encontrados: `frontend/requirements.txt` em falta (o Streamlit instalava o `pyproject.toml` inteiro) e `SUPABASE_URL` com o URL do painel em vez de `https://<projeto>.supabase.co` (no Streamlit deu 405 no registo; no Render deu 500 na validação do JWT). O `SUPABASE_URL` é sempre `https://<identificador>.supabase.co`
- **D33** Morfologia real (T2.1, 2026-11-02): fonte OpenBuildingMap por leitura direta de Parquet no S3 público com `pyarrow` (sem DuckDB nem extensões a instalar em runtime). Sem API de consulta, por isso: cache 24 h, limite de 5 km², timeout de 30 s. Alturas ausentes em ~25 % dos edifícios: as métricas de altura usam só os conhecidos e o FAR é limite inferior. Testado ao vivo pelo utilizador (`scripts/check_obm.py`): 2065 edifícios em 11,8 s num quarteirão de Lisboa, só 19 % com altura, o que enfraquece as métricas de altura e o FAR em Lisboa
- **D34** Alturas complementares (2026-11-09): comparadas OSM/Overture (sem ganho, o OBM já inclui OSM), GlobalBuildingAtlas (~97 % de altura, CC BY-NC 4.0, RMSE ≈ 5,5 m) e GHS-BUILT-H (100 m, CC BY 4.0). Como o projeto é **não comercial**, escolhido o GlobalBuildingAtlas: completa só os edifícios do OBM sem altura, marcados como estimativa (`height_source`), com atribuição e licença na resposta. Se o projeto passar a ter uso comercial, desligar esta fonte (alternativa: GHS-BUILT-H). A confirmar ao vivo com `scripts/check_gba.py`
- **D35** Verificação ao vivo do GBA (2026-11-09): Lisboa, 2065 edifícios em 14,4 s; altura OBM 19 %, estimada GBA 52 %, sem altura 28 %. UMCC descartado (imagens para ML, sem classes); Urban Taxonomy (HiMoC, ODbL) não cobre Portugal. T2.2 passa a tipologia por regras sobre as métricas existentes, assumida como heurística
- **D36** T2.2 implementada (2026-11-09): `typology` na resposta de `/morphology/analyze` e na página, com tipo, motivo e aviso. Limiares por calibrar (data_sources 5d)
- **D37** T2.3 (2026-11-10): catálogo de materiais com carbono do ÖKOBAUDAT 2024-II (CSV descarregado pelo utilizador; o site é inacessível ao assistente). Rejeitados ICE v5 (só educativo), EC3 (API sem produção) e ECO Portal (aprovação). Sem custos por omissão (não há fonte aberta; INE/IMPIC só índices) e sem durabilidade (sem fonte). Ordenação por GWP fóssil por omissão porque o biogénico da madeira é negativo. Por confirmar: página "Data Policy" do ÖKOBAUDAT antes de uso comercial
- **D38** T2.4 (2026-11-10): `POST /bim/quantities` com IfcOpenShell (LGPL). Declarado primeiro, geometria como alternativa para o volume, com a origem de cada valor à vista. Corpo bruto (sem multipart, evita dependência nova), limite 25 MB. LivingBIM (um edifício, multi-GB, licença por confirmar) e IFC-Bench (modelos com licenças mistas, benchmark de Q&A) descartados como fonte. Por fazer: testar com um IFC real; página no frontend; ligar as quantidades ao catálogo ÖKOBAUDAT
- **D39** T2.4 com IFC real (2026-11-16): `Building-Architecture.ifc` (buildingSMART). Declarado = geometria (razão 1,000) em 7 elementos. Proxies virtuais inflacionavam o total (180,9 m³ contra ≈30 m³): ficam fora do total por omissão (`include_proxies`). Agregados (telhado) não contam como sem volume. Chaminé sem geometria calculável: por investigar
- **D40** Angola como segundo território-alvo (decisão do utilizador, 2026-10-13; auditoria reconstruída em 2026-12-09 sobre o `develop` atual, substitui o PR #11). Fontes globais como contexto (ESA WorldCover 76,7% de exatidão global, Hansen GFC-2024-v1.12, Copernicus DEM, um modelo de superfície), GBIF só regional, CRS local por fuso UTM. Floresta de Angola **nunca** apresentada como informação oficial. Decisões P6–P10 por aprovar; nada alterado no PRD, na arquitetura nem nas Rules
- **D41** T2.6 (2026-12-09): vista 3D = blocos LoD1 em PyDeck (sem token, base Carto); alturas desconhecidas a 3 m e assinaladas. «Média regional» = comparação com a faixa envolvente (buffer 500 m por omissão) com as mesmas métricas; NÃO é média oficial (fonte futura: INE BGRI). Pegadas limitadas a 6000 (as maiores). Unity/Cesium/glTF: evolução futura
- **D42** Alturas GBA (2026-12-09): sem polígono a conter o centroide, usa-se o de maior sobreposição com uma pegada aproximada (quadrado de igual área), se ≥ 30 % da pegada. Ganho real nos 28 % de Lisboa sem altura NÃO medido (sem acesso à fonte a partir da sessão): correr `scripts/check_gba.py` antes/depois
- **D43** Limite de pedidos (2026-12-15): biblioteca `limits` usada diretamente como dependência do FastAPI, em vez do decorador do `slowapi` (que é um invólucro sobre ela). Motivo: o decorador exige `request`/`response` em cada rota e corre antes da autenticação, por isso contaria por IP, e atrás do proxy do Render todos os clientes partilham o IP. Conta por `sub` do JWT: 120/min em todas as rotas autenticadas e mais 20/min e 300/dia nas caras (GBIF, floresta, morfologia, BIM, criar PDF). Memória do processo; com vários workers usar Redis (`RATE_LIMIT_STORAGE_URI`)

- **D44** Relatório PDF bilingue (2026-12-15): textos do relatório em `backend/app/locales/report_{en,pt}.json`, escolhidos pelo campo `language` de `POST /reports/structural` (`en` por omissão, para não mudar o resultado de clientes da API existentes). Não se traduz o que vem das fontes (espécies, materiais, notas, tipologia)

### 2026-12-15 (terça-feira)
- Tarefas: #50–#62 (lista de relatórios, idempotência, perfis IPE/HEA/HEB, área partilhada, event loop, limite de pedidos, exportação SIG, secções do PDF, projetos, chaves de API, SDK, interface PT-PT/EN) — `[x]`; T2.1 DBSM (#69) — `[x]`; T3.5 concluída (#63–#68, #70) — `[x]`
- Decisões: D43, D44
- Bloqueios: migração `api_keys` por aplicar (`supabase db push`); `RATE_LIMIT_ENABLED=false` no Render durante o teste de carga, a retirar depois; SDK por publicar no PyPI (conta do utilizador)
- Próximo passo: release v1.1.0 (`develop` → `main`) e tag `v1.1.0` pelo utilizador
- Feito depois: release v1.1.0 no `main` (#72) e tag `v1.1.0`; migração `api_keys` aplicada no Supabase pelo conector (RLS e permissões verificadas). O histórico remoto só tinha `20261026000000_initial_schema`, que não existe no repositório
- Última alteração: 2026-12-15 (fim do dia)

**Pendente (histórico, 2026-11-01)**
- Verificar o login com o Supabase real (`iss`/`aud`)
- Painel florestal com dados reais; relatório PDF com contexto ecológico
- Estrutural: falta validar com o TimoDS e suportar perfis IPE/HEA/HEB; licença DGT; PROF; T0.6; auditoria de Angola (T0.5b, `docs/angola-audit-v2`) e decisões P6–P10 por aprovar

**Próximo passo:** verificar o relatório PDF e o Sentry em staging
- Última alteração: 2026-11-01 (fim do dia)

### 2026-12-18/19 (sexta-feira e sábado)
- Tarefas: T4.1 DBSM nos 27 países da UE (#74) e fonte DBSM no frontend (#75) — `[x]`; OpenBuildingMap em qualquer país, métricas em UTM (#77) — `[x]`; novo aspeto da interface (#76) — `[x]`; Sentry ligado no Render e falsos alertas de 4xx corrigidos (#78) — `[x]`
- Bloqueios: T3.1/T3.2 sem dados regionais; SDK por publicar no PyPI; teste de carga no staging à espera de `RATE_LIMIT_ENABLED=false` e de um token do utilizador
- Próximo passo: release v1.2.0 (`develop` → `main`) e tag `v1.2.0` pelo utilizador
- Última alteração: 2026-12-19

### 2026-12-29 (terça-feira)
- Tarefas: T0.5b, testes ao vivo de DEM, WorldCover e Hansen em Angola (cobertura completa) — `[~]`; cobertura do solo no relatório PDF, T3.2 (dados regionais), T3.1 (calibração regional) e publicação do SDK no PyPI — em PR, um por tarefa
- Decisões: **D45** o *fine-tuning* regional (F6) é uma calibração das alturas estimadas do GlobalBuildingAtlas com medições do utilizador, validada por blocos de terreno, e não o treino de uma rede; só se guarda se reduzir o erro
- Bloqueios: piloto de Lisboa da T3.1 sem medições reais; contagens do GBIF em Angola; P6–P10 por aprovar; T4.2 à espera dos autores do STEEL-3dPointClouds; registo do projeto no PyPI (conta do utilizador)
- Próximo passo: rever e integrar os PRs; depois, release v1.3.0
- Última alteração: 2026-12-29

## 6.3 Processo atual (um por vez)

| Campo | Valor |
|-------|-------|
| ID | T0.6 |
| Nome | Sentry + CD de staging |
| Estado | `[ ]` não iniciado |
| Dependências | T0.3, T0.4 |
| Checklist | escolher alojamento do backend (Render ou Fly.io) · Sentry · workflow de deploy · decidir como aplicar as migrações do Supabase (integração GitHub ou Actions) |

## 6.4 Fila de processos

| Ordem | ID | Nome | Estado |
|-------|----|------|--------|
| 1 | T0.1 | Repositório e estrutura | `[x]` |
| 2 | T0.2 | Ambiente de desenvolvimento | `[x]` |
| 3 | T0.3 | CI | `[x]` |
| 4 | T0.4 | Supabase | `[x]` |
| 5 | T0.5 | Auditoria de fontes de dados | `[x]` |
| 6 | T0.6 | Sentry + CD staging | `[ ]` |
| 7 | T1.6 | Estrutural: FEM e TimoDS | `[x]` (torção: T1.6b) |
| 8 | T1.10 | Painel florestal real | `[x]` |
| 9 | T1.13 | E2E e staging | `[x]` |

## 6.5 Métricas

| Métrica | Atual | Meta MVP |
|---------|-------|----------|
| Tarefas de setup concluídas | 5 | 6 |
| Cobertura de testes | 94% (664 testes) | 70% |
| Fontes integradas | GBIF, DGT, TimoDS, OpenBuildingMap, GlobalBuildingAtlas, DBSM, ÖKOBAUDAT | 4 |
| Staging | sim (Render + Streamlit Cloud) | sim |

## 6.6 Riscos

| ID | Risco | Prob. | Impacto | Mitigação |
|----|-------|-------|---------|-----------|
| R1 | Limites de taxa/indisponibilidade de APIs (GBIF, DGT) | Média | Alto | Cache, backoff, fallback estático |
| R2 | ~~Custo/tamanho do The Well~~ | n/a | n/a | Encerrado: The Well fora do MVP (D20) |
| R3 | Cobertura do serviço florestal da DGT incompleta | Média | Médio | Verificar em T0.5; dados estáticos de reserva |
| R4 | Datasets sem cobertura em Portugal (CITYLID, Glasgow) | Alta | Médio | Usar para validar métodos, não como fonte local |
| R5 | Responsabilidade por resultados de engenharia | Média | Alto | Aviso obrigatório, validação contra referências, rótulo de estimativa |
| R6 | Licenças de datasets incompatíveis com uso comercial | Média | Alto | Auditoria em T0.5 |
| R7 | Vendor lock-in Supabase | Baixa | Médio | PostgreSQL padrão |
| R8 | Limite de tamanho de ficheiro do plano Supabase vs. LiDAR de até 5 GB | Média | Médio | Confirmar plano; upload resumível ou Cloudflare R2 |
| R9 | The Well não tem dados de edifícios/microclima/geografia; F4 e F6 sem base de dados | Alta | Alto | Decisões D20 e D21 (P2 e P3) |
| R10 | Licença da camada "Regime florestal" por confirmar | Média | Médio | Bloqueio da T1.5: confirmar com ICNF/DGT antes de redistribuir |
| R11 | Cálculo estrutural simplificado pode ser lido como dimensionamento | Média | Alto | Aviso obrigatório; FEM de Timoshenko validado com o TimoDS (flexão); torção não suportada |
| R12 | Sem limite de pedidos nas rotas autenticadas | Média | Médio | Mitigado (D43): limite por utilizador; em memória do processo, por isso cada worker conta à parte |
| R13 | Dados oficiais de Angola (floresta, cartografia) podem não existir em formato digital aberto | Alta | Médio | Fontes globais abertas com avisos nos relatórios; email ao IDF |

## 6.7 Modelo de entrada diária (copiar)

```
### AAAA-MM-DD (dia da semana)
- Tarefa(s): ID — estado
- Decisões:
- Bloqueios:
- Próximo passo:
- Última alteração: AAAA-MM-DD (fim do dia)
```

## 6.8 Histórico de versões

| Versão | Data | Alterações |
|--------|------|------------|
| 0.1.0 | 2026-10-06 | Documentação inicial |
| 0.2.0 | 2026-10-06 | Decisões P1–P5 da auditoria de fontes aplicadas a PRD, arquitetura, Rules e Tasks |
| 0.2.1 | 2026-10-06 | T0.5 concluída: testes ao vivo registados; regra de licenças do GBIF por lista de permitidos |
| 0.3.0 | 2026-11-01 | Estado após T1.1–T1.12 e T2.1 (parcial): CI verde, autorização, JWT, rotas autenticadas, morfologia em m², painel ecológico real |
| 1.0.0 | 2026-12-14 | Release v1.0: T2.1–T2.4, T2.6–T2.8 (morfologia 3D, materiais, IFC, carga, OpenAPI, guia); ver `CHANGELOG.md` |
| 1.1.0 | 2026-12-15 | Release v1.1: DBSM, projetos, chaves de API, SDK, limite de pedidos, exportação SIG, interface e PDF em PT-PT/EN; ver `CHANGELOG.md` |
| 1.2.0 | 2026-12-19 | Release v1.2: DBSM UE-27 (T4.1), OpenBuildingMap em qualquer país, novo aspeto da interface, Sentry; ver `CHANGELOG.md` |
