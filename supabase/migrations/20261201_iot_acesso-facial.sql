-- =====================================================================
-- IOT / ACESSO FACIAL - access_events (passagens no corredor de acesso)
-- PRD: RF-50..54 (rosto), RF-40/44 (visitantes), rotas /api/seguranca/*
-- =====================================================================
-- ESCRITO PARA REVISAO. NAO FOI APLICADO.
--
-- ANTES DE RODAR
--   1. Mesmo criterio da migracao 20261125_fase1_01_seguranca_unidades_regulamento.sql:
--      ajuste o SET LOCAL search_path abaixo para o schema onde "residents"
--      e uma TABELA (public ou custom_moronavila, conforme o diagnostico
--      20261125_fase1_00_diagnostico.sql).
--   2. Rode depois da fase 1 (usa mv_is_admin() e mv_current_resident_id()
--      nas politicas; sem elas, a tabela fica so com acesso do servidor).
--   3. Faca backup antes de aplicar em producao.
--
-- O QUE FAZ
--   - Cria access_events: uma linha por passagem registrada pelo agente local.
--     O id vem do agente (uuid fixo por evento), entao reenviar o mesmo evento
--     nao duplica (INSERT ... ON CONFLICT (id) DO NOTHING na rota).
--   - Campos alem do PRD: confianca, camera (primeira camera que viu a pessoa),
--     cameras (todas), confirmado (duas cameras do mesmo sentido em ate 60 s).
--   - Nao altera nenhuma tabela existente.
--   - Visitantes: a tabela de visitantes ainda nao existe no schema atual.
--     visitor_id fica sem chave estrangeira; se "visitors" existir quando
--     esta migracao rodar, a chave e criada.
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se o diagnostico indicar

DO $$
BEGIN
    IF to_regclass('residents') IS NULL THEN
        RAISE EXCEPTION 'residents nao existe no schema %. Ajuste o search_path.', current_schema();
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS access_events (
    id             uuid PRIMARY KEY,                       -- gerado pelo agente (idempotencia)
    pessoa_tipo    text CHECK (pessoa_tipo IN ('residente', 'visitante')),  -- NULL = nao identificado
    resident_id    uuid REFERENCES residents(id) ON DELETE SET NULL,
    visitor_id     uuid,                                   -- FK abaixo, se "visitors" existir
    ponto          text NOT NULL DEFAULT 'corredor',
    sentido        text NOT NULL CHECK (sentido IN ('entrada', 'saida')),
    ocorrido_em    timestamptz NOT NULL,                   -- primeira vez que a pessoa foi vista
    camera         text NOT NULL CHECK (camera IN ('C1', 'C2', 'C3', 'C4')),
    cameras        text[] NOT NULL DEFAULT '{}',
    confianca      numeric(4,3) CHECK (confianca BETWEEN 0 AND 1),
    confirmado     boolean NOT NULL DEFAULT false,         -- true = duas cameras em ate 60 s
    classificacao  text NOT NULL CHECK (classificacao IN (
                       'residente_ativo', 'visitante_no_dia', 'visitante_fora_do_dia',
                       'ex_residente_bloqueado', 'nao_identificado')),
    alerta         boolean NOT NULL DEFAULT false,
    alerta_tratado_em timestamptz,
    observacao     text,
    imagem_path    text,                                   -- armazenamento privado; prazo de guarda a definir
    criado_em      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT access_events_uma_pessoa CHECK (
        (resident_id IS NULL OR visitor_id IS NULL)
        AND (pessoa_tipo IS NOT NULL OR (resident_id IS NULL AND visitor_id IS NULL))
    )
);

CREATE INDEX IF NOT EXISTS access_events_ocorrido_idx ON access_events (ocorrido_em DESC);
CREATE INDEX IF NOT EXISTS access_events_resident_idx ON access_events (resident_id, ocorrido_em DESC)
    WHERE resident_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS access_events_visitor_idx ON access_events (visitor_id, ocorrido_em DESC)
    WHERE visitor_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS access_events_alerta_idx ON access_events (ocorrido_em DESC)
    WHERE alerta AND alerta_tratado_em IS NULL;

-- Chave estrangeira para visitantes, so se a tabela ja existir.
DO $$
BEGIN
    IF to_regclass('visitors') IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'access_events_visitor_fk') THEN
        ALTER TABLE access_events
            ADD CONSTRAINT access_events_visitor_fk
            FOREIGN KEY (visitor_id) REFERENCES visitors(id) ON DELETE SET NULL;
    END IF;
END $$;

-- ---------------------------------------------------------------------
-- RLS: o servidor (service_role) grava; administrador le tudo; morador
-- le so as proprias passagens. Anonimo nao le nada.
-- ---------------------------------------------------------------------
ALTER TABLE access_events ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF to_regprocedure('mv_is_admin()') IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM pg_policies
                        WHERE tablename = 'access_events' AND policyname = 'access_events_admin_select') THEN
        CREATE POLICY access_events_admin_select ON access_events
            FOR SELECT TO authenticated USING (mv_is_admin());
        CREATE POLICY access_events_admin_update ON access_events
            FOR UPDATE TO authenticated USING (mv_is_admin()) WITH CHECK (mv_is_admin());
    END IF;
    IF to_regprocedure('mv_current_resident_id()') IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM pg_policies
                        WHERE tablename = 'access_events' AND policyname = 'access_events_morador_select') THEN
        CREATE POLICY access_events_morador_select ON access_events
            FOR SELECT TO authenticated USING (resident_id = mv_current_resident_id());
    END IF;
END $$;

COMMENT ON TABLE access_events IS
    'Passagens no corredor de acesso, registradas pelo agente local via POST /api/seguranca/eventos.';
COMMENT ON COLUMN access_events.confirmado IS
    'true quando as duas cameras do mesmo sentido reconheceram a mesma pessoa em ate 60 s; false = provavel.';

COMMIT;
