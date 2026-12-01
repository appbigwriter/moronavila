-- =====================================================================
-- Rede: bloqueio com motivo, aparelho de visitante e situacao dos links (US-040, US-043, US-048)
-- =====================================================================
-- NAO APLICADA. Depende de 20261202_04_rede_autocadastro.sql e 20261202_06.
-- =====================================================================

-- 1. Motivo do bloqueio do aparelho (o painel exige o motivo)
ALTER TABLE devices ADD COLUMN IF NOT EXISTS motivo_bloqueio text;

-- 2. Aparelho cadastrado pelo principal para um visitante tem origem propria
ALTER TABLE devices DROP CONSTRAINT IF EXISTS devices_origem_check;
ALTER TABLE devices ADD CONSTRAINT devices_origem_check
    CHECK (origem IN ('manual', 'autocadastro', 'admin', 'visitante'));

-- 3. Situacao dos links de internet, atualizada pelos alertas do roteador (US-042)
CREATE TABLE IF NOT EXISTS network_links (
    name       text PRIMARY KEY,
    status     text NOT NULL DEFAULT 'no_ar' CHECK (status IN ('no_ar', 'fora_do_ar')),
    changed_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE network_links ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON network_links FROM anon;
REVOKE ALL ON network_links FROM authenticated;
GRANT SELECT ON network_links TO authenticated;
GRANT ALL ON network_links TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON network_links;
CREATE POLICY mv_admin_ler ON network_links FOR SELECT TO authenticated USING (mv_is_admin());
