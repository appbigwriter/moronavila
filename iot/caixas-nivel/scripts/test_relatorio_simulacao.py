"""Testes do gerador de relatorio (python -m unittest discover scripts)."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import relatorio_simulacao as r

SAIDA = """[00:00:10] B1 LIGOU  motivo=r_baixa
[00:03:00] B1 desligou  motivo=r_cheia
[00:03:10] B2 LIGOU  motivo=x
[00:04:00] B2 desligou  motivo=sobrecorrente falha=sobrecorrente
[00:04:00] alertas: falha_bomba,sem_noticia_cima
[00:05:00] alertas: -
           alertas: <b>
"""


class Resumo(unittest.TestCase):
    def test_conta_partidas_paradas_falhas_alertas(self):
        x = r.resumir(SAIDA)
        self.assertEqual(x["partidas"], {"B1": 1, "B2": 1})
        self.assertEqual(x["paradas"], {"B1": 1, "B2": 1})
        self.assertEqual(x["falhas"], ["sobrecorrente"])
        self.assertEqual(x["alertas"], ["falha_bomba", "sem_noticia_cima"])

    def test_falha_nenhuma_nao_conta(self):
        self.assertEqual(r.resumir("[00:00:01] B1 LIGOU  motivo=a falha=nenhuma\n")["falhas"], [])


class Gerar(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.a = Path(self.d.name) / "um.txt"
        self.a.write_text("r cheia\nmin 1\n", encoding="utf-8")
        self.b = Path(self.d.name) / "dois.txt"
        self.b.write_text("x\n", encoding="utf-8")

    def test_html_com_cenarios_e_status(self):
        def exe(p):
            return (0, SAIDA) if p == self.a else (1, "linha 1: comando desconhecido\n")

        h = r.gerar([self.a, self.b], exe, agora=datetime(2026, 12, 1, 10, 0))
        self.assertIn("1 de 2 cenários", h)
        self.assertIn('id="um"', h)
        self.assertIn("código 1", h)
        self.assertIn("01/12/2026 10:00", h)
        self.assertIn('class="liga"', h)

    def test_escapa_html_da_saida(self):
        h = r.gerar([self.a], lambda p: (0, SAIDA))
        self.assertNotIn("<b>", h)
        self.assertIn("&lt;b&gt;", h)

    def test_main_sem_cenarios(self):
        with tempfile.TemporaryDirectory() as vazio:
            self.assertEqual(r.main(["--exe", "x", "--cenarios", vazio]), 2)

    def test_expectativas_cumpridas_e_nao_cumpridas(self):
        roteiro = "# espera: B1 LIGOU\n# nao-espera: falha=\n# espera: B9 LIGOU\nr cheia\n"
        esp = r.expectativas(roteiro)
        self.assertEqual(esp, [(True, "B1 LIGOU"), (False, "falha="), (True, "B9 LIGOU")])
        conf = r.conferir(SAIDA, esp)
        self.assertEqual([c[2] for c in conf], [True, False, False])  # SAIDA tem "falha=sobrecorrente"

    def test_cenario_com_expectativa_nao_cumprida_e_erro_mesmo_com_codigo_0(self):
        self.a.write_text("# espera: B7 LIGOU\nmin 1\n", encoding="utf-8")
        h = r.gerar([self.a], lambda p: (0, SAIDA), agora=datetime(2026, 12, 1, 10, 0))
        self.assertIn("0 de 1 cenários", h)
        self.assertIn("expectativa não cumprida", h)
        self.assertIn("esperava: B7 LIGOU", h)

    def test_tabela_resumo_e_duracao_simulada(self):
        h = r.gerar([self.a, self.b], lambda p: (0, SAIDA))
        self.assertIn("<table>", h)
        self.assertIn('<a href="#um">um</a>', h)
        self.assertEqual(r.duracao_simulada(SAIDA), 5 * 60)
        self.assertEqual(r.duracao_simulada("sem carimbo\n"), 0)
        self.assertIn("Duração simulada: 0:05:00", h)


if __name__ == "__main__":
    unittest.main()
