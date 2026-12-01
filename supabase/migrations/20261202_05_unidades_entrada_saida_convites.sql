-- =====================================================================
-- Unidades: entrada, saida com aviso e convite do segundo morador (US-030, US-031, US-032)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 (rooms, residents, unit_role).
-- Nenhum valor (caucao, ajuste) e definido aqui.
-- ATENCAO: data_entrada foi um erro (duplica entry_date). A migracao 20261202_10_corrige_data_entrada.sql remove a coluna; aplique as duas em sequencia.
-- =====================================================================

ALTER TABLE residents ADD COLUMN IF NOT EXISTS data_entrada      date;
ALTER TABLE residents ADD COLUMN IF NOT EXISTS data_aviso_saida  date;
ALTER TABLE residents ADD COLUMN IF NOT EXISTS data_saida        date;

-- data_entrada nasce igual a entry_date (campo antigo, mantido)
UPDATE residents SET data_entrada = entry_date WHERE data_entrada IS NULL AND entry_date IS NOT NULL;

-- A saida so vale com aviso de pelo menos 30 dias
DO $$ BEGIN
    ALTER TABLE residents ADD CONSTRAINT residents_aviso_saida_check
        CHECK (data_saida IS NULL OR (data_aviso_saida IS NOT NULL AND data_saida >= data_aviso_saida + 30));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Morador nao define a propria saida: passa pela rota do servidor
CREATE OR REPLACE FUNCTION mv_residents_protege_saida() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        NEW.data_entrada := NULL;
        NEW.data_aviso_saida := NULL;
        NEW.data_saida := NULL;
    ELSIF NEW.data_entrada IS DISTINCT FROM OLD.data_entrada
       OR NEW.data_aviso_saida IS DISTINCT FROM OLD.data_aviso_saida
       OR NEW.data_saida IS DISTINCT FROM OLD.data_saida THEN
        RAISE EXCEPTION 'Somente a administracao pode alterar datas de entrada e saida.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_protege_saida ON residents;
CREATE TRIGGER trg_residents_protege_saida
    BEFORE INSERT OR UPDATE ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_protege_saida();

-- Convites do segundo morador: so o hash do codigo e guardado
CREATE TABLE IF NOT EXISTS unit_invites (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id     uuid NOT NULL REFERENCES rooms(id),
    invited_by  uuid NOT NULL REFERENCES residents(id),
    email       text NOT NULL,
    token_hash  text NOT NULL UNIQUE,
    status      text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'aceito', 'cancelado')),
    expires_at  timestamptz NOT NULL,
    accepted_at timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now()
);
-- Um convite pendente por unidade
CREATE UNIQUE INDEX IF NOT EXISTS unit_invites_pendente_unico
    ON unit_invites (room_id) WHERE status = 'pendente';

ALTER TABLE unit_invites ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON unit_invites FROM anon;
REVOKE ALL ON unit_invites FROM authenticated;
GRANT SELECT ON unit_invites TO authenticated;
GRANT ALL ON unit_invites TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON unit_invites;
CREATE POLICY mv_admin_ler ON unit_invites FOR SELECT TO authenticated
    USING (mv_is_admin());
DROP POLICY IF EXISTS mv_unidade_ler ON unit_invites;
CREATE POLICY mv_unidade_ler ON unit_invites FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid() AND r.unit_role = 'principal'));
