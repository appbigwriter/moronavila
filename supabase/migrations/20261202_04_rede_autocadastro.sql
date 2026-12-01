-- =====================================================================
-- Rede: autocadastro de aparelhos, telemetria e limite de 3 (US-034, US-038, US-039, US-041)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 (devices, mv_is_server,
-- mv_is_admin, mv_current_resident_id, indice unico de MAC).
-- Placas IoT nao entram em devices.
-- =====================================================================

-- 1. Chave de autocadastro por morador (controlada pelo admin)
ALTER TABLE residents ADD COLUMN IF NOT EXISTS autocadastro_rede boolean NOT NULL DEFAULT true;

CREATE OR REPLACE FUNCTION mv_residents_protege_autocadastro() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        NEW.autocadastro_rede := true;
    ELSIF NEW.autocadastro_rede IS DISTINCT FROM OLD.autocadastro_rede THEN
        RAISE EXCEPTION 'Somente a administracao pode alterar o campo autocadastro_rede.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_protege_autocadastro ON residents;
CREATE TRIGGER trg_residents_protege_autocadastro
    BEFORE INSERT OR UPDATE ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_protege_autocadastro();

-- 2. devices ampliado
ALTER TABLE devices ADD COLUMN IF NOT EXISTS origem         text NOT NULL DEFAULT 'manual';
ALTER TABLE devices ADD COLUMN IF NOT EXISTS bytes_mes      bigint NOT NULL DEFAULT 0;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS ultimo_contato timestamptz;

DO $$
DECLARE v_nome text;
BEGIN
    -- Troca o CHECK antigo de device_type (nome desconhecido) pelo ampliado
    FOR v_nome IN
        SELECT c.conname FROM pg_constraint c
        WHERE c.conrelid = 'devices'::regclass AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) ILIKE '%device_type%'
    LOOP
        EXECUTE format('ALTER TABLE devices DROP CONSTRAINT %I', v_nome);
    END LOOP;
END $$;

ALTER TABLE devices ADD CONSTRAINT devices_tipo_check
    CHECK (device_type IN ('Celular', 'Computador', 'Tablet', 'TV', 'Console', 'Outro'));
ALTER TABLE devices ADD CONSTRAINT devices_origem_check
    CHECK (origem IN ('manual', 'autocadastro', 'admin'));

-- 3. Limite de 3 aparelhos por morador (US-038)
CREATE OR REPLACE FUNCTION mv_devices_limite() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    IF NEW.resident_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.resident_id IS NOT DISTINCT FROM OLD.resident_id THEN
        RETURN NEW;
    END IF;
    IF (SELECT count(*) FROM devices WHERE resident_id = NEW.resident_id AND id <> NEW.id) >= 3 THEN
        RAISE EXCEPTION 'Limite de 3 aparelhos por morador atingido.'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_devices_limite ON devices;
CREATE TRIGGER trg_devices_limite
    BEFORE INSERT OR UPDATE ON devices
    FOR EACH ROW EXECUTE FUNCTION mv_devices_limite();

-- 4. Sessoes de rede (telemetria do roteador, a cada 5 minutos)
CREATE TABLE IF NOT EXISTS network_sessions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id   uuid NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    ip_address  text,
    bytes_mes   bigint NOT NULL DEFAULT 0,
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS network_sessions_device_idx ON network_sessions (device_id, recorded_at DESC);

ALTER TABLE network_sessions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON network_sessions FROM anon;
REVOKE ALL ON network_sessions FROM authenticated;
GRANT SELECT ON network_sessions TO authenticated;
GRANT ALL ON network_sessions TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON network_sessions;
CREATE POLICY mv_admin_ler ON network_sessions FOR SELECT TO authenticated
    USING (mv_is_admin());
DROP POLICY IF EXISTS mv_dono_ler ON network_sessions;
CREATE POLICY mv_dono_ler ON network_sessions FOR SELECT TO authenticated
    USING (device_id IN (SELECT d.id FROM devices d WHERE d.resident_id = mv_current_resident_id()));
