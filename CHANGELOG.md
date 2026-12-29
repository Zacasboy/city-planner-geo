# Changelog

Todas as alterações relevantes deste projeto ficam registadas aqui.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-PT/1.1.0/) e as versões seguem o
[Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Adicionado
- **Sentry no frontend:** com `SENTRY_DSN` nos Secrets do Streamlit, os erros das páginas vão
  para o Sentry (etiqueta `component=frontend`, sem dados pessoais) e continuam a aparecer no ecrã.
  A versão do frontend está em `APP_VERSION` em `frontend/app.py`; atualizar em cada release.
  Cada arranque da app envia a mensagem informativa "Frontend started", que confirma o DSN.
- **Ecologia:** `POST /ecology/land-cover` mede a cobertura do solo (árvores, matos, culturas,
  construído, água, ...) de uma área até 100 km² em qualquer país, com o ESA WorldCover 2021
  (10 m, CC BY 4.0). Lê só os blocos da área por HTTP e guarda em cache 24 h. É contexto, não
  informação oficial. No SDK: `land_cover(geojson)`. Dependência nova: `rasterio`.
- **Página Ecology:** secção de cobertura do solo da área escolhida, em qualquer país, com a
  percentagem e os hectares de cada classe (usa `POST /ecology/land-cover`).
- **Relatório PDF:** secção opcional de cobertura do solo, em qualquer país, em PT-PT e EN (campo
  `land_cover` de `POST /reports/structural` e caixa na página Reports).
- **Estrutural (T4.2):** `POST /structural/reuse` faz a triagem de um perfil IPE, HEA ou HEB usado:
  compara a flecha inicial e a esquadria dos banzos com as tolerâncias e assinala as condições que
  excluem a reutilização (deformação plástica, fogo, fadiga, corrosão). Não estima a capacidade
  resistente. No SDK: `check_steel_reuse(...)`.
- **Página Structural:** secção de triagem de perfis usados, com as medições opcionais, o
  historial (sim, não ou por indicar) e o resultado de cada verificação.
- **SDK:** publicação de `cityplanner-sdk` no PyPI preparada (tag `sdk-v<versão>`, Trusted
  Publishing; passos em `docs/deploy.md`).

- **Dados regionais (T3.2):** `/regional-data` e página Regional data para carregar alturas de
  edifícios medidas pelo utilizador (CSV com `longitude`, `latitude`, `height_m`). Ficam no bucket
  privado `datasets`, na pasta do utilizador, só com essas três colunas. Sem migrações. No SDK:
  `upload_heights(...)` e `list_regional_data()`.
- **Calibração regional (T3.1):** `/calibrations` adapta as alturas estimadas do GlobalBuildingAtlas
  a uma região com as medições do utilizador (correção linear, erro por validação cruzada em blocos
  de terreno). Só é guardada se reduzir o erro. Usa-se com `calibration_region` em
  `/morphology/analyze` e `/morphology/context`, ou nas páginas Regional data e Urban Morphology.

### Corrigido
- **Sentry no frontend:** a etiqueta `component=frontend` passa a ir em todos os eventos, e não só nos
  da primeira sessão depois do arranque.
- **Floresta:** fora de Portugal continental, `POST /forest/overlap` deixa de consultar a DGT e
  indica `outside_coverage`; a página explica que não há resultado, em vez de mostrar 0 %.

## [1.2.0] - 2026-12-19

Edifícios do DBSM nos 27 países da UE, OpenBuildingMap em qualquer país, novo aspeto da
interface e Sentry sem falsos alertas.

### Antes de atualizar
- Sem migrações novas. Confirmar que `RATE_LIMIT_ENABLED=false` não ficou no Render depois do
  teste de carga.

### Adicionado
- **Morfologia (T4.1):** `data_source: "dbsm"` passa a cobrir os 27 países da UE. O país vem da
  localização da área (fronteiras simplificadas do Natural Earth, domínio público) e lê-se o
  GeoPackage desse país na JRC (37 MB a 49 GB, mesmo esquema em todos); uma área a menos de ~2 km
  de uma fronteira lê também o país vizinho. Métricas em EPSG:3763 em Portugal continental e em
  EPSG:3035 (áreas iguais) no resto da UE, incluindo Açores e Madeira. `details` indica
  `dbsm_countries` e `metric_crs`; fora da UE a resposta é 400. Mantém-se o limite de 5 km² e a
  cache de 24 h. Na página Morphology, a fonte "DBSM (UE-27)" pode ser escolhida (#75).
- **Morfologia:** a fonte `auto` (OpenBuildingMap + GlobalBuildingAtlas) passa a funcionar em
  qualquer país: fora de Portugal continental as métricas são calculadas no fuso UTM da área
  (`details.metric_crs`). Testado ao vivo em Luanda (2246 edifícios, 3,6 s) e São Paulo.

### Alterado
- Novo aspeto da interface: tema escuro (`.streamlit/config.toml`), tipografia Inter, um só
  destaque violeta e rótulos em âmbar. O login e a Home passam a ter um título grande; a Home
  tem uma ilustração de edifícios gerada em SVG e secções com atalhos para cada página.
- Erros HTTP 4xx passam a ser registados como aviso, não como erro, e deixam de chegar ao
  Sentry. `/` e `/health` aceitam `HEAD`, que as verificações do Render usam.
- Os `id` dos edifícios do DBSM passam a incluir o país (`dbsm:pt:123` em vez de `dbsm:123`),
  porque os identificadores só são únicos dentro de cada ficheiro.

## [1.1.0] - 2026-12-15

API pública (chaves de API, SDK, limite de pedidos), projetos, edifícios do DBSM, exportação
para SIG e interface e relatório em PT-PT e EN.

### Antes de atualizar
- Aplicar a migração `20261215120000_create_api_keys.sql` no Supabase (`supabase db push`);
  sem ela, `/api-keys` e o cabeçalho `X-API-Key` dão erro.
- O limite de pedidos fica ligado por omissão; para um teste de carga usar
  `RATE_LIMIT_ENABLED=false` e retirá-lo no fim.

### Adicionado
- **Morfologia (T2.1):** fonte DBSM R2025 da JRC em `POST /morphology/analyze` e
  `/morphology/context` com `data_source: "dbsm"`. Lê só a área pedida do GeoPackage de Portugal
  (2,9 GB) por HTTP, através da R-tree; todos os edifícios trazem altura e uso
  residencial/não residencial. Licença CC BY 4.0 + ODbL, sem restrição de uso comercial.
- **Relatórios:** `GET /reports` lista os relatórios guardados de sessões anteriores (#50).
- **Relatórios:** cabeçalho `Idempotency-Key` em `POST /reports/structural`; repetir o pedido
  depois de um timeout já não cria um PDF duplicado (#51).
- **Estrutural:** catálogo de perfis IPE 80–600, HEA 100–500 e HEB 100–500 (T1.6c). A viga aceita
  `profile` (ex.: `"IPE 300"`), `GET /structural/profiles` lista o catálogo e a página Structural
  tem a escolha do perfil. Área, inércia e área de corte calculadas a partir das dimensões da
  EN 10365, com erro < 1 % face aos valores tabelados (#52).
- **Geo:** `POST /geo/area` valida a área desenhada e devolve a área (m²), o perímetro, o
  centroide e se está em Portugal continental. A página Geo deixa de ser simulada e a área
  aceite passa para as páginas Ecology, Forest e Morphology (#53).
- **Exportação para SIG (T3.4):** `POST /export/{geojson|gpkg|shp}` converte camadas GeoJSON em
  GeoPackage, Shapefile (ZIP) ou GeoJSON para QGIS e ArcGIS. A página Urban Morphology tem o
  separador «Export (GIS)» (área e pegadas com alturas) e a página Geo exporta a área. Novas
  dependências `geopandas` e `pyogrio`, previstas na arquitetura.
- **Relatório PDF (PRD F7):** secções opcionais de morfologia urbana (métricas, tipo morfológico e
  fonte) e de materiais (carbono A1-A3, custos do utilizador e fonte ÖKOBAUDAT), vindas do último
  resultado das páginas Urban Morphology e Materials. O template passou para
  `backend/app/templates/structural_report.html`.
- **Projetos:** `GET/POST /projects`, `PATCH/DELETE /projects/{id}` e
  `GET/POST /projects/{id}/areas`, `DELETE /projects/{id}/areas/{area_id}`, sobre as tabelas
  `projects` e `analysis_areas` já existentes (sem migração nova). Os pedidos ao Supabase levam o
  JWT do utilizador, por isso a RLS decide o acesso; apagar é soft delete. Nova página Projects
  para guardar a área selecionada e voltar a usá-la noutra sessão.
- **Chaves de API (T3.3):** `GET/POST /api-keys` e `DELETE /api-keys/{id}`, e autenticação
  alternativa pelo cabeçalho `X-API-Key`. Só o SHA-256 da chave fica guardado; a chave aparece
  uma vez. Até 10 chaves ativas por utilizador. Projetos e gestão de chaves continuam a exigir a
  sessão. Nova página API keys. Migração `20261215120000_create_api_keys.sql` (com testes pgTAP)
  por aplicar no Supabase.
- **SDK Python (T3.3):** pacote `cityplanner-sdk` em `sdk/` (só depende do `httpx`), com
  métodos para viga, perfis, área, espécies, floresta, morfologia, materiais, exportação,
  relatórios e projetos; erros como `CityPlannerError` e novas tentativas em 429/502/503/504.
- **Interface em PT-PT e EN (T3.5, parte 1):** escolha da língua na barra lateral e deteção
  da língua do navegador. Traduzidos a navegação, a barra lateral, o aviso, Home, Login, Sign up,
  Área de análise, Projetos, Chaves de API, o mapa e a exportação SIG.
- **Interface em PT-PT e EN (T3.5, parte 2):** painéis ecológico e florestal e página de morfologia urbana
  (métricas, vista 3D, comparação com a envolvente), Materiais, Quantidades IFC, Análise
  estrutural, Orquestração e Relatórios traduzidos, assim como as mensagens de erro do
  cliente do backend, a validação do polígono e o login. Toda a interface fica em PT-PT e EN.
- **Relatório PDF em PT-PT ou EN:** campo `language` (`en` por omissão) em
  `POST /reports/structural`; a página Reports envia a língua da interface.

### Alterado
- **Desempenho:** a análise da viga, o cálculo das métricas de morfologia, a geração do PDF e as
  chamadas ao Storage correm numa thread (`asyncio.to_thread`) em vez de bloquearem o event loop;
  um pedido lento deixa de atrasar os outros pedidos do mesmo processo (#54).

### Corrigido
- Um erro levantado num validador de um modelo (por exemplo um perfil desconhecido em
  `POST /structural/beam`) dava 500 em vez de 422, porque o `ValueError` não era serializável. O
  log dos erros de validação deixa de incluir os valores enviados.

### Segurança
- **Limite de pedidos por utilizador:** 120/min em todas as rotas autenticadas e mais 20/min e
  300/dia nas que chamam serviços externos ou fazem cálculos longos (GBIF, floresta, morfologia,
  BIM, criar PDF). Acima do limite a API responde 429 com `Retry-After`. Configurável com
  `RATE_LIMIT_*`; nova dependência `limits` (ver D43).

## [1.0.0] - 2026-12-14

Primeira versão para utilizadores: análise preliminar de um lote em Portugal continental.

### Adicionado
- **Autenticação** com Supabase Auth (JWT validado por JWKS); todas as rotas, exceto `/health`
  e `/`, exigem sessão (#13, #14, #26).
- **Base de dados** Supabase com PostGIS: `projects` e `analysis_areas` com RLS, índice GIST,
  soft delete e buckets privados por utilizador (#4).
- **Geo:** validação de polígonos e conversão WGS84 ↔ PT-TM06 (EPSG:3763).
- **Ecologia:** espécies na área a partir do GBIF, só com licenças CC0 e CC BY 4.0, cache de 24 h
  e notas por região (#16, #34).
- **Floresta:** sobreposição com o regime florestal da DGT (#29).
- **Estrutural:** vigas por elementos finitos (PyNite), Timoshenko ou Euler-Bernoulli, validadas
  contra soluções fechadas e comparadas com o TimoDS (#20, #21, #22, #25).
- **Relatórios PDF** (WeasyPrint) com contexto ecológico e aviso legal, guardados no Storage
  (#30, #31).
- **Morfologia urbana:** edifícios reais do OpenBuildingMap, alturas em falta pelo
  GlobalBuildingAtlas, métricas, tipologia por regras, vista 3D LoD1 em PyDeck, exportação
  GeoJSON e comparação com a faixa envolvente (#32, #33, #35, #36, #38, #43).
- **Materiais:** catálogo de 24 materiais com carbono A1-A3 do ÖKOBAUDAT e
  `GET /materials/suggest` (#37).
- **IFC:** levantamento de quantidades com IfcOpenShell (`POST /bim/quantities`) e página com
  carbono incorporado por associação manual de materiais (#41).
- **Teste de carga** `scripts/load_test.py` para 50 utilizadores (#42).
- **Documentação:** OpenAPI com exemplos e erros, `docs/openapi.json` (#44), e guia de
  utilizador (#45).
- **Operação:** CI no GitHub Actions, Sentry, Dockerfile e blueprint do Render (#3, #19);
  script de smoke test do staging (#24).
- Auditoria de fontes de dados de Portugal e Angola (#8, #9, #10, #40).

### Corrigido
- Área da morfologia calculada em m² no EPSG:3763 (#15).
- Navegação após o registo (#18).
- `analysis_areas` passa a recusar geometrias vazias (#39).
- `IfcBuildingElementProxy` fora do total por omissão.

### Limitações conhecidas
- O GlobalBuildingAtlas (alturas) só permite uso não comercial.
- A licença do regime florestal da DGT ainda não está confirmada.
- Capacidade no plano gratuito do Render (0,1 CPU): teste de carga de 2026-12-15 com 50 utilizadores
  e 60 s, 896 pedidos, 0 % de erros, ~14 pedidos/s e p95 de 3,5 a 4,9 s (acima do limite de 3 s).
  O limite é a CPU do plano; localmente o p95 é de 27 ms.
- Simulações físicas (T2.5) e LiDAR ficaram fora desta versão.

[Unreleased]: https://github.com/Zacasboy/city-planner-geo/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/Zacasboy/city-planner-geo/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/Zacasboy/city-planner-geo/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Zacasboy/city-planner-geo/releases/tag/v1.0.0
