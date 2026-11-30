-- =====================================================================
-- IOT AGUA-CONSUMO (rev. A) - PARTE ESPECIFICA DA AGUA
-- Referencia: iot/_comum/medicao-por-unidade.md, iot/agua-consumo/docs/
-- =====================================================================
-- ESCRITA PARA REVISAO. NAO FOI APLICADA.
--
-- DEPENDE DE
--   - 20261125_fase1_01_seguranca_unidades_regulamento.sql (mv_is_admin,
--     mv_current_resident_id, residents.room_id).
--   - 20261201_iot_energia.sql, que cria as tabelas comuns de medicao
--     (iot_devices, iot_meter_points, iot_readings, utility_tariffs,
--     utility_closings). Este arquivo para com erro se elas nao existirem.
--
-- ANTES DE RODAR
--   Ajuste o SET search_path abaixo para o mesmo schema usado na fase 1
--   e na migracao de energia (public ou custom_moronavila).
--
-- O QUE CRIA (so coisas da agua; nada nas tabelas comuns e alterado)
--   - iot_agua_hidrometros: dados do hidrometro de cada ponto de agua
--     (pulsos por litro da estrela lida pelo sensor optico, data da
--     calibracao, modelo, numero de serie, mostrador na instalacao).
--   - iot_agua_leituras_manuais: leitura do mostrador mecanico lancada pelo
--     administrador no fechamento do mes, para corrigir diferencas
--     (ex.: placa sem bateria durante uma falta de energia longa).
--   - iot_agua_alertas: alertas de vazao continua de madrugada recebidos
--     no topico moronavila/agua-consumo/<id>/alerta.
--   - view iot_agua_divergencia: mostrador x placa na data da leitura manual.
--   A correcao em si (ajuste no fechamento ou no mes seguinte) fica com a
--   rotina de fechamento comum; ver iot/agua-consumo/docs/integracao.md.
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se o diagnostico indicar

-- ---------------------------------------------------------------------
-- 0. Dependencias
-- ---------------------------------------------------------------------
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['residents', 'rooms', 'iot_devices', 'iot_meter_points',
                             'iot_readings', 'utility_closings'] LOOP
        IF to_regclass(t) IS NULL THEN
            RAISE EXCEPTION 'Tabela % nao existe no schema %. Rode antes a fase 1 e 20261201_iot_energia.sql.',
                t, current_schema();
        END IF;
    END LOOP;
    IF to_regprocedure('mv_is_admin()') IS NULL OR to_regprocedure('mv_current_resident_id()') IS NULL THEN
        RAISE EXCEPTION 'Funcoes mv_is_admin/mv_current_resident_id nao existem. Rode antes a fase 1.';
    END IF;
END $$;

-- ---------------------------------------------------------------------
-- 1. Tabelas (o tipo de point_id segue o de iot_meter_points.id, que e
--    definido pela migracao de energia)
-- ---------------------------------------------------------------------
DO $$
DECLARE
    tipo_ponto text;
BEGIN
    SELECT format_type(a.atttypid, a.atttypmod) INTO tipo_ponto
      FROM pg_attribute a
     WHERE a.attrelid = to_regclass('iot_meter_points') AND a.attname = 'id' AND NOT a.attisdropped;
    IF tipo_ponto IS NULL THEN
        RAISE EXCEPTION 'iot_meter_points.id nao encontrado';
    END IF;

    EXECUTE format($f$
        CREATE TABLE IF NOT EXISTS iot_agua_hidrometros (
            point_id              %1$s PRIMARY KEY REFERENCES iot_meter_points(id) ON DELETE CASCADE,
            pulsos_por_litro      numeric(12,4) NOT NULL DEFAULT 10 CHECK (pulsos_por_litro > 0),
            calibrado_em          timestamptz,            -- ultima calibracao com volume conhecido
            modelo                text,
            numero_serie          text,
            diametro              text DEFAULT '3/4"',
            mostrador_instalacao  numeric(12,3),          -- m3 no mostrador quando a placa foi ligada
            instalado_em          timestamptz,
            observacao            text,
            atualizado_em         timestamptz NOT NULL DEFAULT now()
        )$f$, tipo_ponto);

    EXECUTE format($f$
        CREATE TABLE IF NOT EXISTS iot_agua_leituras_manuais (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            point_id              %1$s NOT NULL REFERENCES iot_meter_points(id) ON DELETE CASCADE,
            competencia           date NOT NULL,          -- primeiro dia do mes de referencia
            lido_em               timestamptz NOT NULL,
            mostrador_m3          numeric(12,3) NOT NULL CHECK (mostrador_m3 >= 0),
            placa_litros          numeric(14,3),          -- acumulado da placa mais proximo de lido_em (preenchido pelo sistema)
            foto_url              text,
            observacao            text,
            lancado_por           uuid DEFAULT auth.uid(),
            criado_em             timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT iot_agua_manual_competencia_dia1 CHECK (extract(day FROM competencia) = 1),
            CONSTRAINT iot_agua_manual_unica UNIQUE (point_id, competencia)
        )$f$, tipo_ponto);

    EXECUTE format($f$
        CREATE TABLE IF NOT EXISTS iot_agua_alertas (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            point_id              %1$s REFERENCES iot_meter_points(id) ON DELETE SET NULL,
            device_mqtt_id        text NOT NULL,          -- <id> do topico (6 hex do MAC)
            canal                 smallint NOT NULL CHECK (canal BETWEEN 1 AND 8),
            tipo                  text NOT NULL DEFAULT 'vazamento' CHECK (tipo IN ('vazamento')),
            inicio                timestamptz NOT NULL,
            fim                   timestamptz,
            intervalos_seguidos   smallint,
            intervalo_min         smallint,
            acumulado_litros      numeric(14,3),
            payload               jsonb,
            reconhecido_por       uuid,
            reconhecido_em        timestamptz,
            criado_em             timestamptz NOT NULL DEFAULT now()
        )$f$, tipo_ponto);
END $$;

CREATE INDEX IF NOT EXISTS iot_agua_manual_point_idx ON iot_agua_leituras_manuais (point_id, lido_em DESC);
CREATE INDEX IF NOT EXISTS iot_agua_alertas_point_idx ON iot_agua_alertas (point_id, inicio DESC);
CREATE INDEX IF NOT EXISTS iot_agua_alertas_abertos_idx ON iot_agua_alertas (inicio) WHERE fim IS NULL;

-- ---------------------------------------------------------------------
-- 2. Divergencia mostrador x placa (litros). Positivo = o mostrador andou
--    mais que a placa (pulsos perdidos). Referencia: a primeira leitura
--    manual do ponto (ou o mostrador da instalacao).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW iot_agua_divergencia
WITH (security_invoker = true) AS
SELECT m.id,
       m.point_id,
       m.competencia,
       m.lido_em,
       m.mostrador_m3,
       m.placa_litros,
       (m.mostrador_m3 - coalesce(h.mostrador_instalacao, 0)) * 1000 AS mostrador_desde_instalacao_litros,
       (m.mostrador_m3 - coalesce(h.mostrador_instalacao, 0)) * 1000 - m.placa_litros AS diferenca_litros
  FROM iot_agua_leituras_manuais m
  LEFT JOIN iot_agua_hidrometros h ON h.point_id = m.point_id;

-- ---------------------------------------------------------------------
-- 3. RLS: administrador tudo; morador le o que e do proprio quarto.
--    O agente local grava alertas com a chave de servico (ignora RLS).
-- ---------------------------------------------------------------------
ALTER TABLE iot_agua_hidrometros ENABLE ROW LEVEL SECURITY;
ALTER TABLE iot_agua_leituras_manuais ENABLE ROW LEVEL SECURITY;
ALTER TABLE iot_agua_alertas ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['iot_agua_hidrometros', 'iot_agua_leituras_manuais', 'iot_agua_alertas'] LOOP
        EXECUTE format('DROP POLICY IF EXISTS mv_admin_tudo ON %I', t);
        EXECUTE format('CREATE POLICY mv_admin_tudo ON %I FOR ALL TO authenticated '
                       'USING (mv_is_admin()) WITH CHECK (mv_is_admin())', t);
        EXECUTE format('DROP POLICY IF EXISTS mv_proprio_ler ON %I', t);
        EXECUTE format('CREATE POLICY mv_proprio_ler ON %I FOR SELECT TO authenticated USING ('
                       'point_id IN (SELECT p.id FROM iot_meter_points p '
                       'JOIN residents r ON r.room_id = p.room_id '
                       'WHERE r.id = mv_current_resident_id()))', t);
    END LOOP;
END $$;

COMMIT;
