"""O buffer MQTT da MoronaIoT comporta a pior telemetria do nobreak?

cd scripts; python -m unittest test_buffer_mqtt

O PubSubClient recusa em silêncio (publish devolve false) a mensagem que não
cabe no buffer: 5 bytes de cabeçalho + 2 do tamanho do tópico + tópico + payload.
Foi o que quase aconteceu com a mensagem de `teste_fim` no buffer de 1 KB.
"""
import copy
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LIB = RAIZ.parent / "_comum" / "firmware-lib" / "MoronaIoT" / "src" / "MoronaIoT.cpp"
CONTRATO = RAIZ / "docs" / "contrato-mqtt.md"

CABECALHO_MQTT = 5 + 2          # cabeçalho fixo + tamanho do tópico (PubSubClient)
MARGEM_MINIMA = 0.25            # a pior mensagem usa no máximo 75 % do que cabe
TOPICO_TELEMETRIA = "moronavila/nobreak-ap/A1B2C3/telemetria"


def tamanho_do_buffer():
    m = re.search(r"setBufferSize\((\d+)\)", LIB.read_text(encoding="utf-8"))
    assert m, "setBufferSize não encontrado em MoronaIoT.cpp"
    return int(m.group(1))


def exemplo_do_contrato():
    texto = CONTRATO.read_text(encoding="utf-8")
    bloco = texto.split("## Telemetria", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    return json.loads(bloco)


def pior_telemetria():
    """Tudo ligado ao mesmo tempo, com os números mais compridos possíveis."""
    m = exemplo_do_contrato()
    m.update({
        "fw": "0.10.10-revA", "bateria_v": 14.22, "corrente_a": -10.55, "carga_w": 150.5,
        "temp_c": -10.5, "autonomia_min": 14400, "potencia_ref_w": 150.5, "bateria_w": -150.5,
        "capacidade_nominal_wh": 38.4, "reserva_wh": 3.8, "uptime_s": 4294967295,
        "rssi_dbm": -100, "heap_livre_b": 327680, "vin_v": 15.5, "energia_wh": 38.43,
        "capacidade_medida_wh": 38.4, "wh_carregados": 99999.9, "wh_descarregados": 99999.9,
        "ts_ms": 4294967295,
    })
    m["teste"] = {"ativo": True, "decorrido_s": 14400, "duracao_s": 14400}
    m["alertas"] = {k: True for k in m["alertas"]}
    m["eventos"] = ["queda", "volta", "corte", "religamento", "alerta", "teste_inicio", "teste_fim",
                    "carga_completa"]
    m["teste_recusado"] = "bateria_insuficiente"
    m["resultado_teste"] = {
        "valido": True, "motivo_fim": "tensao_minima", "duracao_s": 14400,
        "wh_consumidos": 38.43, "potencia_media_w": 150.5, "v_inicial": 14.22, "v_final": 12.4,
        "pct_inicial": 100, "pct_final": 100, "autonomia_projetada_min": 14400,
    }
    return m


def bytes_publicados(msg, topico=TOPICO_TELEMETRIA):
    payload = json.dumps(msg, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return CABECALHO_MQTT + len(topico) + len(payload)


class BufferMqtt(unittest.TestCase):
    def test_buffer_da_lib_foi_encontrado_e_nao_e_o_padrao_de_256(self):
        self.assertGreaterEqual(tamanho_do_buffer(), 2048)

    def test_exemplo_do_contrato_cabe_com_folga(self):
        self.assertLessEqual(bytes_publicados(exemplo_do_contrato()), tamanho_do_buffer() * 0.5)

    def test_pior_telemetria_cabe_com_margem(self):
        usado = bytes_publicados(pior_telemetria())
        limite = tamanho_do_buffer() * (1 - MARGEM_MINIMA)
        self.assertLessEqual(usado, limite, f"pior telemetria usa {usado} bytes de {tamanho_do_buffer()}")

    def test_pior_telemetria_nao_cabia_em_1_kb_com_folga(self):
        # Documenta por que o buffer subiu: sem a margem, 1 KB não seria seguro.
        self.assertGreater(bytes_publicados(pior_telemetria()), 1024 * (1 - MARGEM_MINIMA))

    def test_topico_com_id_e_dispositivo_longos_ainda_cabe(self):
        topico = "moronavila/" + "d" * 32 + "/FFFFFF/telemetria"
        self.assertLessEqual(bytes_publicados(pior_telemetria(), topico), tamanho_do_buffer())

    def test_comandos_cabem_no_buffer_de_entrada(self):
        for cmd in ({"cmd": "teste_autonomia", "minutos": 240}, {"cmd": "cancelar_teste"},
                    {"cmd": "publicar"}, {"cmd": "reiniciar"}, {"cmd": "zerar_contador"}):
            self.assertLessEqual(bytes_publicados(cmd, "moronavila/nobreak-ap/A1B2C3/cmd"), 256, cmd)

    def test_o_teste_pega_uma_mensagem_grande_demais(self):
        grande = copy.deepcopy(pior_telemetria())
        grande["lixo"] = "x" * tamanho_do_buffer()
        self.assertGreater(bytes_publicados(grande), tamanho_do_buffer())


if __name__ == "__main__":
    unittest.main()
