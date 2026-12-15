# Tasks

**Regras de execução:** sequencial, uma tarefa `[~]` de cada vez; não iniciar N+1 sem concluir N. Legenda: `[ ]` pendente · `[~]` em curso · `[x]` concluída · `[!]` bloqueada · `[-]` cancelada. Cada tarefa termina com testes verdes e `memory.md` atualizado.

## Fase 0 — Setup
- [x] **T0.1** Criar repositório `city-planner-geo`, `.gitignore`, licença, README, estrutura de pastas (local concluído; remoto GitHub e branch protection pendentes, requerem a conta do utilizador)
- [x] **T0.2** `pyproject.toml` (Poetry), ruff, black, mypy, pytest, pre-commit, `.env.example`
- [x] **T0.3** CI GitHub Actions (lint + testes em PR) (workflow concluído; falta o utilizador exigir o check `checks` na branch protection depois da primeira execução)
- [x] **T0.4** Projeto Supabase: PostGIS, esquema inicial, RLS, buckets (migrações aplicadas e verificadas no projeto remoto; ver `supabase/README.md`)
- [x] **T0.5** Auditoria de fontes: confirmar URL, licença, esquema e limites de cada dataset/API do MVP (GBIF, InterGeoPT, TimoDS, The Well); registar em `docs/data_sources.md` (concluída em 2026-10-06; a licença da camada florestal e o PROF passam a ser verificações da T1.5)
- [~] **T0.5b** Auditoria de fontes para Angola (floresta, relevo, cobertura do solo, GBIF, CRS): `docs/data_sources.md`, secções 9–16 (documento escrito, revisto em 2026-12-09; faltam os testes ao vivo da secção 14, o email ao IDF e a aprovação das decisões P6–P10)
- [~] **T0.6** Configurar Sentry e CD para staging (código pronto: Sentry opcional por `SENTRY_DSN`, `Dockerfile`, `render.yaml` com deploy após CI verde; falta criar as contas e seguir `docs/deploy.md`)

## Fase 1 — MVP
- [x] **T1.1** Backend base: FastAPI, config Pydantic, logging, CORS, `/health` (CORS restrito por defeito a `http://localhost:8501`, `*` rejeitado; `HOST` 127.0.0.1)
- [x] **T1.2** Autenticação: validação JWT Supabase (JWKS ES256/RS256 e HS256; `exp`, `sub`, `aud`, `iss` obrigatórios), dependency `get_current_user`; exigida em `/geo`, `/ecology`, `/forest`, `/structural`, `/morphology`, `/reports`, `/orchestration` (falta verificar o login com o Supabase real; limite de pedidos por fazer)
- [x] **T1.3** Serviço Geo: `POST /geo/validate`, conversões 4326↔3763, testes
- [x] **T1.4** Serviço Ecológico (GBIF) com cache e testes mock; filtro de licenças (só CC0 e CC BY), lista de espécies por facetas (`speciesKey`; nomes via `/species/{key}` por verificar), `User-Agent`, backoff em HTTP 429, polígono anti-horário — `POST /ecology/area-species` (cache 24 h, retry)
- [x] **T1.5** Serviço Florestal (DGT, camada 1562 com 209 polígonos: avaliar sincronizar para o PostGIS em vez de consultar ao vivo; **confirmar a licença antes de redistribuir**) — `POST /forest/overlap`
- [x] **T1.6** Serviço Estrutural: viga de aço, `POST /structural/beam` (FEM de Timoshenko com apoios `pin`/`roller`/`fixed`, cargas pontuais, carga uniforme e peso próprio; secção retangular ou propriedades explícitas de um perfil; validado contra soluções analíticas e contra o TimoDS: flexão e axial com erro < 0,011 % em 2000 instâncias, ver `docs/memory.md` D30). **Torção não validada e não suportada** (T1.6b); catálogo IPE/HEA/HEB em T1.6c
- [x] **T1.6b** Torção: diagnóstico concluído (2364 instâncias do caso 4, `scripts/diagnose_timods_torsion.py`). O TimoDS é consistente em A e no binário aplicado, mas a rotação em B não corresponde a uma mola passiva com o valor de `c_x_B` (mola implícita negativa nalgumas instâncias). Torção fica fora do O3 e da API; reabrir se os autores do TimoDS esclarecerem a convenção
- [x] **T1.6c** Catálogo de perfis IPE 80–600, HEA/HEB 100–500 (`backend/app/services/steel_profiles.py`): dimensões da EN 10365, área, inércia no eixo forte e Avz (EN 1993-1-1 6.2.6) calculadas com os raios de concordância, erro < 1 % face às tabelas; campo `profile` em `POST /structural/beam`, `GET /structural/profiles` e escolha do perfil na página Structural
- [x] **T1.7** Orquestração: Celery + Redis, modelo de tarefa, estado/progresso em `/orchestration` (tarefas com dono; 404 para quem não é dono)
- [x] **T1.8** Frontend base: `app.py`, multipage, login, sidebar, `DisclaimerBanner`
- [x] **T1.9** `MapSelector` (desenho de polígono, validação, envio) (a página Geo envia a área a `POST /geo/area`, que a valida e mede; a última área fica na sessão e é reutilizada pelas páginas Ecology, Forest e Morphology)
- [x] **T1.10** Dashboards ecológico/florestal (ecológico com dados reais do GBIF via `/ecology/area-species`; florestal com a sobreposição real com o regime florestal da DGT via `/forest/overlap`; só Portugal, licença da camada por confirmar). O componente `ProgressTracker` deixou de ser usado
- [x] **T1.11** Vista estrutural (formulário + resultados)
- [x] **T1.12** Relatório PDF (Jinja2 + WeasyPrint, com fontes, licenças e o aviso do PRD 1.7; upload a Storage, `GET /reports/{id}`; ficheiros em `<user_id>/<report_id>.pdf`, só o dono acede; secção opcional de contexto ecológico GBIF com as 15 espécies mais registadas, vinda do último resultado da página Ecology; secções opcionais de morfologia urbana e de materiais (PRD F7), vindas das páginas Urban Morphology e Materials; template em `backend/app/templates/`)
- [x] **T1.13** Teste end-to-end e deploy em staging (backend no Render e frontend no Streamlit Community Cloud no ar desde 2026-11-02; login Supabase e análise estrutural verificados no browser: 0,20 mm, 3,9 MPa, utilização 0,02; `tests/test_e2e_flow.py` e `scripts/smoke_staging.py`). Por verificar em staging: relatório PDF (bibliotecas do WeasyPrint no Docker), Sentry (sem DSN), worker Celery (inexistente)

## Fase 2 — v1.0
- [x] **T2.1** Morfologia com edifícios reais do OpenBuildingMap (Parquet público, ODbL) + métricas (densidade, altura, ocupação): `POST /morphology/analyze` lê por tile com filtro `bbox`, cache 24 h, limite de 5 km², 503/504 se a fonte falhar; `data_source` `auto` (OBM) ou `mock` (só desenvolvimento). Testado ao vivo (Lisboa: 2065 edifícios em 11,8 s; 19 % com altura); página `Urban Morphology` no frontend. Alturas em falta completadas pelo GlobalBuildingAtlas (estimativas, CC BY-NC 4.0; testado ao vivo: Lisboa passa de 19 % para 71 % de edifícios com altura). DBSM R2025 (JRC, CC BY 4.0 + ODbL) como `data_source: "dbsm"`: lê o GeoPackage de Portugal por HTTP através da R-tree (testado ao vivo: Lisboa, 2,9 km², 2861 edifícios, 100 % com altura, 20 a 26 s)
- [x] **T2.2** Tipologia morfológica por regras (`morphology_typology.py`; limiares em `docs/data_sources.md` 5d; campo `typology` da resposta e página Urban Morphology), sobre as métricas já calculadas. O UMCC foi descartado: é um conjunto de imagens para treino de modelos (23 cidades), sem classes; o Urban Taxonomy (ODbL) não cobre Portugal
- [x] **T2.3** Catálogo de materiais + `GET /materials/suggest` (24 materiais com GWP A1-A3 do ÖKOBAUDAT, licença sem restrições segundo o site; sem custos por omissão, o utilizador indica os seus; sem durabilidade; ver `docs/data_sources.md` 5e). Falta: página no frontend e dashboard (T2.7)
- [x] **T2.4** Quantidades IFC: `POST /bim/quantities` com IfcOpenShell (LGPL-3.0-or-later); LivingBIM e IFC-Bench **não** usados como fonte (ver `docs/data_sources.md` 5f). Falta: página no frontend e ligação das quantidades ao catálogo de materiais (carbono incorporado)
- [-] **T2.5** (proposta: não usar The Well; módulo leve de ações/térmica por Eurocódigos, a validar com os Anexos Nacionais) Fonte para simulações físicas/térmicas: avaliar alternativas (The Well está fora do âmbito, ver `docs/data_sources.md`); só implementar `POST /physics/simulate` se houver dados relevantes
- [x] **T2.6** Vista 3D (PyDeck, blocos LoD1 extrudidos, 3 modos de cor, exportação GeoJSON) e comparação com a faixa envolvente (`POST /morphology/context`, 100–1500 m; não é a média oficial da região). LiDAR/CITYLID/Glasgow adiados; modelo realista (Cesium/glTF) como evolução futura
- [x] **T2.7** Frontend de materiais (`pages/materials.py`: ranking por carbono A1-A3, custos do utilizador, CSV) e de IFC (`pages/bim.py`: upload, quantidades, CSV, carbono incorporado A1-A3 com atribuição manual material IFC → catálogo). Morfologia 3D na T2.6 (PR #38)
- [x] **T2.8** Teste de carga (`scripts/load_test.py`): local, 1518 pedidos, 0 erros, p95 ≤ 27 ms; staging (Render free, 0,1 CPU), 896 pedidos, 0 % erros, ~14 pedidos/s, p95 3,5–4,9 s, acima do limite de 3 s por falta de CPU (aceite pelo utilizador para o v1.0.0). Documentação OpenAPI, guia de utilizador e release v1.0.0 (`CHANGELOG.md`)

## Fase 3 — v1.1
- [ ] **T3.1** Pipeline de *geographic fine-tuning* (região piloto: Lisboa) com dados regionais reais do utilizador (sem fonte pública) + gestão de checkpoints; condicionada à disponibilidade desses dados
- [ ] **T3.2** Upload de dados do utilizador para *fine-tuning*
- [x] **Projetos** (passo 9 de 2026-12-15): `/projects` e `/projects/{id}/areas` sobre as tabelas `projects` e `analysis_areas` da T0.4, com o JWT do utilizador (a RLS decide o acesso), soft delete e paginação; página Projects guarda a área selecionada e volta a usá-la noutra sessão. Sem migração nova
- [x] **T3.3** API REST pública: limite de pedidos por utilizador (#55); chaves de API (`/api-keys`, cabeçalho `X-API-Key`, só o SHA-256 guardado, revogação; migração `20261215120000_create_api_keys.sql` **por aplicar no Supabase**: `supabase db push`); SDK Python `cityplanner-sdk` em `sdk/` (httpx, novas tentativas em 429/5xx com `Retry-After`, testado contra a própria API). Falta publicar o SDK no PyPI
- [x] **T3.4** Exportação para QGIS/ArcGIS: `POST /export/{geojson|gpkg|shp}` (GeoPandas + pyogrio), separador «Export (GIS)» na Morfologia e exportação da área na página Geo
- [x] **T3.5** Interface em PT-PT e EN (`frontend/components/i18n.py`, textos em `frontend/locales/*.json`, língua do navegador na primeira visita e escolha na barra lateral). Todas as páginas e mensagens do frontend traduzidas. O relatório PDF segue a língua escolhida (campo `language` de `POST /reports/structural`). Ficam em inglês as notas que vêm do backend e das fontes de dados.

## Fase 4 — v2.0
- [ ] **T4.1** Expansão UE (DBSM) e adaptação por país
- [ ] **T4.2** Fontes opcionais: STEEL-3dPointClouds, Bridge Datasets, EarthworkSat-7K, LUPAN, BuildingWorld, SUM4Re

**Estado (2026-12-15):** CI (`checks`) verde, 664 testes, cobertura 94 %. Versão 1.1.0. Pendentes: T0.5b (Angola), T0.6 (contas Sentry), T3.1/T3.2 (dados do utilizador), T4.1/T4.2; migração `api_keys` por aplicar no Supabase; SDK por publicar no PyPI.

**Cadeia de dependências:** T0.1→T0.2→T0.3→T0.4→T0.5→T0.6 → T1.1→…→T1.13 → T2.1→…→T2.8 → T3.1→…→T3.5 → T4.1→T4.2
