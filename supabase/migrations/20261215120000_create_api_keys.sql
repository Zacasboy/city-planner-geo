-- Chaves de API para clientes (T3.3). Guarda-se só o SHA-256 da chave, nunca a chave.
-- Regras: RLS, sem DELETE para utilizadores (revogar = revoked_at), índice na procura por hash.

create table public.api_keys (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name text not null check (char_length(name) between 1 and 120),
  prefix text not null check (char_length(prefix) between 8 and 16),
  key_hash text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);

create index api_keys_user_id_idx on public.api_keys (user_id);

revoke all on public.api_keys from anon, authenticated;
grant select, insert on public.api_keys to authenticated;
-- Só a coluna revoked_at pode ser alterada pelo dono (revogar); o resto é imutável.
grant update (revoked_at) on public.api_keys to authenticated;
grant all on public.api_keys to service_role;

alter table public.api_keys enable row level security;

create policy api_keys_select_own on public.api_keys
  for select to authenticated
  using (user_id = (select auth.uid()));

create policy api_keys_insert_own on public.api_keys
  for insert to authenticated
  with check (user_id = (select auth.uid()) and revoked_at is null);

create policy api_keys_update_own on public.api_keys
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));
