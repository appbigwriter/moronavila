-- =====================================================================
-- Correcao: remove residents.data_entrada, que duplicava residents.entry_date
-- =====================================================================
-- NAO APLICADA. Depende de 20261202_05_unidades_entrada_saida_convites.sql.
--
-- Decisao: a data de entrada continua sendo residents.entry_date (campo que
-- o codigo, o cadastro e a view residents_directory ja usam, e que
-- mv_residents_protege ja impede o morador de alterar). A coluna
-- data_entrada, criada na migracao 05, sai.
--
-- Idempotente: pode rodar com ou sem a migracao 05 aplicada.
-- =====================================================================

-- 1. Nao perde dado: se alguem preencheu data_entrada e entry_date ficou vazia, copia de volta
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'residents' AND column_name = 'data_entrada') THEN
        EXECUTE 'UPDATE residents SET entry_date = data_entrada WHERE entry_date IS NULL AND data_entrada IS NOT NULL';
    END IF;
END $$;

-- 2. A funcao deixa de citar data_entrada (entry_date ja e protegida por mv_residents_protege)
CREATE OR REPLACE FUNCTION mv_residents_protege_saida() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        NEW.data_aviso_saida := NULL;
        NEW.data_saida := NULL;
    ELSIF NEW.data_aviso_saida IS DISTINCT FROM OLD.data_aviso_saida
       OR NEW.data_saida IS DISTINCT FROM OLD.data_saida THEN
        RAISE EXCEPTION 'Somente a administracao pode alterar datas de aviso e de saida.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;

-- 3. Coluna duplicada sai
ALTER TABLE residents DROP COLUMN IF EXISTS data_entrada;
