-- =====================================================================
-- IOT - CAIXAS-NIVEL: reservatorios, leituras de nivel, bombas e eventos
-- Projeto: iot/caixas-nivel (controlador de bombas rev. A)
-- Contrato MQTT: iot/caixas-nivel/docs/contrato-mqtt.md
-- =====================================================================
-- NAO APLICADA. Escrita para revisao.
--
-- ANTES DE RODAR
--   1. Mesmo criterio de schema da migracao
--      20261125_fase1_01_seguranca_unidades_regulamento.sql: ajuste o
--      SET search_path abaixo para o schema onde "rooms" e "residents" sao
--      TABELAS (public ou custom_moronavila).
--   2. As politicas de acesso usam mv_is_admin(), criada pela fase 1. Se a
--      fase 1 ainda nao foi aplicada, o bloco de RLS so liga o RLS e deixa
--      o acesso restrito ao servidor (service_role), sem politica para o app.
--   3. Esta migracao NAO altera tabelas existentes. So cria tabelas novas
--      (CREATE ... IF NOT EXISTS) e uma chave estrangeira para rooms, se
--      rooms existir.
--
-- QUEM GRAVA
--   O agente local (servidor de seguranca) assina o MQTT e grava pelo
--   sistema na VPS (POST /api/iot/leituras, service_role). O app so le.
--
-- O QUE CRIA
--   iot_reservatorios            8 caixas de servico, caixa R, cisternas A e B
--   iot_reservatorio_unidades    quais unidades (rooms) cada caixa abastece
--   iot_nivel_leituras           faixa nas caixas; nivel (% e litros) nas cisternas
--   iot_bombas                   B1..B4 com o ultimo estado conhecido
--   iot_bomba_eventos            liga/desliga/recusado, motivo, duracao, corrente, kWh
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se o diagnostico indicar

-- ---------------------------------------------------------------------
-- 1. Reservatorios
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS iot_reservatorios (
    id              text PRIMARY KEY,                 -- 'CX1'..'CX8', 'R', 'CA', 'CB'
    nome            text NOT NULL,
    tipo            text NOT NULL CHECK (tipo IN ('caixa_servico', 'caixa_reserva', 'cisterna')),
    volume_litros   numeric NOT NULL CHECK (volume_litros > 0),
    altura_cm       numeric,                          -- dimensoes (opcional)
    sensor          text NOT NULL,                    -- descricao do sensor instalado
    placa           text NOT NULL CHECK (placa IN ('cima', 'baixo')),
    entradas        text,                             -- entradas da placa (ex.: '1,2' = 30% e 90%)
    pontos_pct      numeric[],                        -- alturas dos sensores sem contato (ex.: {30,90})
    alerta_pct      numeric,                          -- limite de alerta
    ativo           boolean NOT NULL DEFAULT true,
    observacao      text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Unidades atendidas por caixa (requisitos: "o sistema guarda qual caixa
-- abastece quais unidades, para avisar quem fica sem agua").
CREATE TABLE IF NOT EXISTS iot_reservatorio_unidades (
    reservatorio_id text NOT NULL REFERENCES iot_reservatorios(id) ON DELETE CASCADE,
    room_id         uuid NOT NULL,
    PRIMARY KEY (reservatorio_id, room_id)
);

DO $$
BEGIN
    IF to_regclass('rooms') IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'iot_reservatorio_unidades_room_fk') THEN
        ALTER TABLE iot_reservatorio_unidades
            ADD CONSTRAINT iot_reservatorio_unidades_room_fk
            FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE;
    ELSIF to_regclass('rooms') IS NULL THEN
        RAISE NOTICE 'rooms nao existe neste schema: iot_reservatorio_unidades fica sem chave estrangeira.';
    END IF;
END $$;

INSERT INTO iot_reservatorios (id, nome, tipo, volume_litros, sensor, placa, entradas, pontos_pct, alerta_pct, observacao)
VALUES
    ('CX1', 'Caixa de servico 1', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '1,2',   '{30,90}', 30, NULL),
    ('CX2', 'Caixa de servico 2', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '3,4',   '{30,90}', 30, NULL),
    ('CX3', 'Caixa de servico 3', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '5,6',   '{30,90}', 30, NULL),
    ('CX4', 'Caixa de servico 4', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '7,8',   '{30,90}', 30, NULL),
    ('CX5', 'Caixa de servico 5', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '9,10',  '{30,90}', 30, NULL),
    ('CX6', 'Caixa de servico 6', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '11,12', '{30,90}', 30, NULL),
    ('CX7', 'Caixa de servico 7', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '13,14', '{30,90}', 30, NULL),
    ('CX8', 'Caixa de servico 8', 'caixa_servico', 1000, 'XKC-Y25 NPN x2', 'cima', '15,16', '{30,90}', 30, NULL),
    ('R',   'Caixa R (reserva do 3o andar)', 'caixa_reserva', 1000, 'XKC-Y25 NPN x3 + boia minima', 'cima', '17,18,19,20', '{15,60,95}', 15,
            'Recebe agua so das cisternas (B1); abastece as caixas de servico pela B4'),
    ('CA',  'Cisterna A', 'cisterna', 30000, 'transdutor 4-20 mA', 'baixo', 'AI1', NULL, 25, NULL),
    ('CB',  'Cisterna B', 'cisterna', 10000, 'transdutor 4-20 mA', 'baixo', 'AI2', NULL, 25, NULL)
ON CONFLICT (id) DO NOTHING;

-- ---------------------------------------------------------------------
-- 2. Leituras de nivel
-- ---------------------------------------------------------------------
-- Caixas: so a faixa (os sensores sao liga/desliga). Cisternas: % e litros.
CREATE TABLE IF NOT EXISTS iot_nivel_leituras (
    id              bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    reservatorio_id text NOT NULL REFERENCES iot_reservatorios(id),
    registrado_em   timestamptz NOT NULL DEFAULT now(),
    faixa           text CHECK (faixa IN ('baixa', 'normal', 'cheia', 'incoerente', 'desconhecida',
                                           'abaixo_15', '15_60', '60_95')),
    nivel_pct       numeric CHECK (nivel_pct BETWEEN 0 AND 100),
    litros          numeric CHECK (litros >= 0),
    corrente_ma     numeric,                          -- laco 4-20 mA (cisternas)
    valida          boolean NOT NULL DEFAULT true,    -- false: sensor em falha
    placa_id        text,                             -- 6 ultimos hex do MAC
    CONSTRAINT iot_nivel_leituras_tem_valor CHECK (faixa IS NOT NULL OR nivel_pct IS NOT NULL OR NOT valida)
);
CREATE INDEX IF NOT EXISTS iot_nivel_leituras_res_tempo
    ON iot_nivel_leituras (reservatorio_id, registrado_em DESC);

-- ---------------------------------------------------------------------
-- 3. Bombas
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS iot_bombas (
    id              text PRIMARY KEY CHECK (id IN ('B1', 'B2', 'B3', 'B4')),
    nome            text NOT NULL,
    funcao          text NOT NULL,
    potencia_cv     numeric,
    origem_id       text REFERENCES iot_reservatorios(id),
    destino_id      text REFERENCES iot_reservatorios(id),
    placa           text NOT NULL CHECK (placa IN ('cima', 'baixo')),
    reles           text NOT NULL,                    -- 'K1/K2' = liga (NA) / bloqueio (NF)
    -- ultimo estado conhecido (atualizado pela telemetria)
    ligada          boolean NOT NULL DEFAULT false,
    modo            text NOT NULL DEFAULT 'auto' CHECK (modo IN ('auto', 'manual_liga', 'manual_desliga')),
    falha           text NOT NULL DEFAULT 'nenhuma' CHECK (falha IN ('nenhuma', 'nao_partiu', 'seco', 'sobrecorrente')),
    estado_em       timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

INSERT INTO iot_bombas (id, nome, funcao, potencia_cv, origem_id, destino_id, placa, reles) VALUES
    ('B1', 'B1 recalque',      'cisterna B -> caixa R',           1.0, 'CB', 'R',   'baixo', 'K1/K2'),
    ('B2', 'B2 transferencia', 'cisterna A -> cisterna B',        1.0, 'CA', 'CB',  'baixo', 'K3/K4'),
    ('B3', 'B3 reserva',       'substitui B1 ou B2 (hidraulica a definir)', 1.0, NULL, NULL, 'baixo', 'K5/K6'),
    ('B4', 'B4 distribuicao',  'caixa R -> caixas de servico',    0.5, 'R',  NULL,  'cima',  'K1/K2')
ON CONFLICT (id) DO NOTHING;

-- ---------------------------------------------------------------------
-- 4. Eventos das bombas (um por partida, parada ou pedido recusado)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS iot_bomba_eventos (
    id               bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    bomba_id         text NOT NULL REFERENCES iot_bombas(id),
    registrado_em    timestamptz NOT NULL DEFAULT now(),
    acao             text NOT NULL CHECK (acao IN ('liga', 'desliga', 'recusado')),
    motivo           text NOT NULL,      -- partida_auto, destino_cheio, tempo_maximo, falha_seco... (contrato-mqtt.md)
    duracao_s        integer CHECK (duracao_s >= 0),
    corrente_media_a numeric,
    kwh              numeric,
    funcao           text,               -- para a B3: 'como_b1' ou 'como_b2'
    placa_id         text
);
CREATE INDEX IF NOT EXISTS iot_bomba_eventos_bomba_tempo
    ON iot_bomba_eventos (bomba_id, registrado_em DESC);

-- ---------------------------------------------------------------------
-- 5. Acesso (RLS)
--    Leitura: administrador (tudo) e moradores autenticados (niveis e estado
--    das bombas, sem os eventos). Escrita: so o servidor (service_role).
-- ---------------------------------------------------------------------
DO $$
DECLARE
    t text;
    tem_admin boolean := to_regprocedure('mv_is_admin()') IS NOT NULL;
BEGIN
    FOREACH t IN ARRAY ARRAY['iot_reservatorios', 'iot_reservatorio_unidades', 'iot_nivel_leituras',
                             'iot_bombas', 'iot_bomba_eventos'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('REVOKE ALL ON %I FROM anon', t);
        EXECUTE format('GRANT ALL ON %I TO service_role', t);
        IF tem_admin THEN
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO authenticated', t);
            IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = current_schema()
                           AND tablename = t AND policyname = 'mv_admin_tudo') THEN
                EXECUTE format('CREATE POLICY mv_admin_tudo ON %I FOR ALL TO authenticated '
                               'USING (mv_is_admin()) WITH CHECK (mv_is_admin())', t);
            END IF;
            IF t <> 'iot_bomba_eventos' AND NOT EXISTS (SELECT 1 FROM pg_policies
                   WHERE schemaname = current_schema() AND tablename = t AND policyname = 'mv_morador_le') THEN
                EXECUTE format('CREATE POLICY mv_morador_le ON %I FOR SELECT TO authenticated USING (true)', t);
            END IF;
        ELSE
            RAISE NOTICE 'mv_is_admin() nao existe (fase 1 nao aplicada): % fica so para o servidor.', t;
        END IF;
    END LOOP;
END $$;

COMMIT;
