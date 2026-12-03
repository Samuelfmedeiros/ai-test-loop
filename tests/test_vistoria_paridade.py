#!/usr/bin/env python3
"""Testes do cartão de vistoria e da paridade Py/Node.

Duas coisas sob prova, na ordem do que dói:

1. **O cartão não mente.** Bug medido 02/12/2026: `"passed" if gate else ...`
   tratava a string "failed" como verdadeira e o cartão dizia APROVADO com nota
   40. Um verde falso no cartão é pior que não existir cartão — o cartão é a
   única coisa que o não-programador lê.
2. **Paridade.** `vistoria.py` e `vistoria.js` renderizam o MESMO resumo com a
   mesma saída, linha por linha, inclusive as bordas.

Roda com `python3 tests/test_vistoria_paridade.py`, sem pytest.
"""
import json
import os
import subprocess
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
for _p in (SCRIPTS, os.path.join(RAIZ, "ai_test_loop", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import vistoria  # noqa: E402

TEM_NODE = bool(os.popen("command -v node").read().strip())


def _res(nome, peso, evidencia, passed=False):
    return {"name": nome, "weight": peso, "evidence": evidencia, "passed": passed,
            "required": True, "reasons": ["exit code 1, expected 0"]}


CASO = [_res("caches fora do git", 10, "FAIL .gitignore não ignora: Library"),
        _res("nenhum laço sem freio", 20, "FAIL laço sem freio: Print.cs:4")]


class TestCartao(unittest.TestCase):
    def test_reprovado_nao_vira_aprovado(self):
        """A regressão que motivou o teste: string "failed" é truthy."""
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 40.0, "failed", [], 0, 0)
        self.assertIn("REPROVADO", cartao)
        self.assertNotIn("APROVADO", cartao)

    def test_aprovado_quando_passou(self):
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, [_res("ok", 10, "PASS", passed=True)],
            100.0, "passed", [], 0, 0)
        self.assertIn("APROVADO", cartao)

    def test_inconclusive_nao_aprova(self):
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 0.0, "inconclusive", [], 0, 0)
        self.assertIn("SEM VEREDITO", cartao)
        self.assertNotIn("APROVADO", cartao)

    def test_no_maximo_tres_itens(self):
        muitos = [_res(f"check {i}", 10, "FAIL x") for i in range(10)]
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, muitos, 0.0, "failed", [], 0, 0)
        self.assertNotIn("4. ", cartao)
        self.assertIn("3. ", cartao)

    def test_maior_peso_primeiro(self):
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 40.0, "failed", [], 0, 0)
        self.assertLess(cartao.index("nenhum laço sem freio"), cartao.index("caches fora do git"))

    def test_regressao_vem_antes_dos_itens(self):
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 40.0, "failed", [], 2, 0)
        self.assertLess(cartao.index("VOLTOU"), cartao.index("O que consertar"))
        self.assertIn("veta", cartao)

    def test_sem_jargao(self):
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 40.0, "failed", [], 1, 2)
        for termo in ("SCORE=", "GAPS=", "GATE=", "exit code", "fingerprint"):
            self.assertNotIn(termo, cartao, f"cartão com jargão: {termo}")

    def test_cabe_em_dez_linhas_de_conteudo(self):
        muitos = [_res(f"check {i}", 10, "FAIL x") for i in range(10)]
        cartao = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, muitos, 0.0, "failed",
            [{"nome": f"falta {i}"} for i in range(10)], 3, 3)
        conteudo = [linha for linha in cartao.splitlines()
                    if linha.strip() and not linha.startswith(("┌", "└"))]
        self.assertLessEqual(len(conteudo), vistoria.MAX_LINHAS, cartao)


class TestParidade(unittest.TestCase):
    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_mesmo_cartao_nos_dois(self):
        js = os.path.join(SCRIPTS, "vistoria.js")
        # JSON precisa de true/false minúsculos; Python repr usa True/False e o
        # node morre com "False is not defined" (medido agora, 02/12/2026).
        casos_js = json.dumps([{"name": r["name"], "weight": r["weight"],
                                "evidence": r["evidence"], "passed": False,
                                "required": True} for r in CASO], ensure_ascii=False)
        codigo = (
            "const v = require(%r);\n"
            "const casos = %s;\n"
            "console.log(v.cartaoDeResultados({name:'jogo',threshold:85}, casos, 40.0, 'failed', [], 2, 0));\n"
        ) % (js, casos_js)
        proc = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        esperado = vistoria.cartao_de_resultados(
            {"name": "jogo", "threshold": 85}, CASO, 40.0, "failed", [], 2, 0)
        self.assertEqual(esperado, proc.stdout.strip(),
                         "cartão divergente entre Python e Node")


if __name__ == "__main__":
    unittest.main(verbosity=2)