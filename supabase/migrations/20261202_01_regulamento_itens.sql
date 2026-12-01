-- =====================================================================
-- Regulamento: itens estruturados nos 3 idiomas (US-066)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01_seguranca_unidades_regulamento.sql,
-- que cria rules e rule_acceptances.
--
-- Esta migracao NAO publica texto nenhum. O texto da v2 continua
-- dependendo da decisao do regulamento (PRD, P-5). Enquanto nenhuma
-- versao tiver itens, a tela de aceite usa o texto fixo do front.
--
-- Formato de rules.items (lista, na ordem de exibicao):
--   [
--     {
--       "id": 1,
--       "title":       { "pt": "...", "en": "...", "es": "..." },
--       "description": { "pt": "...", "en": "...", "es": "..." },
--       "tags":        { "pt": ["..."], "en": ["..."], "es": ["..."] },
--       "fine":        "R$ 20,00 por infracao"      -- opcional
--     }
--   ]
-- O texto integral equivalente fica em rules.content; o hash do aceite
-- continua sendo o de content. Por isso content deve trazer o mesmo texto
-- dos itens em portugues.
-- =====================================================================

ALTER TABLE IF EXISTS rules
    ADD COLUMN IF NOT EXISTS items jsonb NOT NULL DEFAULT '[]'::jsonb;

-- Garante que os itens sejam uma lista
DO $$
BEGIN
    IF to_regclass('rules') IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'rules_items_e_lista') THEN
        ALTER TABLE rules
            ADD CONSTRAINT rules_items_e_lista CHECK (jsonb_typeof(items) = 'array');
    END IF;
END $$;

-- Texto publicado nao muda: agora tambem vale para os itens
CREATE OR REPLACE FUNCTION mv_rules_imutavel() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.content IS DISTINCT FROM OLD.content
       OR NEW.version IS DISTINCT FROM OLD.version
       OR NEW.items IS DISTINCT FROM OLD.items THEN
        RAISE EXCEPTION 'Versao publicada nao pode ser alterada. Publique uma nova versao.';
    END IF;
    RETURN NEW;
END $$;

-- Para publicar uma versao (exemplo, NAO executar sem o texto aprovado):
--   INSERT INTO rules (version, title, content, items, is_current)
--   VALUES ('2.0', 'Regulamento MoronaVila', '<texto integral>', '<lista json>'::jsonb, false);
--   UPDATE rules SET is_current = false WHERE is_current;
--   UPDATE rules SET is_current = true  WHERE version = '2.0';
