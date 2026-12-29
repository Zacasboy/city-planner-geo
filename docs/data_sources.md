# Auditoria de fontes de dados (T0.5)

**Data:** 2026-10-06 | **Âmbito:** fontes do MVP (GBIF, serviço florestal, TimoDS, The Well)
**Método:** consulta a documentação oficial e a registos públicos. Os endpoints **não** foram
testados a partir do ambiente de desenvolvimento (sem acesso de rede a esses domínios): os testes
ao vivo estão na secção 6 e devem ser corridos na máquina do utilizador.
**Estrutura:** Parte I (secções 1–8) = Portugal. Parte II (secções 9–16) = Angola, segundo território-alvo.
**Legenda:** ✅ confirmado em fonte oficial · ⚠️ confirmado só em fonte de terceiros · ❓ não confirmado

## 1. Resumo

| Fonte | Acesso | Licença | Estado para o MVP |
|-------|--------|---------|-------------------|
| GBIF occurrence API | REST, sem autenticação (pesquisa) | Por registo (CC0, CC BY, CC BY-NC ou sem licença); só CC0 e CC BY aceites | ✅ Pronta |
| Regime florestal (DGT) | ArcGIS REST FeatureServer | ❓ não confirmada | ⚠️ Pronta tecnicamente (camada 1562, 209 polígonos); licença e PROF por confirmar |
| TimoDS | Download Zenodo (2 CSV) | CC BY 4.0 | ✅ Pronta, com ressalvas de uso (secção 4) |
| The Well | Streaming Hugging Face (`the_well`) | CC BY 4.0 num dataset verificado; os restantes ❓ | ❌ **Fora do MVP** (P2 aprovada; secção 5) |

## 2. GBIF

- **Base:** `https://api.gbif.org/v1/` ✅. Pesquisa de ocorrências: `/occurrence/search` ✅.
- **Filtro espacial:** parâmetro `geometry` em WKT (POINT, LINESTRING, POLYGON, MULTIPOLYGON) ⚠️.
  Enviar sempre polígonos com anel **anti-horário** (`shapely.geometry.polygon.orient(p, 1.0)`):
  a documentação do cliente rgbif, a propósito dos *downloads*, refere que WKT em sentido horário pode devolver zero resultados.
- **Paginação:** `limit` máximo **300** por pedido; `offset` máximo **100 000** (acima devolve HTTP 400) ⚠️.
  Para áreas ≤ 1 km² é improvável atingir o teto; se acontecer, dividir por ano ou dataset.
- **Autenticação:** a pesquisa não exige; os *downloads* exigem conta GBIF (HTTP Basic) ✅.
- **Limites de taxa:** não há valor fixo. A GBIF avisa que pedidos rápidos podem receber **HTTP 429** e que
  o limite varia com a carga ✅. Recomenda definir `User-Agent` com URL ou email e usar o *download*
  se um script demorar mais de 15 min ✅.
  > Correção: o valor "100 pedidos/minuto" que circulou no rascunho inicial é do iNaturalist, não do GBIF.
- **Licença:** definida **por registo/dataset**; existe o endpoint `/enumeration/license` ✅ e o
  filtro `license` (ex.: `license=CC0_1_0`) ⚠️. Uso comercial ou em relatórios entregues a clientes:
  aceitar só `CC0_1_0` e `CC_BY_4_0` (lista de permitidos, ver abaixo); citar sempre o dataset. Termos: gbif.org/terms ⚠️.
- **Consulta base recomendada:**
  `occurrence/search?geometry=<WKT>&hasCoordinate=true&hasGeospatialIssue=false&license=CC0_1_0&license=CC_BY_4_0&limit=300`

### Testes ao vivo (2026-10-06)

- Polígono de cerca de 3,8 km² em Lisboa: **19 965** ocorrências com coordenadas; **17 146** com licença CC0 ou CC BY (86%);
  **2 819** (14%) ficam de fora com o filtro. O filtro `license=CC0_1_0&license=CC_BY_4_0` funciona ✅.
- `/enumeration/license` devolve **5 valores**: CC0, CC BY 4.0, CC BY-NC 4.0, `UNSPECIFIED` e `UNSUPPORTED` ✅.
  Excluir só o CC BY-NC deixaria passar registos sem licença clara, por isso a regra é uma **lista de permitidos** (CC0 e CC BY 4.0).
- **Facetas:** `facet=speciesKey&facetLimit=3&limit=0` devolve as espécies mais registadas **num só pedido** ✅ (neste teste, sem filtro de
  licença: 1442, 1409 e 1142 ocorrências). Os nomes vêm como chaves numéricas; a resolução em nomes científicos (`/species/{key}`) não foi testada ❓.
- Paginar 19 965 registos seriam cerca de 67 pedidos de 300. Para o relatório ecológico usar **facetas** (lista de espécies com contagens)
  e paginar só se for preciso mostrar registos individuais.
- As contagens são de **ocorrências registadas**: refletem esforço de observação (o primeiro registo devolvido é de ciência cidadã), não abundância.
  Os relatórios não devem apresentá-las como população.

## 3. Regime florestal (substitui "OGC API InterGeoPT" no PRD)

**Achado:** o serviço OGC API Features da DGT encontrado
(`infogeo.dgterritorio.gov.pt/arcgis/rest/services/ptp_oigp/OGCFeatureServer`) ✅ expõe **uma única
coleção (id `0`)** de conteúdo desconhecido ❓, sem indício de ser o regime florestal.

O regime florestal existe noutro serviço, **ArcGIS REST FeatureServer** (não OGC API):

- **Serviço:** `https://infogeo.dgterritorio.gov.pt/arcgis/rest/services/Hosted/Regime_florestal/FeatureServer` ✅
- **Camada:** "Regime florestal", polígonos; a listagem mostra o id **1562** ❓ (confirmar; camadas alojadas costumam ter id 0).
- **Campos vistos:** `codigo` (campo de apresentação) e `regime` (texto, 254) ✅. Lista completa ❓.
- **Capacidades:** formatos JSON/GeoJSON/PBF, paginação, consultas avançadas, **`MaxRecordCount` 2000** ✅.
- **Sistema de coordenadas nativo:** 3857 ✅. Pedir `inSR=4326&outSR=4326` (Rules R1).
- **Licença:** o campo *Copyright Text* está vazio ❓. **Confirmar nos metadados** (dados.gov.pt / SNIG) antes de redistribuir.
- **PROF e corredores ecológicos** (previstos na F2 do PRD): **não localizei** serviço equivalente ❓. Os serviços do ICNF
  (`sigservices.icnf.pt/server/rest/services/...`) existem ✅, mas não verifiquei que camadas expõem.
- **Consulta base:** `.../FeatureServer/<id>/query?where=1=1&geometry=<polígono>&geometryType=esriGeometryPolygon&inSR=4326&spatialRel=esriSpatialRelIntersects&outFields=codigo,regime&outSR=4326&f=geojson`

### Testes ao vivo (2026-10-06)

- **Camada confirmada:** id **1562** ✅, 14 campos: `fid`, `codigo`, `id_maper`, `id_rf`, `nome`, `tipologia`, `regime`, `proprieda`, `ent_ges`, `reg_flo`,
  `ges_icnf`, `area_ha`, `SHAPE__Length`, `SHAPE__Area` ✅. Exportação em geojson, shapefile, csv, filegdb e sqlite ✅.
- **Tamanho:** apenas **209 polígonos** no total ✅ (extent compatível com Portugal continental). Uma caixa de teste no Pinhal de Leiria
  (-8,98 a -8,90; 39,70 a 39,80) interseta **2** ✅. Se os 209 são a cobertura completa do regime florestal ❓ (comparar com o ICNF).
- **Licença:** `copyrightText` e `description` vazios na camada e no serviço ✅; a pesquisa em dados.gov.pt não encontrou a ficha desta camada.
  **Continua por confirmar** ❓: perguntar ao ICNF/DGT ou localizar o item no portal da DGT (id do item `455721f00bdc4253afe02f572d8d14e2`).
- **Recomendação (a decidir na T1.5):** como são 209 polígonos (abaixo do limite de 2000 por pedido), descarregar a camada inteira num pedido e
  guardá-la em PostGIS com atualização periódica, em vez de consultar o serviço da DGT em cada análise. Reduz a dependência externa (R1) e a latência.
- **Coleção `0` da OGC API da DGT:** é o conjunto `PTP_AIGP`, área de intervenção das 62 OIGP aprovadas (ligações a plantas e a candidaturas do
  Fundo Ambiental) ✅. Não é regime florestal: **confirma P1**. A resposta não expande a sigla OIGP.

## 4. TimoDS

- **Registo:** Zenodo, DOI `10.5281/zenodo.19324945`, versão 1.0 (30-03-2026), **CC BY 4.0** ✅ (via repositório da Universidade de Granada).
- **Conteúdo:** 60 000 vigas de aço Timoshenko, perfis europeus IPE/HEA/HEB, comprimento e **12 rigidezes de apoio elástico**; 6 casos de carga unitários por viga ✅.
- **Saídas:** 21 posições ao longo da viga, **253 grandezas** por instância ✅. Ficheiros: `input_data_TimoDS.csv` e `beam_results_TimoDS.csv` ✅.
- **Geração:** Latin Hypercube com semente fixa, Grasshopper + **Karamba3D** ✅.
- **Ressalvas para o projeto:**
  1. É um conjunto **sintético**: valida o nosso motor contra *outro software de elementos finitos*, não contra ensaios reais.
  2. Só tem cargas **unitárias**: cargas reais exigem sobreposição; o objetivo O3 (< 5%) mede concordância com este *benchmark*.
  3. Apoios elásticos gerais: apoios simples ou encastrados do PyNite têm de ser mapeados para rigidezes (livre ↔ quase encastrado).
  4. A descrição do registo ainda mostra um marcador (`yourusername`), mas os metadados apontam para um repositório real, https://github.com/YDERRAZI/TimoDS_pipeline ✅ (não consultado a partir do ambiente de desenvolvimento).
  5. Convenções deduzidas dos dados (unidades kN e m; `Lcase` 1 a 6 = Fx, Fy, Fz, Mx, My, Mz unitários em `a·L`; molas `k_*`/`c_*` nos extremos A e B; vigas de Timoshenko): ver `backend/app/services/timods_benchmark.py`.
  6. Não substitui a verificação normativa (Eurocódigos).

## 5. The Well

- **Conteúdo:** 15 TB, **16 datasets**, de 6,9 GB a 5,1 TB cada ⚠️. Domínios: sistemas biológicos, dinâmica de fluidos, dispersão acústica,
  magnetohidrodinâmica astrofísica ⚠️. A listagem inclui, por exemplo, `active_matter`, `shear_flow`, `rayleigh_benard`, `acoustic_scattering_*`.
- **Acesso:** pacote PyPI `the_well` (Python ≥ 3.10), `hf://datasets/polymathic-ai/`, CLI `the-well-download`; checkpoints (ex.: `polymathic-ai/FNO-active_matter`) ⚠️.
- **Licença:** `cc-by-4.0` no dataset `MHD_64` ✅; os outros 15 ❓ (verificar um a um).
- **Achado principal:** pelo resumo do artigo e pela lista de datasets, nenhum é de **física de edifícios, microclima urbano ou geografia**:
  são *benchmarks* genéricos de PDE (o mais próximo de térmica é `rayleigh_benard`, convecção genérica sem relação com edifícios).
  Consequências:
  1. A F4 ("simulações térmicas/fluidos" por The Well) **não tem dados de entrada relevantes** para uma construção num local.
  2. A F6 ("*fine-tuning* geográfico a partir do The Well") **não tem base geográfica**: não há dimensão regional nos dados.
  3. O valor real é **metodológico**: arquiteturas (FNO, U-Net) e *checkpoints* pré-treinados para *surrogates* de PDE.
- **Custo/risco:** *download* completo inviável; *streaming* tem latência e depende da Hugging Face; exige PyTorch (dependência pesada).

## 5b. OpenBuildingMap (T2.1)

**Estado:** ✅ testado ao vivo em 2026-11-02 (`scripts/check_obm.py`): quarteirão de Lisboa (~1 km²), tile `033110` encontrado, **2065 edifícios em 11,8 s**, sem tiles em falta; só **19 %** com altura (muito abaixo dos 75 % globais). O esquema e a projeção das secções abaixo vêm da documentação do autor e de terceiros.

- **O que é:** 2,69 mil milhões de pegadas (OSM de 2024-07-01, Google Open Buildings, Microsoft ML Footprints) com altura, ocupação e área útil; artigo em Scientific Data (DOI 10.1038/s41597-025-06132-z); dados em GFZ (DOI 10.5880/GFZ.LKUT.2025.002) ✅.
- **Licença:** ODbL v1.0 ✅ (descrição dos dados do GFZ). Obriga a citar a fonte e a partilhar bases derivadas nas mesmas condições; os relatórios citam "OpenBuildingMap (Oostwegel et al., 2025), ODbL v1.0".
- **Acesso:** não há API. Ficheiros `building.<quadkey>.parquet` por tile de nível 6, em `s3://us-west-2.opendata.source.coop/tge-labs/openbuildingmap/` (acesso anónimo), ordenados por curva de Hilbert; ~194 GB no total ⚠️ (blogue de terceiros). A leitura filtra pela coluna `bbox` e só lê os row groups necessários (testado com Parquet sintético).
- **Tiles de Portugal continental:** `031332` e `033110` (Lisboa em `033110`).
- **Esquema:** `id`, `geometry` (WKB), `bbox{xmin,ymin,xmax,ymax}`, `height` (texto), `occupancy`, `source`, `floorspace`, `quadkey`, ... ⚠️. A projeção do Parquet não está confirmada (o GPKG original é EPSG:3857): o código deteta-a pelas estatísticas da `bbox` e aceita as duas.
- **Alturas:** ~25 % dos edifícios não têm. Formatos `H:n` (pisos), `HAPP:n`, `HBET:a,b` (intervalo), `HHT:m` (metros), combináveis com `+`. Pisos a 3 m. As métricas de altura usam só edifícios com altura; o `floor_area_ratio` é um **limite inferior** (sem altura conta 1 piso).
- **Ocupação:** ~60 % `UNK`; só `RES`, `COM` e `IND` entram nas percentagens por tipo.
- **Limites:** áreas até 5 km² (400 acima), cache de 24 h, timeout de 30 s (504); falha de leitura → 503.

## 5c. GlobalBuildingAtlas — alturas estimadas (T2.1)

**Estado:** ✅ testado ao vivo em 2026-11-09 (`scripts/check_gba.py`): quarteirão de Lisboa, tile `w010_n40_w005_n35` encontrado, **1080 de 2065 edifícios (52 %) ganharam altura estimada** (OBM tinha 19 %; ficam 587, 28 %, sem altura), em **14,4 s** (OBM + GBA em paralelo). O esquema real confirma `geometry` (binário), `height`, `bbox`, `id`, `var`, `region`, `source`.

- **O que é:** 2,75 mil milhões de pegadas com altura LoD1 (Zhu et al., TUM, 2025; ESSD 17, 6647). Alturas **estimadas por deep learning** a partir de imagens de satélite (completude > 97 %, RMSE global ≈ 5,5 m); não são medições.
- **Licença:** **CC BY-NC 4.0 — uso não comercial** (README do repositório original). O projeto é não comercial (decisão do utilizador, 2026-11-09), por isso a fonte é usada; se isso mudar, desligar esta fonte. A conversão em Parquet diz CC BY 4.0 (walkthru.earth), mas não substitui a licença dos dados originais. Os resultados com alturas GBA citam a fonte e a licença.
- **Acesso:** `s3://us-west-2.opendata.source.coop/tge-labs/globalbuildingatlas-lod1/<oeste>_<norte>_<este>_<sul>.parquet`, tiles de 5°×5° (Lisboa: `w010_n40_w005_n35`; Portugal continental: esse e `w010_n45_w005_n40`), ~0,2 GB cada, ordenados por curva de Hilbert, row groups de 15 000 linhas; a leitura filtra pela `bbox`.
- **Esquema:** `geometry`, `height` (metros; -999 = sem dados), `bbox{xmin,ymin,xmax,ymax}`, `id`, `region`, `source`, `var` (incerteza) ✅. WGS84 (o código recusa tiles em metros).
- **Como entra:** só nos edifícios do OpenBuildingMap **sem altura**: recebem a altura do polígono GBA que contém o seu centroide (prioridade entre todos os tiles) ou, sem ele, a do polígono de maior sobreposição com uma pegada aproximada (quadrado de igual área centrado no centroide), se a sobreposição for ≥ 30 % da pegada; pisos = altura / 3 m (mínimo 1). As alturas do OBM nunca são substituídas. Cada edifício leva `height_source` (`obm` ou `gba_estimate`) e a resposta indica `buildings_with_estimated_height`, a licença e a atribuição.
- **Falhas:** se o GBA não puder ser lido, a análise continua só com o OBM e `gba_tiles_missing` indica `gba:unavailable`.
- **Limite:** timeout total de 60 s (OBM e GBA lidos em paralelo).

## 5g. DBSM R2025 — EU Digital Building Stock Model (T2.1)

**Estado:** ✅ testado ao vivo em 2026-12-15 a partir do ambiente cloud com `data.jrc.ec.europa.eu` e `jeodpp.jrc.ec.europa.eu` permitidos: Avenidas Novas, Lisboa (~2,9 km²), **2861 edifícios, 100 % com altura**, em 20 a 26 s (OBM + GBA na mesma área: 2928 edifícios, 95,7 % com altura, 3,5 s). Quarteirão da Baixa (~0,8 km²): 1685 edifícios em 4,8 s.

- **O que é:** pegadas de edifícios da UE-27 (EUBUCCO, OSM e Microsoft ML Footprints, por esta ordem de prioridade) com altura, área útil, época de construção, uso e potencial fotovoltaico (Martínez et al., JRC, 2025, DOI 10.2760/0629989).
- **Licença:** (c) União Europeia, **CC BY 4.0** (`copyright.txt`); o ficheiro inclui dados OSM/EUBUCCO sob **ODbL v1.0** (`licenseODbL.txt`). Permite uso comercial; as respostas citam as duas licenças.
- **Acesso:** um GeoPackage por país em `https://jeodpp.jrc.ec.europa.eu/ftp/public/JRC-OpenData/DBSM/DBSM_Europe_R2025/per-country/` (Portugal: `dbsm-portugal-R2025.gpkg`, 2,9 GB, 6 355 323 edifícios, EPSG:3035). Lido sem descarregar com GDAL `/vsicurl/` e pedidos HTTP `Range`. A base pode ser trocada com `DBSM_BASE_URL` (ex.: uma cópia no Supabase Storage).
- **Índice espacial:** a camada chama-se `dbsm-portugal-R2025`, mas a R-tree ficou com o nome antigo `rtree_dbsm-portugal-pvpotential-R2025_geom`. O GDAL não a encontra e um filtro `bbox` normal lê o ficheiro inteiro (> 5 min). O código consulta a R-tree diretamente em SQL.
- **Esquema (lido do ficheiro; mudou a 2025-11-24):** `unique_id`, `source` (`osm`, `eub`, `msb`), `area`, `height` (m), `shapefactor`, `epoch`, `use`, `floor_area_m2` (pegada × altura / 3), `eub_data`, `osm_data`, `msb_data`, `rooftop_pv_potential_MWh_per_y`, `pv_data`.
- **Uso:** `use` 1 = residencial, 2 = não residencial (confirmado com as etiquetas OSM da amostra: `apartments`/`house` em 1, `university`/`office`/`church` em 2). Não residencial conta como `other_or_unknown`, porque não distingue comércio de indústria.
- **Época:** `epoch` é uma classe de 1 a 5 cujos intervalos de anos não estão no servidor da JRC; o relatório técnico está num anfitrião bloqueado. **Não é usada** até confirmar a tabela.
- **Como entra:** `POST /morphology/analyze` e `/morphology/context` com `data_source: "dbsm"`. Pisos = altura / 3 m (mínimo 1). Mesmos limites do OBM: 5 km², cache de 24 h, 60 s (504), falha de leitura → 503. Só Portugal continental, porque as métricas usam EPSG:3763.
- **Velocidade:** cerca de 8 a 10 s por km² em zonas densas (latência de muitos pedidos pequenos; ler em paralelo não ajudou). Uma área de 5 km² em Lisboa pode chegar perto dos 60 s.

## 5h. ESA WorldCover 2021 — cobertura do solo global

**Estado:** ✅ lido ao vivo em 2026-12-24 em `POST /ecology/land-cover` (tempos e resultados abaixo).

- **O que é:** 11 classes a 10 m, versão 2021 v200; licença, exatidão e atribuição na secção 10.
- **Acesso:** COG de 3°×3° em `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/`, nome pelo canto sudoeste (`S09E012` = Luanda), EPSG:4326, 36 000 × 36 000 píxeis. Lido com `rasterio` por `Range`; a base pode ser trocada com `WORLDCOVER_BASE_URL`.
- **Sem dados:** o valor 0 e os tiles que não existem (HTTP 404, mar aberto) contam em `no_data_percentage`.
- **Limites:** 100 km² por pedido, cache de 24 h, 45 s (504); falha de leitura → 503.
- **Áreas:** percentagem de píxeis × área geodésica do polígono; um lote menor do que um píxel conta os píxeis que toca.
- **Vegetação** (`vegetation_percentage`): árvores, matos, prados, zonas húmidas, mangais e musgos; **não** inclui culturas.
- **Testes ao vivo:** Luanda (4,9 km²) 96 % construído, 1,3 s; Berlim, Tiergarten (3,6 km²) 70 % árvores, 0,6 s; São Paulo, Ibirapuera (2,5 km²) 43 % árvores, 0,6 s; Lisboa, Monsanto (7,2 km²) 77 % árvores, 0,5 s; Nairobi (89 km²) 58 % construído, 1,2 s; Atlântico, 100 % sem dados.

## 5d. Tipologia morfológica por regras (T2.2)

Heurística própria, **não** uma classificação científica validada (o UMCC e o Urban Taxonomy não servem, ver D35). Usa as métricas já calculadas; a primeira regra que se cumprir decide o tipo, e a resposta inclui o motivo e o aviso.

| Ordem | Tipo | Regra |
|---|---|---|
| 1 | Large-footprint / industrial | ocupação ≥ 3 % e (pegada média ≥ 600 m² ou ≥ 30 % industriais) |
| 2 | High-rise blocks | média ≥ 7 pisos (só com alturas) |
| 3 | Compact urban fabric | ocupação ≥ 35 % |
| 4 | Medium-density mid-rise | ocupação ≥ 15 % e média ≥ 4 pisos (só com alturas) |
| 5 | Medium-density low-rise | ocupação ≥ 15 % |
| 6 | Low-density / suburban | ocupação ≥ 3 % |
| 7 | Sparse / rural | restante; "No buildings" se não houver edifícios |

- **Ocupação** = índice de implantação (área de pegadas / área desenhada), por isso parques, ruas e terreno vazio dentro do polígono baixam-na.
- **Alturas:** as regras de pisos só contam se ≥ 50 % dos edifícios tiverem altura (reais ou estimadas); senão são ignoradas e a resposta diz-o.
- **Limiares:** escolhidos à mão para áreas urbanas portuguesas, **por calibrar** com exemplos reais (Lisboa, periferia, zona rural).

## 5e. ÖKOBAUDAT — pegada de carbono dos materiais (T2.3)

**Estado:** ✅ catálogo gerado a partir do CSV oficial (versão 2024-II, descarregado pelo utilizador em 2026-11-10; 44 973 linhas). Rota `GET /materials/suggest` testada com testes automáticos; ainda não verificada em produção.

- **O que é:** base oficial alemã (BBSR/BMWSB) de ACV e EPD de produtos de construção, norma EN 15804+A2.
- **Licença:** a página de pesquisa diz *"The BMWSB provides the ÖKOBAUDAT data free of charge and without any restrictions"*. A página "Data Policy" a que as descargas ligam **não foi lida**: confirmar antes de qualquer uso comercial.
- **Descarga:** https://www.oekobaudat.de/en/service/downloads.html → CSV com ponto decimal (separador `;`, codificação cp1252). O site não é acessível a partir do ambiente do assistente; o ficheiro tem de ser descarregado à mão.
- **Como entra:** `scripts/build_materials_catalog.py <csv>` escolhe 24 datasets por UUID (aço de perfis, galvanizado e de armadura; betões C20/25 a C50/60 e com agregado reciclado; madeira lamelada e maciça; tijolos e blocos; 6 isolamentos; vidro duplo e triplo), lê só o módulo **A1-A3** e grava `backend/app/data/materials_oekobaudat.json`. Falha se um dataset não existir ou for ambíguo. Para atualizar: descarregar o novo CSV e voltar a correr o script.
- **Valores:** GWP-total, fóssil, biogénico e LULUC (A2) por unidade de referência (kg, m³ ou m²); o serviço converte para por kg/m³/m² com a massa volúmica do dataset. Única exceção: o aço usa 7850 kg/m³ (EN 1993-1-1, 3.2.6), porque os datasets de aço não a trazem.
- **Datasets:** genéricos alemães (DE) e médias de associações (bauforumstahl WEU, Baustahlgewebe DE); o `Gueltig bis` de cada um vai na resposta (vários genéricos acabam em 2026).
- **Cuidados:** (1) só produção (A1-A3), sem transporte, uso nem fim de vida; (2) dados alemães/europeus, a produção portuguesa pode diferir; (3) **madeira e outros materiais biogénicos têm GWP-total fortemente negativo** (carbono armazenado), por isso a ordenação usa por omissão o GWP **fóssil** e `carbon_metric=total` inclui o biogénico; (4) kg, m³ e m² não são unidades funcionais equivalentes, só comparar materiais com a mesma função.
- **Custos:** não existe fonte aberta de preços unitários em Portugal (INE e IMPIC só publicam índices). O catálogo não traz custos; o utilizador pode indicá-los (`cost=id:valor`) e ordenar por eles.
- **Durabilidade:** sem fonte, **não incluída**. As notas de exposição (`exposure=humid|coastal`) apenas remetem para as normas EN ISO 12944, EN 206 e EN 335.
- **Fontes avaliadas e rejeitadas:** ICE v5 (desde 30/06/2026 só uso educativo, sem integração em ferramentas/APIs); EC3 (API gratuita sem cache nem uso em produção); ECO Portal (API gratuita só com aprovação prévia).

## 5f. Quantidades IFC — IfcOpenShell (T2.4)

**Estado:** ✅ `POST /bim/quantities` (corpo = ficheiro `.ifc` STEP, máx. 25 MB; 413 se exceder, 422 se não for IFC legível). Testado com modelos gerados em código e com o `Building-Architecture.ifc` do buildingSMART (IFC2X3, 13 elementos): nos 7 elementos com volume declarado, o declarado e o da geometria coincidem (razão 1,000), o que valida a leitura e as unidades.

- **Biblioteca:** IfcOpenShell (`ifcopenshell` no PyPI), LGPL-3.0-or-later, wheels para Python 3.11/3.12. A LGPL permite usá-la como dependência sem tornar o resto do código copyleft; a imagem Docker (`python:3.12-slim`, glibc ≥ 2.31) serve para a wheel `manylinux_2_31`.
- **Método:** (1) lê as quantidades declaradas (`IfcElementQuantity`: `NetVolume`/`GrossVolume`, `NetArea`/`GrossArea`/`NetSideArea`/`GrossSideArea`, `Length`), convertidas com as unidades do modelo; (2) se o elemento não declara volume, calcula-o pela geometria (máx. 1500 elementos por pedido); (3) soma por classe IFC e por material. Cada classe indica quantos volumes são declarados, calculados ou ausentes.
- **Proxies:** os `IfcBuildingElementProxy` são listados mas ficam **fora do total** por omissão (`include_proxies=true` inclui-os), porque o modelo de teste usa a classe para volumes virtuais (`house - gross volume`, 143,6 m³, e marcadores de origem). Elementos agregados (o telhado, composto por lajes) não contam como "sem volume".
- **Limitação conhecida:** elementos cuja geometria o IfcOpenShell não consegue calcular (a chaminé desse modelo) ficam em "sem volume".
- **Cuidados:** a qualidade depende de como o modelo foi feito; área e comprimento só aparecem se declarados; elementos com vários materiais ficam sob um rótulo combinado, sem dividir o volume. Modelos grandes devem passar para o Celery (regra R9); por agora o limite de 25 MB e de 1500 geometrias protege o pedido.
- **IFC-Bench (HF):** dataset em CC BY 4.0, mas os modelos IFC mantêm a licença de origem e alguns são GPLv3 (sinalizados). É um benchmark de perguntas e respostas, não serve como fonte de dados do produto; só como ficheiros de teste com licença permissiva.
- **LivingBIM (Zenodo):** um único edifício académico, ficheiros de 0,9 a 3,6 GB; licença **não confirmada**. Não usado.

## 6. Testes ao vivo

Executados em 2026-10-06; resultados nas secções 2 e 3. Para repetir (compatível com zsh, sem comentários `#` na colagem;
trocar o email):

```bash
EMAIL="o-seu-email@exemplo.com"
POLY="POLYGON((-9.16%2038.70,-9.14%2038.70,-9.14%2038.72,-9.16%2038.72,-9.16%2038.70))"
BASE="https://infogeo.dgterritorio.gov.pt/arcgis/rest/services/Hosted/Regime_florestal/FeatureServer"

echo "--- GBIF: contagem com licencas permitidas ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?geometry=$POLY&hasCoordinate=true&license=CC0_1_0&license=CC_BY_4_0&limit=0" | head -c 300; echo

echo "--- GBIF: especies mais registadas (facetas) ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?geometry=$POLY&hasCoordinate=true&facet=speciesKey&facetLimit=3&limit=0" | head -c 600; echo

echo "--- Regime florestal: total de poligonos ---"
curl -s "$BASE/1562/query?where=1%3D1&returnCountOnly=true&f=json"; echo
```

## 5i. Fontes opcionais da T4.2 — avaliação (2026-12-24)

**Estado:** 📄 só avaliação documental, nada descarregado. Critério: licença compatível com uso comercial
(como DBSM, OBM e WorldCover), acesso programático e utilidade para construção em qualquer país.

| Fonte | O que é | Licença | Serve? |
|-------|---------|---------|--------|
| [STEEL-3dPointClouds](https://designsafe-ci.org/data/browser/public/designsafe.storage.published/PRJ-5743) (DOI 10.17603/ds2-1deq-4z12; artigo *Scientific Data*, 10.1038/s41597-025-05408-8) | ~323 mil amostras simuladas de pilares-viga de aço laminado deformados: nuvem de pontos, capacidade resistente residual, tensões e extensões | ODC Attribution (uso comercial permitido) | **Sim, com reservas.** Único com licença aberta e ligado ao motor estrutural: permitiria estimar a capacidade residual e a reutilização de perfis de aço a partir de uma digitalização. Exige treinar um modelo; tamanho e formato dos ficheiros por confirmar (a listagem pública aparece vazia) |
| [EarthworkSat-7K](https://huggingface.co/datasets/issai/EarthworkSat-7K) | ~7 400 movimentos de terras em obra, 14 cidades da Europa e Ásia, imagens Google Earth a 0,13 m, volumes de LiDAR para 505 casos; 8,9 GB | Anotações CC BY 4.0, modelos Apache 2.0, **imagens CC BY-NC-ND 4.0 (© Google)** | **Não.** As imagens são não comerciais e o modelo precisa de imagens de ~0,13 m, que a aplicação não tem (o Sentinel-2 é de 10 m) |
| [BuildingWorld](https://szusic.github.io/BuildingWorld) | ~5 milhões de edifícios LoD2 e LiDAR real/simulado, vários continentes, no Hugging Face | **CC BY-NC-SA 4.0** | **Não.** Não comercial; para pegadas e alturas já há OBM, GBA e DBSM com licenças abertas |
| Bridge Datasets (ex.: [dacl10k](https://arxiv.org/abs/2309.00460), danos em pontes) | Fotografias de inspeção com danos segmentados | Por confirmar dataset a dataset | **Fora de âmbito.** Inspeção de pontes por imagem, não planeamento de edifícios |
| LUPAN | — | — | **Não identificado.** Nenhuma pesquisa devolveu um dataset com este nome; falta a ligação de origem |
| SUM4Re | — | — | **Não identificado.** O mais próximo é o SUM (*Semantic Urban Meshes*, Helsínquia); falta a ligação de origem |

**Proposta (por aprovar):** integrar só o STEEL-3dPointClouds, como módulo opcional de reutilização de
aço no serviço estrutural, depois de confirmar o tamanho e o formato; cancelar EarthworkSat-7K e
BuildingWorld (licença não comercial) e Bridge Datasets (fora de âmbito); manter LUPAN e SUM4Re em
espera até haver a ligação de origem.

**Atualização (2026-12-25):** o STEEL-3dPointClouds é um único HDF5 de 4,96 TB, sem descarga parcial, e o
DesignSafe não aceita registos com email pessoal. Foi pedido aos autores um extrato com medidas escalares;
o modelo de capacidade residual espera por esses dados. Entretanto há a triagem da secção 5j.

## 5j. Reutilização de aço: limites da triagem (2026-12-25)

⚠️ **Limites lidos em fontes públicas secundárias, não nas normas oficiais (pagas). Confirmar na EN 1090-2,
na EN 10034 e no SCI P427 antes de usar em projeto.**

| Verificação | Limite usado | Origem |
|-------------|--------------|--------|
| Flecha inicial, nos dois eixos | L/1000 | EN 1090-2. As fontes divergem: L/750 na edição de 2008; L/1000 na Tabela B.6 de 2018, segundo a [BCSA](https://www.bcsa.org.uk/upload/Resources/Fabrication%20Technical%20and%20Design/67-23%20NSSS%20Corrigenda%202023%20-%20Publication.pdf). Usa-se o mais exigente, que também cumpre a EN 10034 (0,30 %, 0,15 % ou 0,10 % de L, conforme a altura) |
| Esquadria dos banzos, k + k' | 1,5 mm até b = 110 mm; acima, 2 % de b, no máximo 6,5 mm | EN 10034, [resumo da Parker Steel](https://www.parkersteel.co.uk/shared/media/pdf/standards/JPSBS0001.pdf) |
| Deformação plástica, fogo ou impacto, fadiga | Excluem | SCI P427, através de uma [revisão sistemática](https://www.sciencedirect.com/science/article/pii/S2352012425018727) e do [protocolo preliminar do SCI](https://steel-sci.com/assets/downloads/steel-reuse-protocol-v06.pdf) |
| Corrosão localizada | Exclui acima de 5 % da espessura | [Apresentação sobre o P427](https://www.steelconstruct.com/wp-content/uploads/Webinar-1-3-Reusability-of-existing-structural-steel-RJP_v03.pdf) |

Não foi encontrado um limite para o empeno da alma de perfis laminados: qualquer empeno local visível conta
como deformação plástica e exclui o perfil. A excentricidade da alma e as tolerâncias de altura, largura e
espessura não são verificadas.

## 5k. Calibração regional das alturas (T3.1, 2026-12-29)

- **Modelo base:** GlobalBuildingAtlas (5c), um modelo de deep learning global. **Adaptação:** `altura = declive × estimativa + ordenada`, ajustada às medições do utilizador (T3.2). Não se treina uma rede: com dezenas ou centenas de pontos seria sobreajuste, e o The Well não tem dados de edifícios (secção 5).
- **Validação:** 5 grupos por blocos de ~250 m (seed 42), para que vizinhos não fiquem no treino e na validação. Escolhe entre corrigir só o desvio ou também a escala, pelo menor erro.
- **Aceitação:** só é guardada se o erro validado for menor do que o das estimativas originais. Mínimo de 30 medições dentro de edifícios com estimativa; no máximo 400 km².
- **Teste ao vivo (Lisboa):** as medições foram **substituídas** pelas alturas do OpenBuildingMap, que são quase sempre pisos × 3 m, e não um levantamento. Servem para testar o mecanismo, não para provar a exatidão:

| Pontos | Com estimativa | RMSE antes | RMSE depois | Aceite |
|--------|----------------|------------|-------------|--------|
| 60 | 45 | 5,06 m | 5,07 m | não |
| 200 | 168 | 8,48 m | 8,17 m | sim |
| 1000 | 760 | 5,58 m | 5,37 m | sim |

- **Leitura:** o ganho com estes dados é pequeno (cerca de 4 %), porque o erro do GBA em Lisboa é sobretudo dispersão e não desvio. Só um levantamento real dirá quanto melhora.

## 7. Decisões (P1–P5 aprovadas em 2026-10-06 e aplicadas a PRD, arquitetura, Rules e Tasks)

| # | Proposta | Documentos afetados |
|---|----------|---------------------|
| P1 | Serviço florestal passa a usar o **ArcGIS REST FeatureServer** da DGT em vez de "OGC API InterGeoPT" | PRD (F2, 1.5), System_Architecture, Tasks (T1.5), Rules (R2) |
| P2 | **Retirar o The Well do MVP.** O estrutural usa só PyNite/anastruct validado com TimoDS; avaliar em v1.0 se existe dataset realmente urbano/térmico | PRD (F4, F6, 1.5), System_Architecture, Tasks (T2.5, T3.1), memory (D5) |
| P3 | F6 (*fine-tuning* geográfico) fica **sem fonte de dados definida** até haver dados regionais reais (ex.: do utilizador) | PRD (F6), Tasks (T3.1) |
| P4 | Filtrar GBIF por **lista de permitidos** (só CC0 e CC BY 4.0; exclui CC BY-NC, `UNSPECIFIED` e `UNSUPPORTED`; refinada após o teste ao vivo) e registar a licença de cada registo no relatório | PRD, Rules (R2) |
| P5 | Tratar o O3 (< 5%) como concordância com um *benchmark* sintético e dizê-lo nos relatórios | PRD (1.3, 1.7) |

## 8. Pontos em aberto

- [ ] Licença da camada "Regime florestal" (sem informação no serviço; perguntar ao ICNF/DGT). **Bloqueia a redistribuição na T1.5**
- [ ] Existência e acesso a PROF e corredores ecológicos (não localizados)
- [ ] Confirmar se os 209 polígonos são a cobertura completa do regime florestal no continente
- [ ] Resolução das chaves de espécie do GBIF em nomes científicos (`/species/{key}`)
- [x] Id e campos da camada florestal; conteúdo da coleção `0` da DGT
- [x] Testes ao vivo (GBIF e regime florestal)
- [x] Licença dos 15 datasets restantes do The Well: dispensada (P2 aprovada)

# Parte II: Angola (segunda ronda da auditoria)

**Data:** 2026-10-13, revista em 2026-12-09 | **Método:** documentação oficial e registos públicos; testes ao vivo dos rasters em 2026-12-29
e contagens do GBIF (resultados na secção 14). A revisão de 2026-12-09 confirmou por pesquisa a versão atual do Hansen, a exatidão oficial do WorldCover, o EPSG de Angola e a atividade do IDF; os pontos que continuam por confirmar estão na secção 16.

## 9. Âmbito

Angola é um **segundo território-alvo**; Portugal continua (decisão do utilizador, 2026-10-13). Consequências:

- Tudo o que a Parte I diz sobre floresta (DGT, camada 1562, ICNF) e sobre Lisboa **não se aplica a Angola**.
- Independentes do território: TimoDS (estrutural), GBIF (API global), Supabase, CI.
- Relevo (altitude, declive) não tinha fonte na Parte I: passa a ser auditado para os dois territórios.

| Fonte | Uso | Licença | Estado para Angola |
|-------|-----|---------|--------------------|
| IDF (autoridade florestal) | Cartografia florestal oficial | ❓ | ❓ Email redigido; sem resposta |
| ESA WorldCover 10 m (2020, 2021) | Cobertura do solo, incl. *tree cover* | CC BY 4.0 | ⚠️ Utilizável como contexto; exatidão em Angola não validada |
| Hansen Global Forest Change (v1.12, 2000–2024) | Cobertura arbórea e perda anual | CC BY 4.0 | ⚠️ Utilizável como contexto; não é regime florestal |
| Copernicus DEM GLO-30 | Altitude, declive, exposição | Licença gratuita com atribuição | ⚠️ É modelo de **superfície**, não de terreno; os 141 tiles de Angola existem ✅ (secção 14) |
| GBIF | Biodiversidade | Por registo | ⚠️ Dados esparsos e grosseiros; ver secção 12 |

## 10. Floresta e cobertura do solo

**IDF (fonte oficial, por confirmar)**
- O Instituto de Desenvolvimento Florestal é a entidade pública do setor florestal, com um Departamento de Inventário e Maneio Florestal ✅
  (Decreto Presidencial 5/14, de 7 de janeiro; regulamento interno no Decreto Executivo 535/15). Em 2026 continua ativo (notícias sobre restauro florestal no Huambo) ⚠️.
  O ministério de tutela aparece hoje como "Ministério da Agricultura e Florestas" em publicações oficiais ⚠️: confirmar a designação e o contacto atuais antes de escrever ao IDF.
- O primeiro Inventário Florestal Nacional pós-independência divulgou resultados preliminares em 2017: 199 de 591 unidades de amostragem
  e cerca de 60 milhões de hectares de cobertura florestal ⚠️ (notícia). Se existe cartografia digital completa e acessível ❓.
- Email ao IDF redigido (existência, formato, licença, procedimento); **por enviar e sem resposta**.

**ESA WorldCover**
- 10 m, edições 2020 (v100) e 2021 (v200), 11 classes, **CC BY 4.0**, Cloud Optimized GeoTIFF em EPSG:4326, tiles de 3×3°,
  bucket S3 `esa-worldcover` (eu-central-1), sem conta ✅.
- Não comparar 2020 e 2021 para deteção de mudança: algoritmos diferentes ✅.
- Exatidão global de **76,7%** na versão 2021 (v200), validada de forma independente (Wageningen e IIASA) ✅ (página oficial da ESA). **Não validada para Angola** ❓:
  a literatura aponta imprecisões substanciais dos mapas globais de cobertura do solo em África ⚠️, e a distinção entre árvores, arbustos e savana (miombo) é o ponto fraco provável.
- Atribuição obrigatória: "© ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium" ✅.

**Hansen Global Forest Change (UMD/GLAD)**
- ~30 m. Cobertura de copado em 2000 ("vegetação com mais de 5 m", pode ser floresta natural ou plantação), perda anual e ganho 2000–2012. **CC BY 4.0** ✅.
- A versão atual é a **GFC-2024-v1.12** (2000–2024) ✅ (catálogo do Earth Engine). Os rasters também são distribuídos fora do Earth Engine, em `storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/` ✅ (lidos sem conta em 2026-12-29).
- "Perda" **não é desflorestação**, e a cobertura atual **não** se obtém subtraindo a perda à de 2000 ✅ (aviso do Global Forest Watch).
- Atribuição: "Source: Hansen/UMD/Google/USGS/NASA" ✅.

**Uso recomendado:** indicadores de contexto (cobertura arbórea, proximidade a vegetação densa). **Nunca** delimitação de reservas, regime ou
licenciamento. Os relatórios para Angola devem dizer que a fonte é global, a resolução e a exatidão, e que não é informação oficial.

## 11. Relevo (aplica-se também a Portugal)

- **Copernicus DEM GLO-30** (30 m) e **GLO-90** (90 m): licença **gratuita** para o público ✅. Quando os dados são adaptados, a licença exige um
  aviso de atribuição ("produced using Copernicus WorldDEM-30 © DLR e.V. …", texto completo na licença) ✅.
- É um **modelo digital de superfície (DSM)**: inclui edifícios, infraestruturas e vegetação ✅. Em zonas florestais a "altitude" inclui o copado, por isso
  o declive e a altitude calculados podem não representar o terreno. **Os relatórios têm de o dizer.**
- Acesso: buckets S3 `copernicus-dem-30m` (GLO-30 Public) e `copernicus-dem-90m`, COG, sem conta, edição de 2021 ✅. A Digital Earth Africa
  mantém uma cópia sobre África ✅.
- O GLO-30 Public pode não ter todos os tiles: alguns países ficaram de fora. **Angola está completa** ✅: os 141 tiles
  de 1° que a cobrem existem (secção 14, 2026-12-29).

## 12. GBIF em Angola

- Existem registos de Angola, mas de natureza muito diferente dos de Lisboa (secção 2): em Lisboa, 19 965 ocorrências num polígono de ~3,8 km².
- Exemplos de datasets sobre Angola ✅: cerca de **10 mil** registos bibliográficos de mamíferos, atribuídos a **quadrículas de 1/4 de grau**
  (~25 km), compilados a partir de expedições do século XX e de museus; cerca de 4 mil registos de biodiversidade aquática.
- Consequência: fora das cidades, consultas por polígono de ≤ 1 km² devolvem provavelmente **poucos ou nenhuns registos** (o centro de Luanda tem 876 em ~5 km²), e os que devolvem podem ter coordenadas grosseiras.
  Usar o filtro `coordinateUncertaintyInMeters` e uma consulta **regional** (polígono ampliado), apresentada como "registos na região", **nunca** como inventário local.
- Total de registos de Angola com coordenadas: 258 007 ✅ (2026-12-29, secção 14). A regra de licenças (só CC0 e CC BY 4.0) mantém-se.

## 13. Sistema de coordenadas

- Datum histórico **Camacupa 1948** (EPSG:4220, elipsoide Clarke 1880 RGS), com UTM 32S (EPSG:22032, a oeste de 12°E) e UTM 33S (EPSG:22033, 12°–18°E, âmbito de topografia e cartografia) ✅.
  Não há Camacupa / UTM 34S no EPSG (22034 não existe) ✅: a leste de 18°E não há um CRS Camacupa projetado em UTM.
- `WGS 84 / UTM` tem Angola na área de uso dos três fusos: 32S (EPSG:32732), 33S (32733) e 34S (32734) ✅ (base EPSG do PROJ, 2026-12-29).
- O RSAO13 tem projeções UTM próprias no EPSG: 32S (9156), 33S (9157) e 34S (9158), e ainda TM 12 SE (9159) ✅.
- A extremidade leste do país fica em 24,06°E, 0,06° para lá do fuso 34S: uma área aí cairia no fuso 35S pelo centroide, com distorção equivalente.
- Um documento IOGP/ANPG (junho de 2023) refere a adoção do **RSAO13** como datum geodésico de toda a cartografia topográfica de Angola, com uma rede de 18 estações de referência (CORS) ✅.
  A projeção da cartografia nacional ❓ (a menção a uma Lambert cónica conforme ficou por confirmar). O EPSG assume o RSAO13 coincidente com o WGS 84 dentro da exatidão da transformação ✅.
  Existem várias transformações Camacupa 1948 → RSAO13 do EPSG, cada uma com a sua área de uso (por exemplo, blocos offshore) ✅: não há uma única transformação nacional.
- **Proposta para a regra R1:** API sempre em WGS 84; cálculos locais em Portugal em EPSG:3763 e em Angola em WGS 84 / UTM do fuso do
  **centroide** da área (32S, 33S ou 34S). Entregáveis oficiais ou cadastrais podem exigir RSAO13/Camacupa: **[VERIFICAR]** com topógrafos locais.

## 14. Testes ao vivo para Angola (correr no Mac)

Compatível com zsh (sem comentários `#` na colagem). Trocar o email. Uma lista **vazia** nos dois últimos testes provavelmente indica prefixo errado, não falta de cobertura.

```bash
EMAIL="o-seu-email@exemplo.com"
LUANDA="POLYGON((13.22%20-8.85,13.24%20-8.85,13.24%20-8.83,13.22%20-8.83,13.22%20-8.85))"
REGIAO="POLYGON((13.00%20-9.10,13.50%20-9.10,13.50%20-8.60,13.00%20-8.60,13.00%20-9.10))"

echo "--- GBIF: total em Angola com coordenadas ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?country=AO&hasCoordinate=true&limit=0" | head -c 200; echo

echo "--- GBIF: poligono pequeno em Luanda (~5 km2) ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?geometry=$LUANDA&hasCoordinate=true&limit=0" | head -c 200; echo

echo "--- GBIF: regiao de Luanda (~55 x 55 km) ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?geometry=$REGIAO&hasCoordinate=true&limit=0" | head -c 200; echo

echo "--- GBIF: regiao com incerteza de coordenadas ate 1000 m ---"
curl -s -A "city-planner-geo (contacto: $EMAIL)" "https://api.gbif.org/v1/occurrence/search?geometry=$REGIAO&hasCoordinate=true&coordinateUncertaintyInMeters=0,1000&limit=0" | head -c 200; echo

echo "--- DEM: tile de Luanda ---"
curl -s "https://copernicus-dem-30m.s3.amazonaws.com/?list-type=2&prefix=Copernicus_DSM_COG_10_S09_00_E013&max-keys=3" | head -c 600; echo

echo "--- WorldCover: tile de Luanda ---"
curl -s "https://esa-worldcover.s3.eu-central-1.amazonaws.com/?list-type=2&prefix=v200/2021/map/ESA_WorldCover_10m_2021_v200_S09E012&max-keys=3" | head -c 600; echo
```

### Resultados (2026-12-29)

Pedido `HEAD` a todos os tiles que intersetam Angola, Cabinda incluída (fronteira Natural Earth 1:10m), sem conta:

| Fonte | Tiles necessários | Existem | Observação |
|-------|-------------------|---------|------------|
| Copernicus DEM GLO-30 (1°×1°) | 141 | 141 | Cobertura completa: Angola não é um dos países excluídos do GLO-30 Public |
| Copernicus DEM GLO-90 (1°×1°) | 141 | 141 | Alternativa mais leve |
| ESA WorldCover 2021 v200 (3°×3°) | 23 | 23 | Já usado em `POST /ecology/land-cover` (secção 5h) |
| Hansen GFC-2024-v1.12, `treecover2000` e `lossyear` (10°×10°) | 4 + 4 | 4 + 4 | Raster aberto fora do Earth Engine, em `storage.googleapis.com/earthenginepartners-hansen/` |

- Altitude lida no GLO-30 (superfície, não terreno): Luanda 76 m, Cabinda 21 m, Huambo 1720 m, Lubango 1769 m, Luena 1338 m.
  É um ponto por cidade: prova que a leitura funciona, não valida a exatidão.

Registos do GBIF com coordenadas (contagens de 2026-12-29):

| Consulta | Total | CC0 + CC BY (utilizáveis) | CC BY-NC (excluídos) |
|----------|-------|---------------------------|----------------------|
| Angola | 258 007 | 196 855 | 61 152 |
| Luanda, ~5 km² | 876 | 720 | 156 |
| Região de Luanda, ~55 × 55 km | 8 620 | 6 182 | 2 438 |
| Região de Luanda, incerteza declarada ≤ 1000 m | 1 351 | 681 | 670 |

- O centro de Luanda tem registos num polígono pequeno, mas cerca de 20 vezes menos do que Lisboa (secção 2).
- **O filtro de incerteza é demasiado severo:** só passam registos que declaram `coordinateUncertaintyInMeters`, e na região restam 681 dos 6 182
  utilizáveis (11 %). Não distingue "impreciso" de "não declarado". A P10 deve mostrar as duas contagens em vez de filtrar sem avisar.

## 15. Decisões propostas (por aprovar; PRD, arquitetura, Rules e Tasks não foram alterados)

| # | Proposta | Documentos afetados |
|---|----------|---------------------|
| P6 | **Território** como conceito do sistema (PT, AO), com configuração por território: CRS local, fontes por camada e idioma | PRD (1.1, 1.8, F1, F2), System_Architecture, Rules (R1), Tasks (T1.3, T1.5) |
| P7 | **Faseamento:** o MVP fica só com Portugal; Angola entra em v1.0 com fontes globais, mais dados do IDF se existirem | PRD (1.8, 1.10), Tasks |
| P8 | **Relevo** como nova capacidade (altitude, declive, exposição) a partir do Copernicus DEM, para os dois territórios, com aviso de que é um modelo de superfície | PRD (nova feature), System_Architecture, Tasks |
| P9 | **Floresta em Angola** por indicadores de contexto (WorldCover e Hansen), com aviso de que não é fonte oficial; os dados do IDF substituem ou complementam se existirem | PRD (F2), Tasks |
| P10 | **GBIF em Angola:** consultas regionais com filtro de incerteza de coordenadas, nunca apresentadas como inventário local | PRD (F2), Rules (R2), Tasks (T1.4) |

## 16. Pontos em aberto (Angola)

- [ ] Enviar o email ao IDF e registar a resposta (existência de dados, formato, licença, procedimento). Confirmar antes a designação do ministério de tutela e o contacto atuais
- [x] Testes ao vivo da secção 14: cobertura completa de DEM, WorldCover e Hansen (2026-12-29)
- [x] Contagens do GBIF em Angola (secção 14, 2026-12-29)
- [ ] Exatidão do ESA WorldCover **em Angola** (savana e miombo); a exatidão global é 76,7%
- [x] Versão mais recente do Hansen: GFC-2024-v1.12 (revisão de 2026-12-09); rasters lidos fora do Earth Engine em 2026-12-29
- [x] Fuso 34S: EPSG:32734 e RSAO13 / UTM 34S (EPSG:9158) cobrem o leste de Angola
- [ ] Prática local de coordenadas (RSAO13, Camacupa); projeção da cartografia nacional
- [ ] Outras fontes oficiais angolanas (cartografia nacional, áreas de conservação): **não pesquisadas**
