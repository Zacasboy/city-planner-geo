-- ST_IsValid aceita POLYGON EMPTY; uma área sem extensão não devolve resultados
-- espaciais, por isso deixa de ser aceite (Rules R1).
--
-- Dados existentes: as áreas vazias ficam marcadas como apagadas (soft delete, Rules R4) e a
-- constraint só admite geometria vazia em linhas apagadas, por isso a migração não falha.
-- A constraint entra NOT VALID (bloqueio breve, sem varrer a tabela) e é validada a seguir
-- com um bloqueio que não impede leituras nem escritas.
set local lock_timeout = '5s';

update public.analysis_areas
  set deleted_at = now()
  where extensions.st_isempty(geom) and deleted_at is null;

alter table public.analysis_areas
  add constraint analysis_areas_geom_not_empty
  check (deleted_at is not null or not extensions.st_isempty(geom)) not valid;

alter table public.analysis_areas validate constraint analysis_areas_geom_not_empty;
