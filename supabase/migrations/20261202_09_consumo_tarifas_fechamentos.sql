-- =====================================================================
-- Consumo: medidores, leituras, tarifas e fechamentos (US-071 parcial, US-073, US-074)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 e 20261202_02 (invoice_items
-- ja aceita os tipos energia, agua, rateio_areas e limpeza).
-- Faltam de US-071: iot_devices e iot_consumo_diario.
--
-- Nenhuma tarifa, taxa ou valor e definido aqui. A tarifa vigente e
-- cadastrada pelo administrador e copiada para cada fechamento: mudar a
-- tarifa nao altera mes fechado.
-- =====================================================================

-- Ponto de medicao: um medidor de energia ou agua de uma unidade (ou area comum)
CREATE TABLE IF NOT EXISTS iot_meter_points (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id    uuid NOT NULL REFERENCES rooms(id),
    kind       text NOT NULL CHECK (kind IN ('energia', 'agua')),
    label      text NOT NULL,
    unit       text NOT NULL,              -- kWh ou m3
    active     boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT iot_meter_points_unico UNIQUE (room_id, kind, label)
);

-- Leitura acumulada do medidor. Repetir a mesma leitura nao duplica.
CREATE TABLE IF NOT EXISTS iot_readings (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    point_id   uuid NOT NULL REFERENCES iot_meter_points(id) ON DELETE CASCADE,
    read_at    timestamptz NOT NULL,
    acumulado  numeric(14,3) NOT NULL CHECK (acumulado >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT iot_readings_unica UNIQUE (point_id, read_at)
);
CREATE INDEX IF NOT EXISTS iot_readings_ponto_data_idx ON iot_readings (point_id, read_at DESC);

-- Tarifa cadastrada pelo administrador (R$/kWh ou R$/m3)
CREATE TABLE IF NOT EXISTS utility_tariffs (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        text NOT NULL CHECK (kind IN ('energia', 'agua')),
    valor_unit  numeric(10,4) NOT NULL CHECK (valor_unit >= 0),
    valid_from  date NOT NULL,
    created_by  uuid REFERENCES residents(id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT utility_tariffs_unica UNIQUE (kind, valid_from)
);

-- Fechamento mensal por ponto: guarda leituras, consumo e a tarifa usada
CREATE TABLE IF NOT EXISTS utility_closings (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    point_id        uuid NOT NULL REFERENCES iot_meter_points(id),
    reference_month date NOT NULL,
    leitura_inicial numeric(14,3),
    leitura_final   numeric(14,3),
    consumo         numeric(14,3) NOT NULL DEFAULT 0 CHECK (consumo >= 0),
    estimado        boolean NOT NULL DEFAULT false,
    tarifa_id       uuid REFERENCES utility_tariffs(id),
    tarifa_usada    numeric(10,4) NOT NULL,
    valor           numeric(10,2) NOT NULL CHECK (valor >= 0),
    closed_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT utility_closings_mes_dia_um CHECK (reference_month = date_trunc('month', reference_month)::date),
    CONSTRAINT utility_closings_unico UNIQUE (point_id, reference_month)
);

-- Mes fechado nao muda
CREATE OR REPLACE FUNCTION mv_closings_imutavel() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Fechamento de consumo nao pode ser alterado nem apagado.'
        USING ERRCODE = 'insufficient_privilege';
END $$;

DROP TRIGGER IF EXISTS trg_utility_closings_imutavel ON utility_closings;
CREATE TRIGGER trg_utility_closings_imutavel
    BEFORE UPDATE OR DELETE ON utility_closings
    FOR EACH ROW EXECUTE FUNCTION mv_closings_imutavel();

-- ---------------------------------------------------------------------
-- RLS: servidor escreve; admin le tudo; unidade le so os seus pontos
-- ---------------------------------------------------------------------
ALTER TABLE iot_meter_points ENABLE ROW LEVEL SECURITY;
ALTER TABLE iot_readings     ENABLE ROW LEVEL SECURITY;
ALTER TABLE utility_tariffs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE utility_closings ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON iot_meter_points, iot_readings, utility_tariffs, utility_closings FROM anon;
REVOKE ALL ON iot_meter_points, iot_readings, utility_tariffs, utility_closings FROM authenticated;
GRANT SELECT ON iot_meter_points, iot_readings, utility_tariffs, utility_closings TO authenticated;
GRANT ALL ON iot_meter_points, iot_readings, utility_tariffs, utility_closings TO service_role;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['iot_meter_points', 'iot_readings', 'utility_tariffs', 'utility_closings']
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS mv_admin_ler ON %I', t);
        EXECUTE format('CREATE POLICY mv_admin_ler ON %I FOR SELECT TO authenticated USING (mv_is_admin())', t);
    END LOOP;
END $$;

DROP POLICY IF EXISTS mv_unidade_ler ON iot_meter_points;
CREATE POLICY mv_unidade_ler ON iot_meter_points FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid()));

DROP POLICY IF EXISTS mv_unidade_ler ON iot_readings;
CREATE POLICY mv_unidade_ler ON iot_readings FOR SELECT TO authenticated
    USING (point_id IN (
        SELECT p.id FROM iot_meter_points p
        WHERE p.room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid())
    ));

DROP POLICY IF EXISTS mv_unidade_ler ON utility_closings;
CREATE POLICY mv_unidade_ler ON utility_closings FOR SELECT TO authenticated
    USING (point_id IN (
        SELECT p.id FROM iot_meter_points p
        WHERE p.room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid())
    ));

