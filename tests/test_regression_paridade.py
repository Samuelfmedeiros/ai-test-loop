#!/usr/bin/env python3
"""Testes do memorial de regressão (`--baseline`) e da sua paridade Py/Node.

O defeito que motiva tudo: medida em 02/12/2026 nas lives do El Gato — o Claude
diz "arrumei", o braço do personagem quebra de novo no dia seguinte, e o runner
tratava o FAIL novo e o FAIL de sempre com o mesmo peso. Sem nomear a falha, o
veredito não enxerga a regressão.

Três contratos sob prova:

1. **Assinatura estável**: o mesmo defeito com evidência levemente diferente
   (número de linha, tempo, contagem) mantém a mesma assinatura — senão tudo
   viraria "nova" e o memorial não teria memória.
2. **Recorrente veta**: segunda aparição da mesma falha bloqueia o gate
   (`GATE=blocked`, motivo `blocking_gap`), some com o defeito libera.
3. **Paridade**: Python e Node devolvem o mesmo resumo E as mesmas assinaturas.

Roda com `python3 tests/test_regression_paridade.py`, sem pytest.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
for _p in (SCRIPTS, os.path.join(RAIZ, "ai_test_loop", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import regression_ledger as ledger  # noqa: E402

TEM_NODE = bool(os.popen("command -v node").read().strip())


def _res(check, evidencia, passed=False):
    return {"name": check, "evidence": evidencia, "passed": passed,
            "required": True, "reasons": ["exit code 1, expected 0"]}


class TestAssinatura(unittest.TestCase):
    def test_evidencia_diferente_mantem_assinatura(self):
        a = ledger.assinatura("caches fora do git", "line 12\n.gitignore não ignora: Library")
        b = ledger.assinatura("caches fora do git", "line 87\n.gitignore não ignora: Library")
        self.assertEqual(a, b, "número de linha não pode criar bug novo")

    def test_defeito_diferente_ganha_assinatura_nova(self):
        a = ledger.assinatura("caches fora do git", ".gitignore não ignora: Library")
        b = ledger.assinatura("caches fora do git", "Library/ArtifactDB versionado")
        self.assertNotEqual(a, b)

    def test_contagem_e_tempo_nao_viram_bug_novo(self):
        a = ledger.assinatura("testes", "12 passed, 3 failed in 4.21s")
        b = ledger.assinatura("testes", "9 passed, 3 failed in 9.99s")
        self.assertEqual(a, b)

    def test_normaliza_tira_acento_e_espaco(self):
        self.assertEqual(ledger.normaliza("NÃO deu\n para  checar"), "nao deu para checar")


class TestMemorial(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="atl-reg-")
        self.caminho = os.path.join(self.dir, ".loop-known-bugs.json")

    def _uma(self, check="caches fora do git", ev="FAIL .gitignore não ignora: Library"):
        return ledger.aplica(self.caminho, [_res(check, ev)])

    def test_primeira_aparicao_e_nova(self):
        r = self._uma()
        self.assertEqual(len(r["novas"]), 1)
        self.assertEqual(r["recorrentes"], [])
        self.assertEqual(r["total_open"], 1)

    def test_segunda_aparicao_vira_recorrente(self):
        self._uma()
        r = self._uma()
        self.assertEqual(r["novas"], [])
        self.assertEqual(len(r["recorrentes"]), 1)
        self.assertIn("regressão: ", ledger.gaps_de_regressao(r)[0])

    def test_corrigido_libera_e_fica_registrado(self):
        self._uma()
        r = ledger.aplica(self.caminho, [_res("caches fora do git", "PASS caches do cofre fora do git", passed=True)])
        self.assertEqual(len(r["corrigidas"]), 1)
        self.assertEqual(r["total_open"], 0)
        # memorial preservado em disco com o estado
        dados = json.load(open(self.caminho, encoding="utf-8"))
        self.assertTrue(any(b["status"] == "fixed" for b in dados["bugs"].values()))

    def test_bug_que_volta_depois_de_corrigido_e_recorrente(self):
        """A pior das hipóteses: rodada anterior já tinha liberado o gate."""
        self._uma()
        ledger.aplica(self.caminho, [_res("caches fora do git", "PASS ok", passed=True)])
        r = self._uma()
        self.assertEqual(len(r["recorrentes"]), 1)

    def test_dois_defeitos_diferentes_nao_se_confundem(self):
        ledger.aplica(self.caminho, [_res("a", "FAIL x"), _res("b", "FAIL y")])
        r = ledger.aplica(self.caminho, [_res("a", "FAIL x"), _res("b", "FAIL y")])
        self.assertEqual(len(r["recorrentes"]), 2)

    def test_arquivo_corrompido_nao_derruba(self):
        with open(self.caminho, "w", encoding="utf-8") as fh:
            fh.write("{nao e json")
        r = self._uma()
        self.assertEqual(len(r["novas"]), 1)


class TestParidadeRegressao(unittest.TestCase):
    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_mesmo_resumo_e_mesmas_assinaturas(self):
        d = tempfile.mkdtemp(prefix="atl-regpar-")
        arq = os.path.join(d, "state.json")
        # evidência com linha e tempo que mudariam entre runners
        casos = [_res("caches fora do git", "line 12\n.gitignore não ignora: Library, Logs"),
                 _res("nenhum laço sem freio", "FAIL laço sem freio: Assets/Print.cs:4 (captura de tela)")]
        # 03/12/2026: `res_py` era atribuido e nunca lido (F841). A primeira
        # chamada precisa existir (grava o estado), mas o retorno nao interessa.
        ledger.aplica(arq, casos)
        res_py2 = ledger.aplica(arq, casos)

        js = os.path.join(SCRIPTS, "regression_ledger.js")
        arq_js = os.path.join(d, "state-js.json")
        casos_js = [[c["name"], c["evidence"]] for c in casos]
        codigo = (
            "const l = require(%r);\n"
            "const casos = %r;\n"
            "const r1 = l.aplica(%r, casos.map(([n,e]) => ({name:n, evidence:e, passed:false, required:true, reasons:['x']})));\n"
            "const r2 = l.aplica(%r, casos.map(([n,e]) => ({name:n, evidence:e, passed:false, required:true, reasons:['x']})));\n"
            "console.log(JSON.stringify({resumo: r2, sigs: casos.map(([n,e]) => l.assinatura(n,e))}));\n"
        ) % (js, casos_js, arq_js, arq_js)
        proc = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        saida = json.loads(proc.stdout)

        self.assertEqual(saida["sigs"], [ledger.assinatura(c["name"], c["evidence"]) for c in casos],
                        "assinaturas diferentes entre Python e Node viram bugs novos de um lado só")
        self.assertEqual(len(saida["resumo"]["recorrentes"]), len(res_py2["recorrentes"]))
        self.assertEqual(saida["resumo"]["total_open"], res_py2["total_open"])
        self.assertEqual(saida["resumo"]["novas"], res_py2["novas"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
