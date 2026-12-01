-- =====================================================================
-- IOT - VISUALIZACAO DO CONSUMO (energia e agua): VIEWS DE CONSULTA
-- Incremental sobre 20261201_iot_energia.sql. NAO APLICADA. Escrita para revisao.
--
-- ANTES DE RODAR
--   1. Aplique 20261201_iot_energia.sql (cria iot_readings, iot_meter_points,
--      iot_devices, utility_closings).
--   2. Ajuste o SET search_path para o MESMO schema usado nela.
--
-- O QUE CRIA (todas WITH (security_invoker = true): a RLS das tabelas vale
-- para quem consulta; morador ve so a propria unidade, administrador ve tudo)
--   iot_consumo_diario        consumo por ponto e por dia (America/Sao_Paulo)
--   iot_consumo_mensal        consumo por unidade e mes, com variacao sobre o mes anterior
--   iot_dispositivos_status   placa, ultimo contato e se esta sem contato ha mais de 1 hora
--
-- Tudo idempotente (CREATE OR REPLACE / IF NOT EXISTS).
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se o diagnostico indicar

DO $$
BEGIN
    IF to_regclass('iot_readings') IS NULL OR to_regclass('iot_meter_points') IS NULL
       OR to_regclass('iot_devices') IS NULL OR to_regclass('utility_closings') IS NULL THEN
        RAISE EXCEPTION 'Rode antes 20261201_iot_energia.sql (schema atual: %).', current_schema();
    END IF;
END $$;

-- ---------------------------------------------------------------------
-- 1. Consumo diario por ponto
--    Para cada leitura, o consumo e a diferenca para a leitura anterior do
--    mesmo ponto, atribuido ao dia da leitura mais nova. Se o total diminuiu
--    (placa trocada ou reset), o valor novo e o que a placa nova ja contou,
--    nunca um consumo negativo (mesma regra de mv_consumo_periodo). A primeira
--    leitura de um ponto nao tem anterior e fica de fora.
--    `leituras` baixo num dia indica placa sem sinal; o relatorio nao estima.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW iot_consumo_diario WITH (security_invoker = true) AS
WITH delta AS (
    SELECT r.point_id,
           r.lido_em,
           CASE WHEN r.valor_acumulado >= lag(r.valor_acumulado) OVER w
                THEN r.valor_acumulado - lag(r.valor_acumulado) OVER w
                ELSE r.valor_acumulado END AS consumo,
           lag(r.valor_acumulado) OVER w IS NOT NULL AS tem_anterior,
           r.valor_acumulado < lag(r.valor_acumulado) OVER w AS houve_reset
      FROM iot_readings r
    WINDOW w AS (PARTITION BY r.point_id ORDER BY r.lido_em)
)
SELECT d.point_id,
       p.room_id,
       p.grandeza,
       (d.lido_em AT TIME ZONE 'America/Sao_Paulo')::date AS dia,
       round(sum(d.consumo), 3) AS consumo,
       count(*) AS leituras,
       bool_or(d.houve_reset) AS houve_reset
  FROM delta d
  JOIN iot_meter_points p ON p.id = d.point_id
 WHERE d.tem_anterior
 GROUP BY d.point_id, p.room_id, p.grandeza, (d.lido_em AT TIME ZONE 'America/Sao_Paulo')::date;

COMMENT ON VIEW iot_consumo_diario IS
    'Consumo (kWh ou litros) por ponto e dia de Brasilia, a partir das diferencas de iot_readings.';

-- ---------------------------------------------------------------------
-- 2. Consumo mensal por unidade (dos fechamentos) com variacao
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW iot_consumo_mensal WITH (security_invoker = true) AS
WITH mes AS (
    SELECT uc.room_id, uc.competencia, uc.servico,
           sum(uc.consumo) AS consumo,
           sum(uc.valor) AS valor,
           bool_or(uc.estimado) AS estimado
      FROM utility_closings uc
     GROUP BY uc.room_id, uc.competencia, uc.servico
)
SELECT m.room_id, m.competencia, m.servico, m.consumo, m.valor, m.estimado,
       lag(m.consumo) OVER w AS consumo_mes_anterior,
       CASE WHEN lag(m.consumo) OVER w > 0
            THEN round((m.consumo - lag(m.consumo) OVER w) / lag(m.consumo) OVER w * 100, 1)
       END AS variacao_percentual
  FROM mes m
WINDOW w AS (PARTITION BY m.room_id, m.servico ORDER BY m.competencia);

COMMENT ON VIEW iot_consumo_mensal IS
    'Fechamento mensal somado por unidade e servico, com variacao percentual sobre o mes anterior (NULL se nao havia consumo antes).';

-- ---------------------------------------------------------------------
-- 3. Situacao das placas (painel do administrador)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW iot_dispositivos_status WITH (security_invoker = true) AS
SELECT d.id, d.tipo, d.codigo, d.nome, d.local, d.status, d.firmware, d.ultimo_contato,
       CASE WHEN d.ultimo_contato IS NULL THEN NULL
            ELSE round(extract(epoch FROM (now() - d.ultimo_contato)) / 60) END AS minutos_sem_contato,
       d.status = 'ativo' AND (d.ultimo_contato IS NULL OR now() - d.ultimo_contato > interval '1 hour') AS sem_contato,
       (SELECT count(*) FROM iot_meter_points p WHERE p.device_id = d.id AND p.ativo_ate IS NULL) AS pontos_ativos
  FROM iot_devices d;

COMMENT ON VIEW iot_dispositivos_status IS
    'Placa com minutos desde o ultimo contato; sem_contato = ativa e calada ha mais de 1 hora (regra de medicao-por-unidade.md).';

-- consultas por ponto e instante usam o indice que ja existe (iot_readings_point_tempo)

REVOKE ALL ON iot_consumo_diario, iot_consumo_mensal, iot_dispositivos_status FROM anon;

COMMIT;
