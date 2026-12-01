-- =====================================================================
-- Cobranca (Asaas): cliente do morador e estrutura de faturas (US-014, US-015)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01_seguranca_unidades_regulamento.sql
-- (rooms, residents, mv_is_server, mv_is_admin, mv_current_resident_id).
--
-- So estrutura. Nenhum valor, prazo, juros, multa ou taxa e definido aqui:
-- tudo isso depende das decisoes do PRD (P-2, P-6, P-10) e entra depois,
-- nas rotinas de emissao.
--
-- Escrita: so o servidor (service_role). O navegador apenas le.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Cliente do Asaas no morador
-- ---------------------------------------------------------------------
ALTER TABLE residents ADD COLUMN IF NOT EXISTS asaas_customer_id text;
CREATE UNIQUE INDEX IF NOT EXISTS residents_asaas_customer_unico
    ON residents (asaas_customer_id) WHERE asaas_customer_id IS NOT NULL;

-- O morador nao escolhe o proprio cliente de cobranca
CREATE OR REPLACE FUNCTION mv_residents_protege_asaas() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        NEW.asaas_customer_id := NULL;
    ELSIF NEW.asaas_customer_id IS DISTINCT FROM OLD.asaas_customer_id THEN
        RAISE EXCEPTION 'Somente a administracao pode alterar o campo asaas_customer_id.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_protege_asaas ON residents;
CREATE TRIGGER trg_residents_protege_asaas
    BEFORE INSERT OR UPDATE ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_protege_asaas();

-- ---------------------------------------------------------------------
-- 2. Faturas: uma por unidade (room_id) e por mes, em nome do principal
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS invoices (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id          uuid NOT NULL REFERENCES rooms(id),
    resident_id      uuid NOT NULL REFERENCES residents(id),   -- cliente: o principal
    reference_month  date NOT NULL,                            -- sempre o dia 1 do mes
    status           text NOT NULL DEFAULT 'rascunho'
                     CHECK (status IN ('rascunho', 'emitida', 'paga', 'vencida', 'cancelada')),
    due_date         date,
    total            numeric(10,2) NOT NULL DEFAULT 0 CHECK (total >= 0),
    asaas_payment_id text,
    pix_qr_code      text,
    pix_copy_paste   text,
    pix_expires_at   timestamptz,
    issued_at        timestamptz,
    paid_at          timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT invoices_mes_dia_um CHECK (reference_month = date_trunc('month', reference_month)::date)
);

-- Rotina repetida nao duplica a fatura da unidade no mes
CREATE UNIQUE INDEX IF NOT EXISTS invoices_unidade_mes_unico
    ON invoices (room_id, reference_month) WHERE status <> 'cancelada';
CREATE UNIQUE INDEX IF NOT EXISTS invoices_asaas_payment_unico
    ON invoices (asaas_payment_id) WHERE asaas_payment_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS invoices_resident_idx ON invoices (resident_id);

-- ---------------------------------------------------------------------
-- 3. Itens da fatura
-- ---------------------------------------------------------------------
-- Tipos de consumo: energia, agua, rateio_areas, limpeza.
-- Tipos gerais da fatura: aluguel, caucao, ajuste, multa.
CREATE TABLE IF NOT EXISTS invoice_items (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_id     uuid NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    tipo           text NOT NULL
                   CHECK (tipo IN ('aluguel', 'caucao', 'ajuste', 'multa',
                                   'energia', 'agua', 'rateio_areas', 'limpeza')),
    descricao      text NOT NULL,
    quantidade     numeric(12,3) NOT NULL DEFAULT 1,
    valor_unitario numeric(10,2),
    valor          numeric(10,2) NOT NULL,
    detalhes       jsonb NOT NULL DEFAULT '{}'::jsonb,   -- leitura inicial/final, tarifa, dias etc.
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS invoice_items_invoice_idx ON invoice_items (invoice_id);

-- ---------------------------------------------------------------------
-- 4. Permissoes e RLS (desde a criacao)
-- ---------------------------------------------------------------------
ALTER TABLE invoices      ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_items ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON invoices, invoice_items FROM anon;
REVOKE ALL ON invoices, invoice_items FROM authenticated;
GRANT SELECT ON invoices, invoice_items TO authenticated;
GRANT ALL ON invoices, invoice_items TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON invoices;
CREATE POLICY mv_admin_ler ON invoices FOR SELECT TO authenticated
    USING (mv_is_admin());

-- Morador (principal ou segundo) le as faturas da propria unidade
DROP POLICY IF EXISTS mv_unidade_ler ON invoices;
CREATE POLICY mv_unidade_ler ON invoices FOR SELECT TO authenticated
    USING (room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid()));

DROP POLICY IF EXISTS mv_admin_ler ON invoice_items;
CREATE POLICY mv_admin_ler ON invoice_items FOR SELECT TO authenticated
    USING (mv_is_admin());

DROP POLICY IF EXISTS mv_unidade_ler ON invoice_items;
CREATE POLICY mv_unidade_ler ON invoice_items FOR SELECT TO authenticated
    USING (invoice_id IN (
        SELECT i.id FROM invoices i
        WHERE i.room_id IN (SELECT r.room_id FROM residents r WHERE r.auth_id = auth.uid())
    ));
