# Testes SQL descartáveis

Roda a migration comum e as views num Postgres 16 em Docker, sem tocar no Supabase:

```
docker run -d --name pgtest -e POSTGRES_PASSWORD=x postgres:16
for f in testes-sql/00_stub_fase1.sql ../../supabase/migrations/20261201_iot_energia.sql \
         ../../supabase/migrations/20261202_iot_consumo_diario.sql testes-sql/10_consumo_diario.sql; do
  docker exec -i pgtest psql -U postgres -v ON_ERROR_STOP=1 -q < $f; done
docker rm -f pgtest
```

Rodar a migration das views duas vezes não pode dar erro (idempotente). O resultado esperado está no comentário de `10_consumo_diario.sql`.
