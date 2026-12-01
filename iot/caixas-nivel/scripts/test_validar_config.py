"""Testes do validador de configuracao (cd scripts; python -m unittest test_validar_config)."""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

import validar_config as v

CONFIG_CPP = Path(__file__).resolve().parent.parent / "firmware" / "src" / "config.cpp"
MAPA_CIMA = ("c1_30,c1_90,c2_30,c2_90,c3_30,c3_90,c4_30,c4_90,c5_30,c5_90,c6_30,c6_90,"
             "c7_30,c7_90,c8_30,c8_90,r15,r60,r95,boia_r,press_b4,-,-,-")
MAPA_BAIXO = "boia_a,boia_b,press_b1" + ",-" * 21

BAIXO = {
    "papel": "baixo", "mapa": MAPA_BAIXO, "wifi_ssid": "iot-moronavila", "mqtt_host": "192.168.40.10",
    "mqtt_porta": 1883, "mqtt_usuario": "caixas-baixo", "canal": 6, "par_mac": "A4:CF:12:34:56:78",
    "grupo": 1, "litros_a": 30000, "litros_b": 10000, "reserva": "nenhuma", "exclusivas": True,
    "b1": {"tempo_max_min": 20, "i_parada": 0.5, "i_seca": 3.0, "i_max": 9.0},
    "b2": {"tempo_max_min": 180, "i_parada": 0.5, "i_seca": 3.0, "i_max": 9.0},
    "b3": {"tempo_max_min": 20, "i_parada": 0.5, "i_seca": 3.0, "i_max": 9.0},
    "pzem0": 1, "pzem1": 2, "pzem2": 3,
    "wifi_senha": "uma-senha-wifi", "mqtt_senha": "uma-senha-mqtt", "chave_par": "0123456789abcdefXYZ",
    "pagina_senha": "outra-senha-forte",
}
CIMA = {**{k: x for k, x in BAIXO.items() if k not in ("b1", "b2", "b3")},
        "papel": "cima", "mapa": MAPA_CIMA,
        "b4": {"tempo_max_min": 30, "i_parada": 0.5, "i_seca": 2.0, "i_max": 6.0}}


def checa(base, papel_esperado=None, **mudancas):
    d = copy.deepcopy(base)
    for k, x in mudancas.items():
        if x is None:
            d.pop(k, None)
        else:
            d[k] = x
    return v.validar(v.ler_texto(json.dumps(d)), papel_esperado)


def algum(lista, trecho):
    return any(trecho in x for x in lista)


class Validos(unittest.TestCase):
    def test_baixo_completo_passa(self):
        erros, avisos = checa(BAIXO)
        self.assertEqual([], erros)
        self.assertEqual([], avisos)

    def test_cima_completo_passa(self):
        erros, avisos = checa(CIMA)
        self.assertEqual([], erros)
        self.assertEqual([], avisos)

    def test_texto_chave_valor_da_pagina(self):
        texto = "# placa de baixo\npapel=baixo\ncanal=6\nb1_tempo_max_min=20\nb1_i_parada=0.5\nexclusivas=sim\n"
        cfg = v.ler_texto(texto)
        self.assertEqual("20", cfg["b1_tempo_max_min"])
        erros, _ = v.validar(cfg)
        self.assertEqual([], erros)

    def test_json_aninhado_vira_chave_plana(self):
        self.assertEqual(20, v.ler_texto(json.dumps(BAIXO))["b1_tempo_max_min"])

    def test_linha_sem_igual_e_erro_de_leitura(self):
        with self.assertRaises(ValueError):
            v.ler_texto("papel baixo")


class Rede(unittest.TestCase):
    def test_canal_fora_de_1_a_13(self):
        for c in (0, 14, -1):
            self.assertTrue(algum(checa(BAIXO, canal=c)[0], "'canal'"), c)
        self.assertEqual([], checa(BAIXO, canal=13)[0])
        self.assertEqual([], checa(BAIXO, canal=1)[0])

    def test_porta_mqtt(self):
        self.assertTrue(algum(checa(BAIXO, mqtt_porta=0)[0], "mqtt_porta"))
        self.assertTrue(algum(checa(BAIXO, mqtt_porta=70000)[0], "mqtt_porta"))
        self.assertTrue(algum(checa(BAIXO, mqtt_porta="abc")[0], "mqtt_porta"))
        self.assertEqual([], checa(BAIXO, mqtt_porta=65535)[0])

    def test_par_mac_invalido_e_vazio(self):
        self.assertTrue(algum(checa(BAIXO, par_mac="A4-CF-12-34-56-78")[0], "par_mac"))
        self.assertTrue(algum(checa(BAIXO, par_mac="A4:CF:12:34:56")[0], "par_mac"))
        self.assertTrue(algum(checa(BAIXO, par_mac="ZZ:CF:12:34:56:78")[0], "par_mac"))
        erros, avisos = checa(BAIXO, par_mac="")
        self.assertEqual([], erros)
        self.assertTrue(algum(avisos, "broadcast"))

    def test_chave_par_curta_e_senhas_padrao(self):
        self.assertTrue(algum(checa(BAIXO, chave_par="curta")[0], "chave_par"))
        self.assertEqual([], checa(BAIXO, chave_par="x" * 16)[0])
        self.assertTrue(algum(checa(BAIXO, pagina_senha="moronavila")[0], "valor padrao"))
        self.assertTrue(algum(checa(BAIXO, pagina_senha="")[0], "pagina_senha"))

    def test_sem_segredos_e_so_aviso(self):
        d = {k: x for k, x in BAIXO.items() if k not in ("chave_par", "wifi_senha", "mqtt_senha", "pagina_senha")}
        erros, avisos = v.validar(v.ler_texto(json.dumps(d)))
        self.assertEqual([], erros)
        self.assertTrue(algum(avisos, "segredos"))

    def test_grupo_e_ssid(self):
        self.assertTrue(algum(checa(BAIXO, grupo=70000)[0], "grupo"))
        self.assertTrue(algum(checa(BAIXO, wifi_ssid="")[1], "wifi_ssid"))


class Bombas(unittest.TestCase):
    def com_b1(self, **campos):
        b1 = {**BAIXO["b1"], **campos}
        return checa(BAIXO, b1=b1)

    def test_tempo_maximo_de_1_a_600(self):
        for t in (0, 601, -5, 1.5):
            self.assertTrue(algum(self.com_b1(tempo_max_min=t)[0], "b1_tempo_max_min"), t)
        self.assertEqual([], self.com_b1(tempo_max_min=1)[0])
        self.assertEqual([], self.com_b1(tempo_max_min=600)[0])

    def test_tempo_maximo_acima_de_4h_so_avisa(self):
        erros, avisos = self.com_b1(tempo_max_min=300)
        self.assertEqual([], erros)
        self.assertTrue(algum(avisos, "4 h"))

    def test_correntes_fora_de_ordem(self):
        self.assertTrue(algum(self.com_b1(i_seca=0.4)[0], "i_seca"))          # <= i_parada
        self.assertTrue(algum(self.com_b1(i_seca=3.0, i_max=2.5)[0], "i_max"))  # <= i_seca
        self.assertTrue(algum(self.com_b1(i_seca=0, i_max=0.4)[0], "i_max"))   # <= i_parada
        self.assertTrue(algum(self.com_b1(i_parada=0)[0], "i_parada"))
        self.assertTrue(algum(self.com_b1(i_max=500)[0], "i_max"))

    def test_seca_e_max_desativadas_com_zero(self):
        self.assertEqual([], self.com_b1(i_seca=0, i_max=0)[0])

    def test_reserva_e_exclusivas(self):
        self.assertTrue(algum(checa(BAIXO, reserva="todas")[0], "reserva"))
        self.assertTrue(algum(checa(BAIXO, exclusivas="talvez")[0], "exclusivas"))
        erros, avisos = checa(BAIXO, reserva="ambas", exclusivas=False)
        self.assertEqual([], erros)
        self.assertTrue(algum(avisos, "exclusivas desligadas"))

    def test_bomba_da_outra_placa_so_avisa(self):
        self.assertTrue(algum(checa(CIMA, b1=BAIXO["b1"])[1], "placa de cima"))
        self.assertTrue(algum(checa(BAIXO, b4=CIMA["b4"])[1], "placa de baixo"))

    def test_litros(self):
        for x in (0, -1, 2_000_000, "muito"):
            self.assertTrue(algum(checa(BAIXO, litros_a=x)[0], "litros_a"), x)


class PzemEMapa(unittest.TestCase):
    def test_enderecos_repetidos_so_importam_no_baixo(self):
        self.assertTrue(algum(checa(BAIXO, pzem1=1)[0], "repetidos"))
        self.assertEqual([], checa(CIMA, pzem1=1, pzem2=1)[0])  # a de cima usa so o pzem0

    def test_endereco_fora_de_1_a_247(self):
        self.assertTrue(algum(checa(BAIXO, pzem0=0)[0], "pzem0"))
        self.assertTrue(algum(checa(BAIXO, pzem2=248)[0], "pzem2"))

    def test_mapa_com_quantidade_errada_ou_item_desconhecido(self):
        self.assertTrue(algum(checa(BAIXO, mapa="boia_a,boia_b")[0], "2 itens"))
        self.assertTrue(algum(checa(BAIXO, mapa=MAPA_BAIXO.replace("boia_b", "boia_x"))[0], "desconhecido"))
        self.assertTrue(algum(checa(CIMA, mapa=MAPA_CIMA.replace("c1_30", "c9_30"))[0], "desconhecido"))

    def test_mapa_invertido_e_espacos_valem(self):
        self.assertEqual([], checa(BAIXO, mapa=MAPA_BAIXO.replace("boia_a", " !boia_a "))[0])

    def test_mapa_de_outro_papel(self):
        self.assertTrue(algum(checa(BAIXO, mapa=MAPA_CIMA)[0], "e da placa de cima"))
        self.assertTrue(algum(checa(CIMA, mapa=MAPA_BAIXO)[0], "e da placa de baixo"))

    def test_mapa_com_funcao_repetida(self):
        self.assertTrue(algum(checa(BAIXO, mapa=MAPA_BAIXO.replace("boia_b", "boia_a"))[0], "aparece nas entradas"))

    def test_cima_sem_sensores_da_r(self):
        self.assertTrue(algum(checa(CIMA, mapa=MAPA_CIMA.replace("r95", "-"))[0], "sem r95"))

    def test_cima_sem_caixas_avisa(self):
        sem = ",".join(["-"] * 16 + ["r15", "r60", "r95", "boia_r", "press_b4", "-", "-", "-"])
        erros, avisos = checa(CIMA, mapa=sem)
        self.assertEqual([], erros)
        self.assertTrue(algum(avisos, "nenhuma caixa"))


class PapelEChaves(unittest.TestCase):
    def test_papel_ausente_ou_invalido(self):
        self.assertTrue(algum(checa(BAIXO, papel=None)[0], "falta 'papel'"))
        self.assertTrue(algum(checa(BAIXO, papel="meio")[0], "cima ou baixo"))

    def test_papel_esperado_diferente(self):
        self.assertTrue(algum(checa(BAIXO, "cima")[0], "deveria ser cima"))
        self.assertEqual([], checa(BAIXO, "baixo")[0])

    def test_chave_desconhecida_e_erro_de_digitacao(self):
        self.assertTrue(algum(checa(BAIXO, mqtt_hots="x")[0], "mqtt_hots"))

    def test_cada_chave_que_a_placa_aceita_e_conhecida(self):
        """config.cpp e o validador nao podem se afastar."""
        fonte = CONFIG_CPP.read_text(encoding="utf-8")
        da_placa = set(re.findall(r'k == "(\w+)"', fonte))
        da_placa |= set(re.findall(r'^\s*d\["(\w+)"\] =', fonte, re.M))
        # b1_* etc. e pzemN sao montadas em laco; o resto tem de estar no validador
        desconhecidas = {k for k in da_placa if k not in v.CHAVES and k not in v.BOMBAS}
        self.assertEqual(set(), desconhecidas)
        for campo in v.CAMPOS_BOMBA:
            self.assertIn('campo == "%s"' % campo, fonte)


class Linha(unittest.TestCase):
    def roda(self, texto, *args):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(texto, encoding="utf-8")
            return v.main([str(p), *args])

    def test_codigos_de_saida(self):
        self.assertEqual(0, self.roda(json.dumps(BAIXO)))
        self.assertEqual(1, self.roda(json.dumps({**BAIXO, "canal": 99})))
        self.assertEqual(2, self.roda("{ nao e json"))
        self.assertEqual(1, self.roda(json.dumps(BAIXO), "--papel", "cima"))
        self.assertEqual(2, v.main([]))

    def test_arquivo_inexistente(self):
        self.assertEqual(2, v.main(["/nao/existe.json"]))


if __name__ == "__main__":
    unittest.main()
