# Guia de utilizador — City Planner Geo

**Versão:** 1.0.0 · **Público:** arquitetos, engenheiros e planeadores municipais

O City Planner Geo faz uma análise preliminar de um lote: espécies observadas, regime florestal,
edifícios existentes, materiais, quantidades de um modelo IFC e pré-dimensionamento de vigas.
Os resultados são **de apoio à decisão**. Não substituem pareceres, projetos nem consultas às
entidades oficiais.

## 1. Entrar

1. Abre a aplicação e escolhe **Sign up** para criar conta (email e password).
2. Confirma o email, se o Supabase o pedir, e entra em **Login**.
3. A sessão dura cerca de uma hora. Se uma página disser que não tens sessão, volta a entrar.

Depois de entrares, a **Home** abre com o botão **Start an analysis** (vai para a área de análise)
e, mais abaixo, atalhos para cada página, agrupados em Território, Edificado e Estrutura e
relatórios. A barra lateral mostra a lista completa.

**Língua:** na primeira visita, a aplicação usa a língua do navegador (português ou inglês; outras
línguas ficam em inglês). Muda-a em **Language / Idioma**, no topo da barra lateral. A escolha
mantém-se depois de saíres. Os textos que vêm das fontes de dados (notas do GBIF, da DGT,
do ÖKOBAUDAT) continuam em inglês. O relatório PDF sai na língua escolhida.

## 2. Desenhar uma área

As páginas Geo, Ecological, Forest e Urban Morphology começam com um mapa.

1. Usa o botão de polígono do mapa e clica nos vértices; fecha o polígono no primeiro ponto.
2. Só conta o **último** polígono desenhado. Para mudar de área, apaga-o ou desenha outro.
3. O mapa não deixa fechar um polígono cujos lados se cruzam («Overlapping not allowed»). Se um
   polígono inválido chegar à página, ela mostra «Invalid polygon».
4. A área fica guardada na sessão e aparece a tracejado no mapa das outras páginas, que a usam
   enquanto não desenhares outra. Para a esquecer, usa **Clear selected area** na página Geo.

As coordenadas são guardadas em WGS84. As áreas aparecem em hectares no ecrã. Na API vêm em m²,
exceto a sobreposição florestal (`/forest/overlap`), que vem em km².

## 3. Páginas

### 🌍 Geo Validation
Envia o polígono ao servidor (`POST /geo/area`), que o corrige se os lados se cruzarem e devolve a
área (em hectares no ecrã, m² na API), o perímetro e o centroide, medidos no elipsoide WGS84. Avisa
se a área estiver fora de Portugal continental, onde a camada florestal e os cálculos em PT-TM06
não existem. Cada página de análise continua a aplicar os seus próprios limites de tamanho.

### 📁 Projects
- **O que faz:** guarda áreas em projetos, na tua conta, para as usares noutra sessão.
- **Como usar:**
  1. Cria um projeto (nome e, se quiseres, uma descrição).
  2. Desenha uma área numa página com mapa (por exemplo Geo), volta a Projects, dá-lhe um nome e
     carrega em **Save the selected area**.
  3. Noutra sessão, escolhe o projeto e carrega em **Use** numa área: passa a ser a área
     selecionada em todas as páginas com mapa.
- **Limites:** cada área é um só polígono (um polígono cujos lados se cruzam é corrigido e, se
  ficar em várias partes, é recusado). Apagar esconde o projeto ou a área, mas os dados ficam na
  base de dados. Só tu vês os teus projetos.

### 🌱 Ecological Analysis
- **O que faz:** lista as espécies com registos no GBIF dentro da área, com gráfico das mais
  frequentes.
- **Como usar:** desenha a área e carrega em **Query species in this area**.
- **Limites:**
  - As contagens medem **esforço de observação**, não abundância. Uma espécie sem registos pode
    existir na área.
  - Só entram registos com licença CC0 ou CC BY 4.0. Os excluídos são contados à parte.
  - Em Angola a cobertura do GBIF é esparsa.
  - Os resultados ficam em cache 24 h.
- **Cobertura do solo:** na mesma página, **Measure land cover in this area** mostra a parte da
  área com árvores, matos, prados, culturas, construção e água, em **qualquer país** e até
  100 km² (ESA WorldCover 2021, 10 m). É contexto: não substitui a carta oficial nem indica floresta
  legal ou áreas protegidas.

### 🌲 Forest Analysis
- **O que faz:** mede a sobreposição da área com o regime florestal publicado pela DGT, em
  hectares e em percentagem.
- **Como usar:** desenha a área e carrega em **Check forest regime in this area**.
- **Limites:** só Portugal continental. Não inclui PROF, REN, RAN nem outras condicionantes.
  Confirma sempre no PDM e junto do ICNF.

### 🏙️ Urban Morphology
- **O que faz:** mede os edifícios existentes (densidade, alturas, ocupação do solo, tipos) e
  propõe uma tipologia morfológica.
- **Como usar:** desenha uma área até **5 km²** em Portugal continental e carrega em
  **Analyse morphology**. O resultado tem três separadores:
  - **Metrics:** tabela e gráficos, com exportação CSV.
  - **3D view:** blocos extrudidos pela altura (nível LoD1, sem telhados). Podes colorir por
    altura, tipo ou origem da altura, e mudar a inclinação, a rotação, o exagero da altura e o
    mapa de base. Exporta as pegadas em GeoJSON.
  - **Compare with surroundings:** compara a área com uma faixa à volta (250 a 1500 m,
    500 m por omissão). **Não é a média oficial da região.**
- **Fontes e limites:**
  - As pegadas vêm do OpenBuildingMap (ODbL).
  - As alturas em falta são estimadas com o GlobalBuildingAtlas, que só permite **uso não
    comercial**.
  - Edifícios sem altura aparecem a 3 m e assinalados. Se a cobertura de alturas for baixa, a
    página avisa.
  - A vista 3D desenha no máximo as 6000 maiores pegadas; as métricas usam todos os edifícios.

### 🧱 Materials
- **O que faz:** ordena materiais pelo carbono de produção (módulos A1-A3, ÖKOBAUDAT).
- **Como usar:**
  - Escolhe a **Category**, a **Basis** (por m³, kg ou m²), o **Carbon** (fóssil ou total com
    biogénico) e a **Exposure** (geral, húmida ou costeira).
  - Para comparar custos, escreve os teus, um por linha, no formato `id: valor`, por exemplo
    `timber-glulam: 900`, e ativa **Sort by my costs**.
  - Exporta a tabela em CSV.
- **Limites:** a aplicação **não tem preços**; só usa os que indicares. Não inclui transporte,
  obra, uso nem fim de vida (módulos A4 e seguintes). A durabilidade não está avaliada.

### 🏢 IFC Quantities
- **O que faz:** extrai volume, área e comprimento por classe IFC e por material, e estima o
  carbono incorporado.
- **Como usar:**
  1. Carrega um ficheiro `.ifc` até **25 MB** e carrega em **Extract quantities**.
  2. Os `IfcBuildingElementProxy` ficam fora do total. Ativa a opção para os incluir, se o teu
     modelo os usar para elementos reais.
  3. Na secção **Embodied carbon**, associa cada material do IFC a um material do catálogo.
     O carbono é volume × fator A1-A3.
  4. Exporta as quantidades e o carbono em CSV.
- **Limites:** a associação de materiais é manual. O volume sem material associado fica fora do
  total, com aviso. Elementos sem geometria calculável são assinalados.

### 🏗️ Structural Analysis
- **O que faz:** pré-dimensiona uma viga de aço por elementos finitos (Timoshenko) e mostra a
  flecha máxima, a tensão máxima e a taxa de utilização face à tensão de cedência.
- **Como usar:** escolhe a secção (retangular, ou um perfil IPE, HEA ou HEB do catálogo),
  indica o comprimento, o material e a carga.
- **Limites:**
  - O formulário usa uma carga pontual a meio vão e apoios simples nas duas pontas. Outras
    cargas e apoios estão disponíveis pela API (`POST /structural/beam`).
  - O catálogo cobre IPE 80–600, HEA 100–500 e HEB 100–500 (`GET /structural/profiles`); na API
    usa o campo `profile`, por exemplo `"IPE 300"`. Para outros perfis, indica as propriedades
    da secção (área, momento de inércia e altura) no campo `section`.
  - A flexão é sempre em torno do eixo forte do perfil.
  - Não verifica encurvadura lateral, ligações nem combinações de ações dos Eurocódigos.
  - É um pré-dimensionamento e não dispensa o projeto de estabilidade.
- **Perfis usados:** na secção **Used steel profile screening** da mesma página (ou pela API,
  `POST /structural/reuse`), indica o perfil, o comprimento, as deformações medidas e o
  historial. Deixa em branco o que não mediste. O resultado é `within_tolerances`,
  `outside_tolerances`, `excluded` ou `incomplete`, com o valor medido e o limite de cada
  verificação. É uma triagem geométrica: não estima a capacidade nem substitui os ensaios ao
  material e a aprovação de um engenheiro.

### 📋 Reports
- **O que faz:** gera um relatório PDF a partir de uma análise de viga e guarda-o na tua área
  privada.
- **Como usar:**
  - Preenche os dados da viga e gera o relatório.
  - Em **View Existing Reports**, escolhe um relatório para ver os detalhes ou descarregá-lo.
- **Limites:**
  - A lista mostra os 50 relatórios mais recentes da tua conta, também de sessões anteriores.
    Usa **Refresh list** para a atualizar.
  - Só tu vês os teus relatórios.
  - O PDF pode juntar o último resultado das páginas Ecological Analysis (espécies e
    cobertura do solo, em qualquer país), Urban Morphology (métricas e tipo morfológico, sem as pegadas) e Materials (até 15 materiais, com
    os teus custos se os indicaste), se as usares antes na mesma sessão. Cada secção tem a sua
    caixa no formulário; as que não correste aparecem desativadas.

### 📐 Regional data
- **O que faz:** guarda alturas de edifícios que mediste numa região (levantamento, projeto, LiDAR).
- **Como usar:** escolhe um nome de região (por exemplo `lisboa`) e carrega um CSV em UTF-8 com as
  colunas `longitude`, `latitude` (graus WGS84, um ponto dentro do edifício) e `height_m`. A página
  tem um modelo para descarregar. Também aceita `;` como separador, com vírgula decimal.
- **Limites:** 5 a 20 000 linhas e 2 MB. Uma linha inválida recusa o ficheiro e diz qual é. As
  outras colunas são descartadas. Só tu vês os teus dados, e **Delete** apaga-os de vez.
- **Calibrar:** com pelo menos 30 medições dentro de edifícios, **Calibrate** compara-as com as
  alturas estimadas e calcula uma correção para a região. A página mostra o erro antes e depois. Se
  a correção não reduzir o erro, não é guardada.
- **Usar a calibração:** em Urban Morphology, escolhe a fonte OpenBuildingMap e ativa **Adjust
  estimated heights with my regional calibration**. Só mudam as alturas estimadas; continuam a ser
  estimativas.

### 🔄 Orchestration
Página em desenvolvimento, para acompanhar análises longas em segundo plano.

## 4. Mensagens frequentes

| Mensagem | O que fazer |
|----------|-------------|
| Please log in | A sessão expirou: volta a entrar. |
| Invalid polygon | Redesenha sem cruzar lados. |
| Could not connect to backend | O servidor pode estar a acordar (plano gratuito). Espera 30–60 s e tenta de novo. |
| Request timed out | Reduz a área ou tenta mais tarde; um serviço externo pode estar lento. Num relatório, gera de novo com os mesmos dados: se o PDF já tinha sido guardado, recebes o mesmo relatório e não uma cópia. |
| Area too large | Morfologia aceita até 5 km²; a faixa envolvente até 20 km². |
| File larger than 25 MB | Exporta só a parte do modelo IFC de que precisas. |
| Backend error 429: Too many requests | Passaste o limite de pedidos (120 por minuto; 20 por minuto e 300 por dia nas análises de espécies, floresta, morfologia, BIM e relatórios). Espera os segundos indicados. |

## 5. Dados e licenças

| Fonte | Usada em | Licença / condição |
|-------|----------|--------------------|
| GBIF | Ecological | CC0 / CC BY 4.0, com atribuição a cada fornecedor |
| DGT (regime florestal) | Forest | Licença por confirmar junto da DGT |
| OpenBuildingMap | Urban Morphology | ODbL |
| GlobalBuildingAtlas | Urban Morphology (alturas) | CC BY-NC 4.0: só uso não comercial |
| DBSM R2025 (JRC) | API de morfologia, `data_source: "dbsm"` | CC BY 4.0 + ODbL (dados OSM) |
| ÖKOBAUDAT | Materials, IFC | Ver `docs/data_sources.md` |

Detalhes de cada fonte em [`docs/data_sources.md`](data_sources.md).

## 6. Integrar com outros sistemas

A API REST está documentada no próprio backend, em `/docs` (Swagger), `/redoc` e
`/api/v1/openapi.json`, e no ficheiro [`docs/openapi.json`](openapi.json) do repositório.

São públicos `/health`, `/` e as páginas de documentação. Todos os outros endpoints precisam do
token de sessão no cabeçalho `Authorization: Bearer <token>` ou de uma chave de API no cabeçalho
`X-API-Key`.

### Chaves de API
Na página **API keys** crias uma chave com um nome (por exemplo, «QGIS» ou «script de
relatórios»). A chave só aparece **uma vez**, quando a crias: copia-a nesse momento. Uma chave
age como tu, por isso guarda-a como uma palavra-passe e revoga-a se a perderes. Podes ter até 10
chaves ativas. Uma chave revogada pode ainda funcionar até 60 segundos. As chaves não servem
para gerir projetos nem outras chaves; para isso é preciso entrar na aplicação.

```bash
curl -H "X-API-Key: cpg_..." https://<api>/structural/profiles
```

Em Python, o SDK do repositório (`pip install ./sdk`) faz o mesmo com menos código; ver
[`sdk/README.md`](../sdk/README.md).

### QGIS e ArcGIS
Na página Urban Morphology, o separador **Export (GIS)** exporta a área e as pegadas dos edifícios
(com alturas); na página Geo, **Export the area for GIS** exporta a área. Escolhe o formato,
carrega em **Prepare file** e depois em **Download**:

- **GeoPackage (.gpkg):** todas as camadas num ficheiro. É o recomendado para QGIS e ArcGIS Pro.
- **Shapefile (.zip):** um shapefile por camada. Os nomes dos campos ficam com 10 caracteres no
  máximo e listas ou objetos passam a texto.
- **GeoJSON:** um ficheiro por camada (num ZIP se houver várias).

As coordenadas estão sempre em WGS84 (EPSG:4326). Pela API: `POST /export/{gpkg|shp|geojson}` com
`{"layers": {"nome": FeatureCollection}}`, até 5 camadas e 20 000 elementos por camada.
