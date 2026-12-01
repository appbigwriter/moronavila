-- =====================================================================
-- Faturas: tipo (entrada, mensal, saida), devolucao e item de dano (US-017, US-018, US-019, US-023)
-- =====================================================================
-- NAO APLICADA. Depende de 20261202_02_cobranca_base.sql e 20261202_03.
-- So estrutura: nenhum valor, prazo ou taxa e definido aqui. Os valores
-- vem de rooms.price_one/price_two e de rental_conditions.
-- =====================================================================

-- 1. Tipo da fatura. A de entrada e a de saida convivem com a mensal do mesmo mes.
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'mensal';
DO $$ BEGIN
    ALTER TABLE invoices ADD CONSTRAINT invoices_kind_check CHECK (kind IN ('entrada', 'mensal', 'saida'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- 2. Na saida o que sobra da caucao volta ao morador: fica registrado, nao e cobranca
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS devolucao numeric(10,2) NOT NULL DEFAULT 0 CHECK (devolucao >= 0);

-- 3. Uma mensal por unidade e mes (rotina repetida nao duplica); entrada e saida tem o proprio indice
DROP INDEX IF EXISTS invoices_unidade_mes_unico;
CREATE UNIQUE INDEX IF NOT EXISTS invoices_unidade_mes_tipo_unico
    ON invoices (room_id, reference_month, kind) WHERE status <> 'cancelada';

-- 4. Item de dano (a saida desconta danos da caucao)
DO $$
BEGIN
    ALTER TABLE invoice_items DROP CONSTRAINT IF EXISTS invoice_items_tipo_check;
    ALTER TABLE invoice_items ADD CONSTRAINT invoice_items_tipo_check
        CHECK (tipo IN ('aluguel', 'caucao', 'ajuste', 'multa', 'dano',
                        'energia', 'agua', 'rateio_areas', 'limpeza'));
END $$;

-- 5. Credito (caucao devolvida) entra como item de valor negativo; o total da fatura nunca fica negativo
-- (a CHECK de invoices.total ja existe na migracao 02).

-- 6. Quem emitiu e o que foi pedido no Asaas
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES residents(id);
