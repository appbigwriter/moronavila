"""Testes do gerador de calibração (cd firmware; python -m unittest discover -s scripts)."""
import json
import re
import tempfile
import unittest
from pathlib import Path

import gerar_calibracao as g

RAIZ = Path(__file__).resolve().parent.parent


class Calibracao(unittest.TestCase):
    def test_exemplo_confere_com_os_padroes_do_firmware(self):
        exemplo = json.loads((RAIZ / "include" / "calibracao.exemplo.json").read_text(encoding="utf-8"))
        self.assertEqual([], g.validar(exemplo))
        cabecalho = (RAIZ / "lib" / "NobreakLogica" / "src" / "nobreak_calibracao.h").read_text(encoding="utf-8")
        for chave, (macro, _, _, _) in g.LIMITES.items():
            padrao = re.search(rf"#define {macro} ([0-9.]+)f", cabecalho)
            self.assertIsNotNone(padrao, macro)
            self.assertAlmostEqual(float(padrao.group(1)), g.PADROES[chave], msg=chave)
            self.assertAlmostEqual(exemplo[chave], g.PADROES[chave], msg=chave)

    def test_corte_baixo_demais_e_recusado(self):
        self.assertTrue(g.validar({"v_corte": 10.0}))

    def test_religa_perto_do_corte_e_recusado(self):
        self.assertTrue(any("0,5 V" in e for e in g.validar({"v_corte": 12.0, "v_religa": 12.3})))

    def test_religa_vale_contra_o_padrao_do_corte(self):
        # só v_corte no JSON: o v_religa padrão (12,8) ainda precisa ficar 0,5 V acima
        self.assertTrue(g.validar({"v_corte": 12.4}))

    def test_carga_acima_de_45_graus_e_recusada(self):
        self.assertTrue(g.validar({"t_max_carga": 50.0}))

    def test_alerta_abaixo_da_carga_maxima_e_recusado(self):
        self.assertTrue(any("t_alerta" in e for e in g.validar({"t_alerta": 40.0})))

    def test_tensao_de_cheia_acima_do_carregador_e_recusada(self):
        self.assertTrue(g.validar({"v_cheia": 14.4}))

    def test_rede_com_histerese_invertida_e_recusada(self):
        self.assertTrue(any("v_ausente" in e for e in g.validar({"v_ausente": 13.5, "v_presente": 13.0})))

    def test_chave_desconhecida_e_tipo_errado(self):
        self.assertTrue(any("desconhecida" in e for e in g.validar({"v_cortee": 11.6})))
        self.assertTrue(any("número" in e for e in g.validar({"v_corte": "11,6"})))
        self.assertTrue(any("número" in e for e in g.validar({"v_corte": True})))

    def test_comentarios_com_underscore_sao_ignorados(self):
        self.assertEqual([], g.validar({"_nota": "texto", "v_corte": 11.6}))

    def test_cabecalho_so_com_as_chaves_presentes(self):
        txt = g.gerar_cabecalho({"_x": "a", "v_corte": 11.8, "capacidade_wh": 45})
        self.assertIn("#define NOBREAK_CAL_V_CORTE 11.8f", txt)
        self.assertIn("#define NOBREAK_CAL_CAPACIDADE_WH 45.0f", txt)
        self.assertNotIn("V_RELIGA", txt)
        self.assertIn("#pragma once", txt)

    def test_linha_de_comando_grava_e_recusa(self):
        with tempfile.TemporaryDirectory() as d:
            ok = Path(d) / "ok.json"
            ok.write_text(json.dumps({"v_corte": 11.8}), encoding="utf-8")
            saida = Path(d) / "calibracao.h"
            self.assertEqual(0, g.main([str(ok), "-o", str(saida)]))
            self.assertIn("11.8f", saida.read_text(encoding="utf-8"))
            ruim = Path(d) / "ruim.json"
            ruim.write_text(json.dumps({"v_corte": 9.0}), encoding="utf-8")
            apagado = Path(d) / "nao.h"
            self.assertEqual(1, g.main([str(ruim), "-o", str(apagado)]))
            self.assertFalse(apagado.exists())
            quebrado = Path(d) / "quebrado.json"
            quebrado.write_text("{", encoding="utf-8")
            self.assertEqual(2, g.main([str(quebrado)]))


if __name__ == "__main__":
    unittest.main()
