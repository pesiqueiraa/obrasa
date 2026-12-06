-- Vigia de cota (pipelines/jobs/cota.py; config/saude.yaml, `cotas`).
--
-- O Storage passou da cota do plano gratuito em 05/12/2026 e o Supabase restringiu o
-- projeto inteiro. O job diário `atrasos` passa a medir o uso e alerta antes do limite.
-- O papel `coletor` não lê `storage.objects`; esta função devolve só os dois totais.
--
-- Esquema fora da API (config.toml expõe só public e graphql_public), como `agendador`.

create schema if not exists cota;
revoke all on schema cota from public;

create function cota.uso() returns table (storage_bytes bigint, banco_bytes bigint)
language plpgsql
security definer
set search_path = ''
as $$
begin
  banco_bytes := pg_catalog.pg_database_size(pg_catalog.current_database());
  storage_bytes := 0;
  -- A tabela é criada pelo serviço de Storage; num banco só com o Postgres ela não existe.
  if pg_catalog.to_regclass('storage.objects') is not null then
    execute 'select coalesce(sum((metadata->>''size'')::bigint), 0) from storage.objects'
      into storage_bytes;
  end if;
  return next;
end;
$$;

revoke all on function cota.uso() from public, anon, authenticated;
grant usage on schema cota to coletor;
grant execute on function cota.uso() to coletor;
