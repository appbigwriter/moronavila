"""Testes do validador de telemetria (cd scripts; python -m unittest test_validar_telemetria)."""
import copy
import unittest

import validar_telemetria as v

# Exemplo do contrato-mqtt.md, durante uma queda
BASE = {
    "id": "A1B2C3", "fw": "0.1.0-revA", "rede": False, "bateria_v": 13.08, "corrente_a": -0.78,
    "bateria_pct": 72, "carga_w": 10.2, "temp_c": 31.4, "autonomia_min": 118, "potencia_ref_w": 10.1,
    "saida": True, "carregador": False, "vin_v": 0.0, "energia_wh": 27.65, "calibrado": True,
    "capacidade_medida_wh": 36.9, "wh_carregados": 412.3, "wh_descarregados": 398.7,
    "teste": {"ativo": False},
    "alertas": {"bateria_baixa": False, "temperatura_alta": False, "saida_cortada": False,
                "trocar_celulas": False, "sensor_temperatura": False, "medidor": False,
                "sobrecorrente": False},
    "eventos": ["queda"], "ts_ms": 123456789,
}


def com(**mudancas):
    m = copy.deepcopy(BASE)
    m.update(mudancas)
    return m


class ValidarTelemetria(unittest.TestCase):
    def test_exemplo_do_contrato_passa(self):
        erros, avisos = v.validar(BASE)
        self.assertEqual([], erros)
        self.assertEqual([], avisos)

    def test_falta_campo(self):
        m = copy.deepcopy(BASE)
        del m["bateria_v"]
        self.assertTrue(any("bateria_v" in e for e in v.validar(m)[0]))

    def test_id_invalido(self):
        self.assertTrue(v.validar(com(id="a1b2c3"))[0])
        self.assertTrue(v.validar(com(id="A1B2"))[0])

    def test_bateria_e_temperatura_nulas_quando_sensor_falha(self):
        m = com(bateria_v=None, corrente_a=None, temp_c=None)
        m["alertas"]["medidor"] = True
        m["alertas"]["sensor_temperatura"] = True
        erros, avisos = v.validar(m)
        self.assertEqual([], erros)
        self.assertEqual([], avisos)

    def test_nulo_sem_alerta_e_aviso(self):
        erros, avisos = v.validar(com(temp_c=None))
        self.assertEqual([], erros)
        self.assertTrue(any("sensor_temperatura" in a for a in avisos))

    def test_valores_fora_da_faixa(self):
        self.assertTrue(v.validar(com(bateria_pct=120))[0])
        self.assertTrue(v.validar(com(bateria_v=40.0))[0])
        self.assertTrue(v.validar(com(temp_c=300))[0])
        self.assertTrue(v.validar(com(autonomia_min=-5))[0])

    def test_booleano_no_lugar_de_numero(self):
        self.assertTrue(v.validar(com(bateria_pct=True))[0])
        self.assertTrue(v.validar(com(rede="sim"))[0])

    def test_alerta_faltando_ou_extra(self):
        m = copy.deepcopy(BASE)
        del m["alertas"]["medidor"]
        self.assertTrue(v.validar(m)[0])
        m = copy.deepcopy(BASE)
        m["alertas"]["extra"] = False
        self.assertTrue(v.validar(m)[0])

    def test_evento_desconhecido(self):
        self.assertTrue(v.validar(com(eventos=["explodiu"]))[0])
        self.assertTrue(v.validar(com(eventos=[]))[0])

    def test_teste_fim_exige_resultado(self):
        self.assertTrue(v.validar(com(eventos=["teste_fim"]))[0])
        res = {"valido": True, "motivo_fim": "concluido", "pct_inicial": 100, "pct_final": 87}
        self.assertEqual([], v.validar(com(eventos=["teste_fim"], resultado_teste=res))[0])
        res["motivo_fim"] = "talvez"
        self.assertTrue(v.validar(com(eventos=["teste_fim"], resultado_teste=res))[0])

    def test_teste_ativo_precisa_de_tempos(self):
        self.assertTrue(v.validar(com(teste={"ativo": True}))[0])
        self.assertEqual([], v.validar(com(teste={"ativo": True, "decorrido_s": 10, "duracao_s": 1800}))[0])

    def test_teste_recusado(self):
        self.assertEqual([], v.validar(com(teste_recusado="sem_rede"))[0])
        self.assertTrue(v.validar(com(teste_recusado="nao_quis"))[0])

    def test_avisos_de_coerencia(self):
        _, a = v.validar(com(rede=True, vin_v=15.0, carga_w=8.0, corrente_a=0.5))
        self.assertTrue(any("rede presente" in x for x in a))
        _, a = v.validar(com(saida=False))
        self.assertTrue(any("saida_cortada" in x for x in a))
        m = com(bateria_pct=20)
        del m["capacidade_medida_wh"]
        self.assertTrue(any("energia_wh" in x for x in v.validar(m)[1]))
        _, a = v.validar(com(carregador=True))
        self.assertTrue(any("carregador" in x for x in a))

    def test_carga_com_rede_durante_o_teste_e_normal(self):
        m = com(rede=True, vin_v=15.0, carga_w=9.0, teste={"ativo": True, "decorrido_s": 60, "duracao_s": 1800})
        erros, avisos = v.validar(m)
        self.assertEqual([], erros)
        self.assertFalse(any("rede presente" in x for x in avisos))

    def test_campos_de_diagnostico_validos_e_opcionais(self):
        extra = dict(bateria_w=-10.2, capacidade_nominal_wh=38.4, reserva_wh=3.8, uptime_s=86400,
                     rssi_dbm=-61, heap_livre_b=182340)
        self.assertEqual(([], []), v.validar(com(**extra)))
        self.assertEqual(([], []), v.validar(com(**dict(extra, rssi_dbm=None, bateria_w=None, bateria_v=None,
                                                         corrente_a=None, alertas=dict(BASE["alertas"], medidor=True)))))

    def test_campos_de_diagnostico_fora_da_faixa(self):
        for campo, valor in (("rssi_dbm", 5), ("uptime_s", -1), ("heap_livre_b", -4), ("reserva_wh", 900),
                             ("capacidade_nominal_wh", 0), ("bateria_w", 1000)):
            self.assertTrue(v.validar(com(**{campo: valor}))[0], campo)
        self.assertTrue(v.validar(com(uptime_s=True))[0])

    def test_aviso_bateria_w_carregando_com_carga_na_bateria(self):
        self.assertTrue(any("bateria_w" in a for a in v.validar(com(bateria_w=3.0))[1]))

    def test_nao_objeto(self):
        self.assertTrue(v.validar([1, 2])[0])


if __name__ == "__main__":
    unittest.main()
