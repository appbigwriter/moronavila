-- =====================================================================
-- FASE 1 - PASSO 0: DIAGNOSTICO (somente leitura, pode rodar a vontade)
-- =====================================================================
-- O navegador le o schema "public" e o servidor (consultas PG diretas)
-- grava em "custom_moronavila". Antes de rodar a migracao de seguranca,
-- descubra em qual schema estao as TABELAS de verdade.
--
-- Rode no SQL Editor do Supabase e confira:
--   1. Em qual schema "residents" e uma tabela (BASE TABLE) e nao uma view.
--   2. Se ha MACs repetidos em devices (a migracao cria indice unico e
--      para com erro se houver repetidos).
--   3. Quem sera administrador depois da migracao (role = 'Administrador'
--      E auth_id preenchido). Sem isso, ninguem consegue administrar.

-- 1. Onde estao as tabelas principais
SELECT table_schema, table_name, table_type
FROM information_schema.tables
WHERE table_name IN ('residents', 'devices', 'payments', 'rooms')
ORDER BY table_name, table_schema;

-- 2. MACs repetidos (troque o schema se precisar)
SELECT lower(replace(mac_address, '-', ':')) AS mac, count(*) AS vezes
FROM public.devices
GROUP BY 1
HAVING count(*) > 1;

-- 3. Administradores que continuarao com acesso
SELECT id, name, email, role, auth_id IS NOT NULL AS tem_login
FROM public.residents
WHERE role = 'Administrador';

-- 4. Politicas atuais (para comparar depois)
SELECT schemaname, tablename, policyname, cmd, qual
FROM pg_policies
WHERE schemaname IN ('public', 'custom_moronavila')
ORDER BY schemaname, tablename;
