-- =====================================================================
-- Seguranca: comandos do agente local e ocorrencia a partir de evento (US-053, US-055, US-059)
-- =====================================================================
-- NAO APLICADA. Depende de 20261202_08_cameras_ocorrencias.sql.
-- =====================================================================

-- Fila de comandos para o agente local. Hoje so "remover_pessoa": gerada na saida
-- do morador; o agente confirma (ack) quando tirar a pessoa do reconhecimento.
CREATE TABLE IF NOT EXISTS security_commands (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        text NOT NULL CHECK (kind IN ('remover_pessoa')),
    person_type text NOT NULL CHECK (person_type IN ('morador', 'visitante')),
    person_id   uuid NOT NULL,
    status      text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'concluido')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    done_at     timestamptz
);
CREATE INDEX IF NOT EXISTS security_commands_pendentes_idx ON security_commands (created_at) WHERE status = 'pendente';

ALTER TABLE security_commands ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON security_commands FROM anon;
REVOKE ALL ON security_commands FROM authenticated;
GRANT SELECT ON security_commands TO authenticated;
GRANT ALL ON security_commands TO service_role;

DROP POLICY IF EXISTS mv_admin_ler ON security_commands;
CREATE POLICY mv_admin_ler ON security_commands FOR SELECT TO authenticated USING (mv_is_admin());

-- A ocorrencia guarda de qual evento nasceu
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS access_event_id   uuid REFERENCES access_events(id);
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS presence_event_id uuid REFERENCES presence_events(id);
