-- Testes pgTAP da tabela api_keys (T3.3). Correr com: supabase test db
begin;

create extension if not exists pgtap with schema extensions;

select plan(9);

insert into auth.users (id, email) values
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'a@example.com'),
  ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'b@example.com');

select ok(
  (select relrowsecurity from pg_class where oid = 'public.api_keys'::regclass),
  'RLS ativa em api_keys'
);

set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"}', true);

select lives_ok(
  $$ insert into public.api_keys (name, prefix, key_hash)
     values ('CI', 'cpg_abcd1234', repeat('a', 64)) $$,
  'o dono cria uma chave; user_id vem do token'
);
select is(
  (select user_id::text from public.api_keys),
  'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
  'a chave fica do utilizador autenticado'
);
select throws_ok(
  $$ insert into public.api_keys (name, prefix, key_hash) values ('x', 'cpg_x', 'abc') $$,
  '23514', null, 'hash e prefixo têm de ter o formato certo'
);
select throws_ok(
  $$ update public.api_keys set name = 'outro' $$,
  '42501', null, 'o nome e o hash não podem ser alterados'
);
select lives_ok(
  $$ update public.api_keys set revoked_at = now() $$,
  'o dono pode revogar'
);
select throws_ok(
  $$ delete from public.api_keys $$,
  '42501', null, 'sem DELETE (revogar em vez de apagar)'
);

select set_config('request.jwt.claims', '{"sub": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"}', true);
select is((select count(*)::int from public.api_keys), 0, 'outro utilizador não vê a chave');

set local role anon;
select throws_ok($$ select id from public.api_keys $$, '42501', null, 'anon não tem acesso');

select * from finish();
rollback;
