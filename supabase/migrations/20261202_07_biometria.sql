-- =====================================================================
-- Biometria facial: colunas, bucket privado (US-050, US-051, US-052, US-055)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 e 20261202_06 (visitors).
-- A foto fica num bucket PRIVADO. Ninguem le pelo navegador: o servidor
-- entrega a imagem so ao agente (token) e ao admin.
-- =====================================================================

ALTER TABLE residents ADD COLUMN IF NOT EXISTS biometria_foto_path     text;
ALTER TABLE residents ADD COLUMN IF NOT EXISTS biometria_status        text NOT NULL DEFAULT 'ausente';
ALTER TABLE residents ADD COLUMN IF NOT EXISTS biometria_atualizada_em timestamptz;

DO $$ BEGIN
    ALTER TABLE residents ADD CONSTRAINT residents_biometria_status_check
        CHECK (biometria_status IN ('ausente', 'pendente', 'aprovada', 'reprovada'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Morador nao aprova a propria foto nem aponta para arquivo de outro
CREATE OR REPLACE FUNCTION mv_residents_protege_biometria() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        NEW.biometria_foto_path := NULL;
        NEW.biometria_status := 'ausente';
        NEW.biometria_atualizada_em := NULL;
    ELSIF NEW.biometria_foto_path IS DISTINCT FROM OLD.biometria_foto_path
       OR NEW.biometria_status IS DISTINCT FROM OLD.biometria_status
       OR NEW.biometria_atualizada_em IS DISTINCT FROM OLD.biometria_atualizada_em THEN
        RAISE EXCEPTION 'A foto de biometria so e enviada pela rota do servidor.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_protege_biometria ON residents;
CREATE TRIGGER trg_residents_protege_biometria
    BEFORE INSERT OR UPDATE ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_protege_biometria();

-- Bucket privado. Sem politicas para anon e authenticated: so o service_role acessa.
INSERT INTO storage.buckets (id, name, public)
VALUES ('biometria', 'biometria', false)
ON CONFLICT (id) DO UPDATE SET public = false;
