"""Testes do validador de BACKLOG (python -m unittest scripts/test_validar_backlog.py)."""
import tempfile
import unittest
from pathlib import Path

import validar_backlog as v

BASE = """# Backlog

## S-1 Teste

### US-01 Primeira
- Descrição: x.
- Aceite: y.
- Dependências: nenhuma.
- Status: todo.

### US-02 Segunda
- Descrição: x.
- Aceite: y.
- Dependências: US-01.
- Status: doing.
"""


def rodar(texto):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "BACKLOG.md"
        p.write_text(texto, encoding="utf-8")
        return v.validar(p, usar_git=False)


class ValidarBacklog(unittest.TestCase):
    def test_backlog_valido(self):
        erros, resumo, total = rodar(BASE)
        self.assertEqual([], erros)
        self.assertEqual(2, total)
        self.assertEqual({"todo": 1, "doing": 1}, resumo)

    def test_status_invalido(self):
        erros, _, _ = rodar(BASE.replace("Status: todo.", "Status: pronto."))
        self.assertTrue(any("inválido" in e for e in erros))

    def test_done_sem_sha(self):
        erros, _, _ = rodar(BASE.replace("Status: todo.", "Status: done."))
        self.assertTrue(any("sem SHA" in e for e in erros))

    def test_done_com_sha_passa_sem_git(self):
        erros, _, _ = rodar(BASE.replace("Status: todo.", "Status: done. `abc1234`"))
        self.assertEqual([], erros)

    def test_sha_em_story_nao_concluida(self):
        erros, _, _ = rodar(BASE.replace("Status: doing.", "Status: doing. `abc1234`"))
        self.assertTrue(any("só 'done' leva SHA" in e for e in erros))

    def test_dependencia_inexistente(self):
        erros, _, _ = rodar(BASE.replace("Dependências: US-01.", "Dependências: US-09."))
        self.assertTrue(any("US-09" in e for e in erros))

    def test_ciclo(self):
        texto = BASE.replace("Dependências: nenhuma.", "Dependências: US-02.")
        erros, _, _ = rodar(texto)
        self.assertTrue(any("ciclo" in e for e in erros))

    def test_campo_faltando(self):
        erros, _, _ = rodar(BASE.replace("- Aceite: y.\n- Dependências: nenhuma.", "- Dependências: nenhuma."))
        self.assertTrue(any("Aceite" in e for e in erros))

    def test_numeracao_repetida(self):
        erros, _, _ = rodar(BASE.replace("US-02 Segunda", "US-01 Segunda"))
        self.assertTrue(any("repetida" in e for e in erros))

    def test_backlog_vazio(self):
        erros, _, _ = rodar("# nada\n")
        self.assertTrue(erros)


if __name__ == "__main__":
    unittest.main()
