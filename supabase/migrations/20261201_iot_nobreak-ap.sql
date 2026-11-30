-- =====================================================================
-- IOT - MINI NOBREAK (nobreak-ap): leituras, quedas, alertas e testes
-- Projeto: iot/nobreak-ap (rev. A). Contrato MQTT: iot/nobreak-ap/docs/contrato-mqtt.md
-- =====================================================================
-- NAO APLICADA. Escrita para revisao.
--
-- ANTES DE RODAR
--   1. A fase 1 (20261125_fase1_01_...) precisa estar aplicada: as
--      politicas usam mv_is_admin().
--   2. Ajuste o SET search_path para o mesmo schema escolhido na fase 1.
--   3. iot_devices e iot_comandos sao compartilhadas com os outros
--      projetos de iot/ (energia, agua, caixas). Aqui elas sao criadas com
--      IF NOT EXISTS e so com as colunas que o nobreak usa. Se outra
--      migracao de iot/ entrar antes com colunas diferentes, conferir
--      antes de aplicar esta (ver docs/pendencias.md do nobreak-ap).
--
-- QUEM GRAVA
--   So o servidor: o agente local recebe o MQTT do broker da VLAN 40 e
--   chama POST /api/iot/leituras na VPS, que executa
--   mv_nobreak_registrar(device_id, payload, recebido_em) com a service_role.
--   O administrador le tudo pelo painel. Moradores nao tem acesso.
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se a fase 1 usou esse schema

-- ---------------------------------------------------------------------
-- 1. Dispositivos e fila de comandos (compartilhadas por iot/)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS iot_devices (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo            text NOT NULL,                 -- nome da pasta em iot/: 'nobreak-ap', 'energia', ...
    device_id       text NOT NULL,                 -- 6 ultimos digitos hex do MAC (topico MQTT)
    nome            text,                          -- ex.: 'Nobreak AP externo 2'
    local           text,
    firmware        text,
    online          boolean NOT NULL DEFAULT false,
    ultimo_contato  timestamptz,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tipo, device_id),
    CHECK (device_id ~ '^[0-9A-F]{6}$')
);

-- Comandos do sistema para as placas. O agente local consulta
-- GET /api/iot/comandos a cada ~30 s e publica em moronavila/<tipo>/<id>/cmd.
CREATE TABLE IF NOT EXISTS iot_comandos (
    id           bigserial PRIMARY KEY,
    device       uuid NOT NULL REFERENCES iot_devices(id) ON DELETE CASCADE,
    comando      jsonb NOT NULL,                   -- ex.: {"cmd":"teste_autonomia","minutos":30}
    criado_por   uuid,                             -- residents.id do administrador
    criado_em    timestamptz NOT NULL DEFAULT now(),
    entregue_em  timestamptz,                      -- publicado no broker pelo agente
    status       text NOT NULL DEFAULT 'pendente'
                 CHECK (status IN ('pendente', 'entregue', 'expirado', 'cancelado'))
);
CREATE INDEX IF NOT EXISTS iot_comandos_pendentes ON iot_comandos (device, criado_em) WHERE status = 'pendente';

-- ---------------------------------------------------------------------
-- 2. Tabelas do nobreak
-- ---------------------------------------------------------------------
-- Uma linha por mensagem de telemetria (1/min com rede, 1/10 s na queda).
CREATE TABLE IF NOT EXISTS nobreak_leituras (
    id                    bigserial PRIMARY KEY,
    device                uuid NOT NULL REFERENCES iot_devices(id) ON DELETE CASCADE,
    recebido_em           timestamptz NOT NULL DEFAULT now(),
    rede                  boolean NOT NULL,
    saida                 boolean NOT NULL,
    bateria_v             numeric(5,2),
    bateria_pct           smallint CHECK (bateria_pct BETWEEN 0 AND 100),
    corrente_a            numeric(6,2),            -- > 0 carregando, < 0 descarregando
    carga_w               numeric(6,1),            -- potencia tirada da bateria
    temp_c                numeric(4,1),
    autonomia_min         integer,
    energia_wh            numeric(6,2),
    calibrado             boolean,
    capacidade_medida_wh  numeric(6,1),
    payload               jsonb NOT NULL           -- mensagem completa, para campos futuros
);
CREATE INDEX IF NOT EXISTS nobreak_leituras_device_tempo ON nobreak_leituras (device, recebido_em DESC);

-- Historico de quedas de energia: abre no evento "queda", fecha no "volta".
CREATE TABLE IF NOT EXISTS nobreak_quedas (
    id                  bigserial PRIMARY KEY,
    device              uuid NOT NULL REFERENCES iot_devices(id) ON DELETE CASCADE,
    inicio              timestamptz NOT NULL,
    fim                 timestamptz,
    bateria_pct_inicio  smallint,
    bateria_pct_fim     smallint,
    menor_tensao_v      numeric(5,2),
    corte_em            timestamptz,               -- saida cortada a 11,6 V durante a queda
    CHECK (fim IS NULL OR fim >= inicio)
);
CREATE INDEX IF NOT EXISTS nobreak_quedas_device_inicio ON nobreak_quedas (device, inicio DESC);
-- No maximo uma queda aberta por nobreak
CREATE UNIQUE INDEX IF NOT EXISTS nobreak_quedas_uma_aberta ON nobreak_quedas (device) WHERE fim IS NULL;

-- Alertas com inicio e fim (bateria baixa, temperatura, saida cortada,
-- trocar celulas, sensor de temperatura, medidor, sobrecorrente).
CREATE TABLE IF NOT EXISTS nobreak_alertas (
    id          bigserial PRIMARY KEY,
    device      uuid NOT NULL REFERENCES iot_devices(id) ON DELETE CASCADE,
    tipo        text NOT NULL CHECK (tipo IN ('bateria_baixa', 'temperatura_alta', 'saida_cortada',
                                              'trocar_celulas', 'sensor_temperatura', 'medidor',
                                              'sobrecorrente')),
    inicio      timestamptz NOT NULL,
    fim         timestamptz,
    detalhe     jsonb,
    notificado  boolean NOT NULL DEFAULT false     -- o servidor marca depois de avisar o administrador
);
CREATE INDEX IF NOT EXISTS nobreak_alertas_device_inicio ON nobreak_alertas (device, inicio DESC);
CREATE UNIQUE INDEX IF NOT EXISTS nobreak_alertas_um_aberto ON nobreak_alertas (device, tipo) WHERE fim IS NULL;

-- Resultados do teste de autonomia sob demanda.
CREATE TABLE IF NOT EXISTS nobreak_testes (
    id                       bigserial PRIMARY KEY,
    device                   uuid NOT NULL REFERENCES iot_devices(id) ON DELETE CASCADE,
    terminado_em             timestamptz NOT NULL DEFAULT now(),
    valido                   boolean NOT NULL,
    motivo_fim               text NOT NULL,        -- concluido, cancelado, queda_real, tensao_minima, carga_minima
    duracao_s                integer,
    wh_consumidos            numeric(6,2),
    potencia_media_w         numeric(6,1),
    v_inicial                numeric(5,2),
    v_final                  numeric(5,2),
    pct_inicial              smallint,
    pct_final                smallint,
    autonomia_projetada_min  integer,
    resultado                jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS nobreak_testes_device ON nobreak_testes (device, terminado_em DESC);

-- ---------------------------------------------------------------------
-- 3. Registro de uma mensagem de telemetria
-- ---------------------------------------------------------------------
-- Chamado pelo servidor para cada mensagem recebida do agente local.
-- Cria o dispositivo no primeiro contato, grava a leitura, abre/fecha
-- quedas e alertas e guarda o resultado de teste. Idempotente nos eventos:
-- "queda" com uma queda ja aberta nao abre outra.
CREATE OR REPLACE FUNCTION mv_nobreak_registrar(p_device_id text, p_payload jsonb, p_recebido_em timestamptz DEFAULT now())
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path FROM CURRENT AS $$
DECLARE
    v_dev     uuid;
    v_ev      text;
    v_tipo    text;
    v_ativo   boolean;
    v_r       jsonb;
BEGIN
    INSERT INTO iot_devices (tipo, device_id, firmware, online, ultimo_contato)
    VALUES ('nobreak-ap', upper(p_device_id), p_payload->>'fw', true, p_recebido_em)
    ON CONFLICT (tipo, device_id) DO UPDATE
        SET firmware = COALESCE(EXCLUDED.firmware, iot_devices.firmware),
            online = true,
            ultimo_contato = GREATEST(iot_devices.ultimo_contato, EXCLUDED.ultimo_contato)
    RETURNING id INTO v_dev;

    INSERT INTO nobreak_leituras (device, recebido_em, rede, saida, bateria_v, bateria_pct, corrente_a,
                                  carga_w, temp_c, autonomia_min, energia_wh, calibrado,
                                  capacidade_medida_wh, payload)
    VALUES (v_dev, p_recebido_em,
            COALESCE((p_payload->>'rede')::boolean, true),
            COALESCE((p_payload->>'saida')::boolean, true),
            (p_payload->>'bateria_v')::numeric, (p_payload->>'bateria_pct')::smallint,
            (p_payload->>'corrente_a')::numeric, (p_payload->>'carga_w')::numeric,
            (p_payload->>'temp_c')::numeric, (p_payload->>'autonomia_min')::integer,
            (p_payload->>'energia_wh')::numeric, (p_payload->>'calibrado')::boolean,
            (p_payload->>'capacidade_medida_wh')::numeric, p_payload);

    -- Eventos
    FOR v_ev IN SELECT jsonb_array_elements_text(COALESCE(p_payload->'eventos', '[]'::jsonb)) LOOP
        IF v_ev = 'queda' THEN
            INSERT INTO nobreak_quedas (device, inicio, bateria_pct_inicio, menor_tensao_v)
            VALUES (v_dev, p_recebido_em, (p_payload->>'bateria_pct')::smallint, (p_payload->>'bateria_v')::numeric)
            ON CONFLICT DO NOTHING;
        ELSIF v_ev = 'volta' THEN
            UPDATE nobreak_quedas SET fim = p_recebido_em, bateria_pct_fim = (p_payload->>'bateria_pct')::smallint
             WHERE device = v_dev AND fim IS NULL;
        ELSIF v_ev = 'corte' THEN
            UPDATE nobreak_quedas SET corte_em = p_recebido_em
             WHERE device = v_dev AND fim IS NULL AND corte_em IS NULL;
        ELSIF v_ev = 'teste_fim' AND p_payload ? 'resultado_teste'
              -- mensagem QoS 1 repetida: o mesmo resultado nao entra duas vezes
              AND NOT EXISTS (SELECT 1 FROM nobreak_testes
                               WHERE device = v_dev AND resultado = p_payload->'resultado_teste'
                                 AND terminado_em > p_recebido_em - interval '1 hour') THEN
            v_r := p_payload->'resultado_teste';
            INSERT INTO nobreak_testes (device, terminado_em, valido, motivo_fim, duracao_s, wh_consumidos,
                                        potencia_media_w, v_inicial, v_final, pct_inicial, pct_final,
                                        autonomia_projetada_min, resultado)
            VALUES (v_dev, p_recebido_em, COALESCE((v_r->>'valido')::boolean, false), COALESCE(v_r->>'motivo_fim', ''),
                    (v_r->>'duracao_s')::integer, (v_r->>'wh_consumidos')::numeric,
                    (v_r->>'potencia_media_w')::numeric, (v_r->>'v_inicial')::numeric,
                    (v_r->>'v_final')::numeric, (v_r->>'pct_inicial')::smallint, (v_r->>'pct_final')::smallint,
                    (v_r->>'autonomia_projetada_min')::integer, v_r);
        END IF;
    END LOOP;

    -- O campo "rede" e o estado atual e prevalece sobre a lista de eventos:
    -- com a placa desconectada, queda/volta/queda chegam como ["queda","volta"]
    -- e a ordem se perde.
    IF (p_payload->>'rede')::boolean IS FALSE THEN
        INSERT INTO nobreak_quedas (device, inicio, bateria_pct_inicio, menor_tensao_v)
        VALUES (v_dev, p_recebido_em, (p_payload->>'bateria_pct')::smallint, (p_payload->>'bateria_v')::numeric)
        ON CONFLICT DO NOTHING;
    ELSIF (p_payload->>'rede')::boolean IS TRUE THEN
        UPDATE nobreak_quedas SET fim = p_recebido_em, bateria_pct_fim = (p_payload->>'bateria_pct')::smallint
         WHERE device = v_dev AND fim IS NULL;
    END IF;

    -- Menor tensao da queda aberta
    UPDATE nobreak_quedas SET menor_tensao_v = LEAST(COALESCE(menor_tensao_v, 99), (p_payload->>'bateria_v')::numeric)
     WHERE device = v_dev AND fim IS NULL AND p_payload->>'bateria_v' IS NOT NULL;

    -- Alertas: cada flag verdadeira abre um alerta (se nao houver um aberto);
    -- cada flag falsa fecha o aberto.
    FOR v_tipo, v_ativo IN
        SELECT key, value::boolean FROM jsonb_each_text(COALESCE(p_payload->'alertas', '{}'::jsonb))
         WHERE key IN ('bateria_baixa', 'temperatura_alta', 'saida_cortada', 'trocar_celulas',
                       'sensor_temperatura', 'medidor', 'sobrecorrente')
    LOOP
        IF v_ativo THEN
            INSERT INTO nobreak_alertas (device, tipo, inicio, detalhe)
            VALUES (v_dev, v_tipo, p_recebido_em,
                    jsonb_build_object('bateria_pct', p_payload->'bateria_pct', 'bateria_v', p_payload->'bateria_v',
                                       'temp_c', p_payload->'temp_c'))
            ON CONFLICT DO NOTHING;
        ELSE
            UPDATE nobreak_alertas SET fim = p_recebido_em
             WHERE device = v_dev AND tipo = v_tipo AND fim IS NULL;
        END IF;
    END LOOP;

    RETURN v_dev;
END $$;

REVOKE ALL ON FUNCTION mv_nobreak_registrar(text, jsonb, timestamptz) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION mv_nobreak_registrar(text, jsonb, timestamptz) TO service_role;

-- Estado "offline" (last will no topico estado): o servidor chama esta funcao.
CREATE OR REPLACE FUNCTION mv_iot_estado(p_tipo text, p_device_id text, p_online boolean)
RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path FROM CURRENT AS $$
    UPDATE iot_devices SET online = p_online, ultimo_contato = now()
     WHERE tipo = p_tipo AND device_id = upper(p_device_id)
$$;
REVOKE ALL ON FUNCTION mv_iot_estado(text, text, boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION mv_iot_estado(text, text, boolean) TO service_role;

-- ---------------------------------------------------------------------
-- 4. RLS: so administrador (o servidor usa service_role e ignora RLS)
-- ---------------------------------------------------------------------
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['iot_devices', 'iot_comandos', 'nobreak_leituras', 'nobreak_quedas',
                             'nobreak_alertas', 'nobreak_testes'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS mv_admin_tudo ON %I', t);
        EXECUTE format('CREATE POLICY mv_admin_tudo ON %I FOR ALL TO authenticated USING (mv_is_admin()) WITH CHECK (mv_is_admin())', t);
        EXECUTE format('REVOKE ALL ON %I FROM anon', t);
    END LOOP;
END $$;

COMMIT;
