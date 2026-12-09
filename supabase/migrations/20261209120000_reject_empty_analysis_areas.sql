-- ST_IsValid aceita POLYGON EMPTY; uma área sem extensão não devolve resultados
-- espaciais, por isso é rejeitada (Rules R1).
alter table public.analysis_areas
  add constraint analysis_areas_geom_not_empty
  check (not extensions.st_isempty(geom));
