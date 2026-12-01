-- =====================================================================
-- Consumo: placas, consumo diario, comandos do agente e itens na fatura (US-071, US-072, US-075, US-078)
-- =====================================================================
-- NAO APLICADA. Depende de 20261202_09_consumo_tarifas_fechamentos.sql e 20261202_11_faturas_emissao.sql.
-- Nenhuma tarifa ou taxa e definida aqui.
-- =====================================================================

-- Placa IoT (ESP32) que le um ou mais medidores. A chave identifica a placa para o agente.
CREATE TABLE IF NOT EXISTS iot_devices (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    device_key   text NOT NULL UNIQUE,
    name         text NOT NULL,
    room_id      uuid REFERENCES rooms(id),
    firmware     text,
    last_seen_at timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- O ponto de medicao passa a apontar para a placa que o le
ALTER TABLE iot_meter_points ADD COLUMN IF NOT EXISTS iot_device_id uuid REFERENCES iot_devices(id);

-- Consumo por dia e ponto, recalculado a cada lote de leituras
CREATE TABLE IF NOT EXISTS iot_consumo_diario (
    point_id uuid NOT NULL REFERENCES iot_meter_points(id) ON DELETE CASCADE,
    dia      date NOT NULL,
    consumo  numeric(14,3) NOT NULL DEFAULT 0 CHECK (consumo >= 0),
    PRIMARY KEY (point_id, dia)
);

-- Comandos para o agente. Hoje so "ler_agora": pede uma leitura fora do horario.
CREATE TABLE IF NOT EXISTS iot_commands (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    point_id   uuid NOT NULL REFERENCES iot_meter_points(id) ON DELETE CASCADE,
    action     text NOT NULL CHECK (action IN ('ler_agora')),
    status     text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'concluido')),
    created_at timestamptz NOT NULL DEFAULT now(),
    done_at    timestamptz
);

-- Item de consumo na fatura aponta para o fechamento que o gerou. Um fechamento gera um item so.
ALTER TABLE invoice_items ADD COLUMN IF NOT EXISTS utility_closing_id uuid REFERENCES utility_closings(id);
CREATE UNIQUE INDEX IF NOT EXISTS invoice_items_fechamento_unico
    ON invoice_items (utility_closing_id) WHERE utility_closing_id IS NOT NULL;

-- ---------------------------------------------------------------------
-- RLS
-- ---------------------------------------------------------------------
ALTER TABLE iot_devices        ENABLE ROW LEVEL SECURITY;
ALTER TABLE iot_consumo_diario ENABLE ROW LEVEL SECURITY;
ALTER TABLE iot_commands       ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON iot_devices, iot_consumo_diario, iot_commands FROM anon;
REVOKE ALL ON iot_devices, iot_consumo_diario, iot_commands FROM authenticated;
GRANT SELECT ON iot_devices, iot_consumo_diario, iot_commands TO authenticated;
GRANT ALL ON iot_devices, iot_consumo_diario, iot_commands TO service_role;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['iot_devices', 'iot_consumo_diario', 'iot_commands']
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS mv_admin_ler ON %I', t);
        EXECUTE format('CREATE POLICY mv_admin_ler ON %I FOR SELECT TO authenticated USING (mv_is_admin())', t);
    END LOOP;
END $$;

-- A unidade ve o consumo diario dos proprios pontos (US-078)
DROP POLICY IF EXISTS mv_unidade_ler ON iot_consumo_diario;
CREATE POLICY mv_unidade_ler ON iot_consumo_diario FOR SELECT TO authenticated
    USING (point_id IN (
        SELECT p.id FROM iot_meter_points p
        WHERE p.room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid())
    ));

-- A tarifa vigente nao e dado pessoal: o morador precisa dela para ver o valor estimado
DROP POLICY IF EXISTS mv_logado_ler ON utility_tariffs;
CREATE POLICY mv_logado_ler ON utility_tariffs FOR SELECT TO authenticated USING (true);
