-- =====================================================================
-- Cobranca (Asaas): eventos do webhook e colunas de PIX em payments (US-014)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 e 20261202_02.
-- So estrutura; nenhum valor ou prazo e definido aqui.
-- =====================================================================

-- Colunas de PIX que a rota /api/payments/pix ja le e grava em payments
ALTER TABLE payments ADD COLUMN IF NOT EXISTS external_id     text;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS pix_qr_code     text;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS pix_copy_paste  text;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS expiration_date timestamptz;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS description     text;

CREATE UNIQUE INDEX IF NOT EXISTS payments_external_id_unico
    ON payments (external_id) WHERE external_id IS NOT NULL;

-- Eventos recebidos do Asaas: o id unico impede aplicar o mesmo evento duas vezes
CREATE TABLE IF NOT EXISTS webhook_events (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider    text NOT NULL DEFAULT 'asaas',
    event_id    text NOT NULL,
    event_type  text,
    payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
    received_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT webhook_events_evento_unico UNIQUE (event_id)
);

ALTER TABLE webhook_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON webhook_events FROM anon;
REVOKE ALL ON webhook_events FROM authenticated;
GRANT SELECT ON webhook_events TO authenticated;
GRANT ALL ON webhook_events TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON webhook_events;
CREATE POLICY mv_admin_ler ON webhook_events FOR SELECT TO authenticated
    USING (mv_is_admin());
