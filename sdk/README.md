# cityplanner-sdk

Cliente Python da API do City Planner Geo (T3.3). Depende só do `httpx`.

## Instalar

A partir da primeira publicação no PyPI:

```bash
pip install cityplanner-sdk
```

A partir do repositório, com `pip install ./sdk`.

## Usar

Cria uma chave na página **API keys** da aplicação e guarda-a numa variável de ambiente:

```python
import os

from cityplanner_sdk import CityPlannerClient, CityPlannerError

with CityPlannerClient(os.environ["CITYPLANNER_URL"], api_key=os.environ["CITYPLANNER_KEY"]) as api:
    area = {"type": "Polygon", "coordinates": [[[-9.142, 38.736], [-9.142, 38.739],
            [-9.138, 38.739], [-9.138, 38.736], [-9.142, 38.736]]]}
    print(api.measure_area(area)["area_m2"])

    beam = {"length": 6, "profile": "IPE 300", "youngs_modulus": 210e9, "density": 7850,
            "yield_stress": 355e6, "uniform_load": 10_000,
            "supports": [{"position": 0, "type": "pin"}, {"position": 6, "type": "roller"}]}
    result = api.analyze_beam(**beam)
    report_id = api.create_report(beam, result, idempotency_key="viga-lote-12")
    open("relatorio.pdf", "wb").write(api.download_report(report_id))

    gpkg = api.export({"area": {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": area, "properties": {}}]}}, fmt="gpkg")
```

| Método | Rota |
|--------|------|
| `analyze_beam(**beam)` | `POST /structural/beam` |
| `steel_profiles()` | `GET /structural/profiles` |
| `check_steel_reuse(**member)` | `POST /structural/reuse` |
| `measure_area(geojson)` | `POST /geo/area` |
| `species_in_area(geojson)` | `POST /ecology/area-species` |
| `land_cover(geojson)` | `POST /ecology/land-cover` |
| `forest_overlap(geojson)` | `POST /forest/overlap` |
| `morphology(geojson, **options)` | `POST /morphology/analyze` |
| `suggest_materials(category, **options)` | `GET /materials/suggest` |
| `export(layers, fmt, basename)` | `POST /export/{fmt}` |
| `create_report(...)`, `list_reports()`, `download_report(id)` | `/reports` |
| `upload_heights(region, csv)`, `list_regional_data()` | `/regional-data` |
| `calibrate_heights(region, dataset_id)` | `POST /calibrations` |
| `list_projects()`, `project_areas(id)` | `/projects` (só com `token=`, o JWT da sessão) |

Erros da API levantam `CityPlannerError` com `status_code`, `message`, `request_id` e
`retry_after_s`. Em 429, 502, 503 e 504 o cliente tenta de novo até 2 vezes, respeitando
`Retry-After`.
