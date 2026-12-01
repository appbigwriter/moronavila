-- Cenário das views de 20261202_iot_consumo_diario.sql. Esperado:
--   iot_consumo_diario: 30/11 = 5 (1 leitura), 01/12 = 7 (2 leituras), 02/12 = 3 (reset do total)
--   iot_consumo_mensal: nov/2026 = 50, mês anterior 100, variação -50.0
--   iot_dispositivos_status: A1 sem_contato (3 h), A2 não, A3 sim (nunca falou)
INSERT INTO rooms(id,is_common_area) VALUES ('00000000-0000-0000-0000-000000000001', false);
INSERT INTO iot_devices(id,tipo,codigo,ultimo_contato) VALUES
 ('00000000-0000-0000-0000-0000000000d1','energia','A1', now() - interval '3 hours'),
 ('00000000-0000-0000-0000-0000000000d2','energia','A2', now()),
 ('00000000-0000-0000-0000-0000000000d3','agua','A3', NULL);
INSERT INTO iot_meter_points(id,device_id,canal,room_id,grandeza) VALUES
 ('00000000-0000-0000-0000-0000000000a1','00000000-0000-0000-0000-0000000000d1',1,'00000000-0000-0000-0000-000000000001','kwh');
INSERT INTO iot_readings(point_id,lido_em,valor_acumulado) VALUES
 ('00000000-0000-0000-0000-0000000000a1','2026-11-30 12:00:00+00',100),
 ('00000000-0000-0000-0000-0000000000a1','2026-12-01 02:00:00+00',105),
 ('00000000-0000-0000-0000-0000000000a1','2026-12-01 12:00:00+00',110),
 ('00000000-0000-0000-0000-0000000000a1','2026-12-01 18:00:00+00',112),
 ('00000000-0000-0000-0000-0000000000a1','2026-12-02 12:00:00+00',3);
INSERT INTO utility_closings(point_id,competencia,servico,room_id,leitura_inicial,leitura_final,consumo,valor) VALUES
 ('00000000-0000-0000-0000-0000000000a1','2026-10-01','energia','00000000-0000-0000-0000-000000000001',0,100,100,80),
 ('00000000-0000-0000-0000-0000000000a1','2026-11-01','energia','00000000-0000-0000-0000-000000000001',100,150,50,40);
SELECT dia, consumo, leituras, houve_reset FROM iot_consumo_diario ORDER BY dia;
SELECT competencia, consumo, consumo_mes_anterior, variacao_percentual FROM iot_consumo_mensal ORDER BY competencia;
SELECT codigo, sem_contato, pontos_ativos FROM iot_dispositivos_status ORDER BY codigo;
