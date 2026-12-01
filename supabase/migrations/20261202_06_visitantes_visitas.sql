-- =====================================================================
-- Visitantes e visitas (US-034 parte visitante, US-044, US-046, US-048)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 e 20261202_04.
--
-- Limites aplicados no banco:
--   - 2 visitantes ativos por unidade;
--   - 1 visitante por dia por unidade;
--   - 2 dias de visita por semana por unidade (versao do site).
-- ATENCAO: P-4 do PRD ainda nao decidiu entre "2 dias por semana" e
-- "2 noites de pernoite". O valor esta em mv_limite_dias_visita_semana()
-- para ser trocado num so lugar.
-- =====================================================================

CREATE TABLE IF NOT EXISTS visitors (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id       uuid NOT NULL REFERENCES rooms(id),
    registered_by uuid NOT NULL REFERENCES residents(id),
    name          text NOT NULL,
    document      text NOT NULL,
    phone         text,
    photo_path    text,                       -- caminho no bucket privado (US-051)
    status        text NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'inativo')),
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS visitors_room_idx ON visitors (room_id);

CREATE TABLE IF NOT EXISTS visits (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    visitor_id uuid NOT NULL REFERENCES visitors(id) ON DELETE CASCADE,
    room_id    uuid NOT NULL REFERENCES rooms(id),
    visit_date date NOT NULL,
    code_hash  text,                          -- codigo do dia (US-047), so o hash
    status     text NOT NULL DEFAULT 'agendada' CHECK (status IN ('agendada', 'realizada', 'cancelada')),
    created_by uuid REFERENCES residents(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS visits_room_data_idx ON visits (room_id, visit_date);

-- Um visitante por dia por unidade
CREATE UNIQUE INDEX IF NOT EXISTS visits_um_por_dia
    ON visits (room_id, visit_date) WHERE status <> 'cancelada';

-- ---------------------------------------------------------------------
-- Limites
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION mv_limite_dias_visita_semana() RETURNS int
LANGUAGE sql IMMUTABLE AS $$ SELECT 2 $$;

CREATE OR REPLACE FUNCTION mv_visitors_limite() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    IF NEW.status = 'ativo'
       AND (SELECT count(*) FROM visitors
             WHERE room_id = NEW.room_id AND status = 'ativo' AND id <> NEW.id) >= 2 THEN
        RAISE EXCEPTION 'A unidade ja tem 2 visitantes ativos.' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_visitors_limite ON visitors;
CREATE TRIGGER trg_visitors_limite
    BEFORE INSERT OR UPDATE OF status, room_id ON visitors
    FOR EACH ROW EXECUTE FUNCTION mv_visitors_limite();

CREATE OR REPLACE FUNCTION mv_visits_limite() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE
    v_room uuid;
    v_dias int;
BEGIN
    SELECT room_id INTO v_room FROM visitors WHERE id = NEW.visitor_id;
    IF v_room IS DISTINCT FROM NEW.room_id THEN
        RAISE EXCEPTION 'O visitante nao pertence a esta unidade.' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'cancelada' THEN
        RETURN NEW;
    END IF;
    SELECT count(DISTINCT visit_date) INTO v_dias
      FROM visits
     WHERE room_id = NEW.room_id
       AND status <> 'cancelada'
       AND id <> NEW.id
       AND visit_date <> NEW.visit_date
       AND date_trunc('week', visit_date) = date_trunc('week', NEW.visit_date);
    IF v_dias >= mv_limite_dias_visita_semana() THEN
        RAISE EXCEPTION 'A unidade ja usou os % dias de visita desta semana.', mv_limite_dias_visita_semana()
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_visits_limite ON visits;
CREATE TRIGGER trg_visits_limite
    BEFORE INSERT OR UPDATE OF visit_date, status, visitor_id ON visits
    FOR EACH ROW EXECUTE FUNCTION mv_visits_limite();

-- ---------------------------------------------------------------------
-- devices: dono e morador OU visitante, nunca os dois (US-034, US-048)
-- ---------------------------------------------------------------------
ALTER TABLE devices ADD COLUMN IF NOT EXISTS visitor_id uuid REFERENCES visitors(id) ON DELETE CASCADE;

DO $$ BEGIN
    ALTER TABLE devices ADD CONSTRAINT devices_um_dono
        CHECK (num_nonnulls(resident_id, visitor_id) = 1) NOT VALID;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Aparelho de morador nunca vira aparelho de visitante
CREATE OR REPLACE FUNCTION mv_devices_visitante_nao_morador() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    IF NEW.visitor_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM residents r
         WHERE mv_mac_normaliza(r.mac_address) = NEW.mac_address AND r.role = 'Morador'
    ) THEN
        RAISE EXCEPTION 'Este aparelho pertence a um morador e nao pode ser de visitante.'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_devices_visitante_nao_morador ON devices;
CREATE TRIGGER trg_devices_visitante_nao_morador
    BEFORE INSERT OR UPDATE OF mac_address, visitor_id ON devices
    FOR EACH ROW EXECUTE FUNCTION mv_devices_visitante_nao_morador();

-- ---------------------------------------------------------------------
-- RLS: leitura pela unidade e pelo admin; escrita so pelo servidor
-- ---------------------------------------------------------------------
ALTER TABLE visitors ENABLE ROW LEVEL SECURITY;
ALTER TABLE visits   ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON visitors, visits FROM anon;
REVOKE ALL ON visitors, visits FROM authenticated;
GRANT SELECT ON visitors, visits TO authenticated;
GRANT ALL ON visitors, visits TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON visitors;
CREATE POLICY mv_admin_ler ON visitors FOR SELECT TO authenticated USING (mv_is_admin());
DROP POLICY IF EXISTS mv_unidade_ler ON visitors;
CREATE POLICY mv_unidade_ler ON visitors FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid()));

DROP POLICY IF EXISTS mv_admin_ler ON visits;
CREATE POLICY mv_admin_ler ON visits FOR SELECT TO authenticated USING (mv_is_admin());
DROP POLICY IF EXISTS mv_unidade_ler ON visits;
CREATE POLICY mv_unidade_ler ON visits FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid()));
