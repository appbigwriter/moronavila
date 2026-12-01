-- =====================================================================
-- Cameras, acessos, presenca e ocorrencias (US-054, US-056, US-058, US-059)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 e 20261202_06 (visitors).
-- So estrutura. Nenhum valor de multa e prazo de contestacao e definido
-- aqui: dependem de P-3 (US-060) e da tabela unica de multas (US-070).
-- Escrita: so o servidor. O navegador apenas le, e cada morador ve so a
-- propria unidade.
-- =====================================================================

CREATE TABLE IF NOT EXISTS security_areas (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name       text NOT NULL UNIQUE,
    camera_ref text,                      -- nome da camera no Frigate
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Entradas e saidas pelas portas
CREATE TABLE IF NOT EXISTS access_events (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id    text UNIQUE,              -- id do agente: reenvio nao duplica
    resident_id uuid REFERENCES residents(id),
    visitor_id  uuid REFERENCES visitors(id),
    door        text NOT NULL,
    direction   text NOT NULL CHECK (direction IN ('entrada', 'saida')),
    method      text NOT NULL DEFAULT 'rosto' CHECK (method IN ('rosto', 'tag', 'manual')),
    identified  boolean NOT NULL DEFAULT true,
    snapshot_path text,                   -- bucket privado de evidencias
    occurred_at timestamptz NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT access_events_um_dono CHECK (num_nonnulls(resident_id, visitor_id) <= 1)
);
CREATE INDEX IF NOT EXISTS access_events_data_idx ON access_events (occurred_at DESC);
CREATE INDEX IF NOT EXISTS access_events_morador_idx ON access_events (resident_id, occurred_at DESC);

-- Presenca por area
CREATE TABLE IF NOT EXISTS presence_events (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id    text UNIQUE,
    area_id     uuid NOT NULL REFERENCES security_areas(id),
    resident_id uuid REFERENCES residents(id),
    visitor_id  uuid REFERENCES visitors(id),
    identified  boolean NOT NULL DEFAULT true,
    snapshot_path text,
    occurred_at timestamptz NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT presence_events_um_dono CHECK (num_nonnulls(resident_id, visitor_id) <= 1)
);
CREATE INDEX IF NOT EXISTS presence_events_area_idx ON presence_events (area_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS presence_events_morador_idx ON presence_events (resident_id, occurred_at DESC);

-- Ocorrencias: ligadas a uma unidade (infracao de visitante cai na unidade que o recebeu)
CREATE TABLE IF NOT EXISTS incidents (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id     uuid NOT NULL REFERENCES rooms(id),
    resident_id uuid REFERENCES residents(id),
    visitor_id  uuid REFERENCES visitors(id),
    rule_ref    text,                     -- regra do regulamento (texto livre ate US-070)
    description text NOT NULL,
    occurred_at timestamptz NOT NULL,
    status      text NOT NULL DEFAULT 'aberta'
                CHECK (status IN ('aberta', 'em_contestacao', 'confirmada', 'arquivada')),
    opened_by   uuid REFERENCES residents(id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS incidents_room_idx ON incidents (room_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS incident_evidence (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    kind        text NOT NULL CHECK (kind IN ('imagem', 'video')),
    storage_path text NOT NULL,           -- bucket privado "evidencias"
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS incident_evidence_incident_idx ON incident_evidence (incident_id);

-- Bucket privado das imagens e trechos de video
INSERT INTO storage.buckets (id, name, public)
VALUES ('evidencias', 'evidencias', false)
ON CONFLICT (id) DO UPDATE SET public = false;

-- ---------------------------------------------------------------------
-- RLS
-- ---------------------------------------------------------------------
ALTER TABLE security_areas    ENABLE ROW LEVEL SECURITY;
ALTER TABLE access_events     ENABLE ROW LEVEL SECURITY;
ALTER TABLE presence_events   ENABLE ROW LEVEL SECURITY;
ALTER TABLE incidents         ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_evidence ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON security_areas, access_events, presence_events, incidents, incident_evidence FROM anon;
REVOKE ALL ON security_areas, access_events, presence_events, incidents, incident_evidence FROM authenticated;
GRANT SELECT ON security_areas, access_events, presence_events, incidents, incident_evidence TO authenticated;
GRANT ALL ON security_areas, access_events, presence_events, incidents, incident_evidence TO service_role;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['security_areas', 'access_events', 'presence_events', 'incidents', 'incident_evidence']
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS mv_admin_ler ON %I', t);
        EXECUTE format('CREATE POLICY mv_admin_ler ON %I FOR SELECT TO authenticated USING (mv_is_admin())', t);
    END LOOP;
END $$;

-- Morador ve so as ocorrencias da propria unidade (e as evidencias delas)
DROP POLICY IF EXISTS mv_unidade_ler ON incidents;
CREATE POLICY mv_unidade_ler ON incidents FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid()));

DROP POLICY IF EXISTS mv_unidade_ler ON incident_evidence;
CREATE POLICY mv_unidade_ler ON incident_evidence FOR SELECT TO authenticated
    USING (incident_id IN (
        SELECT i.id FROM incidents i
        WHERE i.room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid())
    ));
