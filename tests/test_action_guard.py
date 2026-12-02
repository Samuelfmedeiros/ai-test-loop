#!/usr/bin/env python3
"""Testes do contrato de ação (`action_guard`) e da paridade Py/Node.

Contrato sob prova, nos dois sentidos (sem isso "bloqueia" é documentação):

1. mudança citada no relato → PASS;
2. mudança NÃO citada → FAIL, listando o arquivo (é o "fechou o jogo sem falar");
3. nenhuma ação declarada com mudanças presentes → FAIL;
4. sem mudança no repo → PASS (nada a declarar);
5. sem git → o guarda não é chamado (repo_probe não emite).

Roda com `python3 tests/test_action_guard.py`, sem pytest.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
for _p in (SCRIPTS, os.path.join(RAIZ, "ai_test_loop", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import action_guard  # noqa: E402

TEM_NODE = bool(os.popen("command -v node").read().strip())
TEM_GIT = bool(os.popen("command -v git").read().strip())


def _repo(tmp: str) -> str:
    raiz = os.path.join(tmp, "repo")
    os.makedirs(raiz)
    subprocess.run(["git", "init", "-q", raiz], capture_output=True, timeout=60)
    with open(os.path.join(raiz, "base.txt"), "w", encoding="utf-8") as fh:
        fh.write("base\n")
    subprocess.run(["git", "-C", raiz, "add", "-A"], capture_output=True, timeout=60)
    subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "base"], capture_output=True, timeout=60)
    return raiz


def _muda(raiz: str, rel: str, corpo: str) -> None:
    full = os.path.join(raiz, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(corpo))


class TestContratoAcao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-acao-")

    def _relato(self, corpo: str) -> str:
        arq = os.path.join(self.tmp, "worker.md")
        with open(arq, "w", encoding="utf-8") as fh:
            fh.write(textwrap.dedent(corpo))
        return arq

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_mudanca_citada_passa(self):
        raiz = _repo(self.tmp)
        _muda(raiz, "Assets/Print.cs", "using UnityEngine;\n")
        log = self._relato("""
            Rodada 1
            AÇÃO: corrigi o laço em Assets/Print.cs
            EVIDÊNCIA: guarda verde, exit 0
        """)
        ok, _ = action_guard.check(raiz, log)
        self.assertTrue(ok)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_mudanca_nao_citada_reprova(self):
        raiz = _repo(self.tmp)
        _muda(raiz, "Assets/Print.cs", "using UnityEngine;\n")
        log = self._relato("""
            Rodada 1
            AÇÃO: revisei o projeto
            EVIDÊNCIA: ok
        """)
        ok, detalhe = action_guard.check(raiz, log)
        self.assertFalse(ok)
        self.assertIn("Print.cs", detalhe)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_relato_vazio_com_mudanca_reprova(self):
        raiz = _repo(self.tmp)
        _muda(raiz, "base.txt", "mudei\n")
        log = self._relato("nenhuma ação\n")
        ok, detalhe = action_guard.check(raiz, log)
        self.assertFalse(ok)
        # contrato: nomeia o arquivo, não aviso genérico (medido 02/12/2026)
        self.assertIn("base.txt", detalhe)
        self.assertIn("sem ação declarada", detalhe)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_sem_mudanca_passa(self):
        raiz = _repo(self.tmp)
        log = self._relato("nada feito\n")
        ok, _ = action_guard.check(raiz, log)
        self.assertTrue(ok)

    def test_sem_git_diz_que_nao_julga(self):
        raiz = os.path.join(self.tmp, "semgit")
        os.makedirs(raiz)
        _muda(raiz, "x.txt", "x\n")
        log = self._relato("AÇÃO: x.txt\n")
        ok, detalhe = action_guard.check(raiz, log)
        self.assertFalse(ok)
        self.assertIn("não é repo git", detalhe)

    def test_relato_inexistente_reprova(self):
        raiz = os.path.join(self.tmp, "semgit2")
        os.makedirs(raiz)
        ok, detalhe = action_guard.check(raiz, os.path.join(self.tmp, "nao-existe.md"))
        self.assertFalse(ok)
        self.assertIn("relato", detalhe)


class TestParidade(unittest.TestCase):
    @unittest.skipIf(not (TEM_NODE and TEM_GIT), "node ou git ausente")
    def test_mesmo_veredito_nos_dois(self):
        d = tempfile.mkdtemp(prefix="atl-acao-par-")
        raiz = _repo(d)
        _muda(raiz, "Assets/Print.cs", "using UnityEngine;\n")
        log = os.path.join(d, "worker.md")
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("AÇÃO: mexi em Print.cs\n")
        js = os.path.join(SCRIPTS, "action_guard.js")
        proc = subprocess.run(["node", js, "--root", raiz, "--log", log],
                              capture_output=True, text=True, timeout=120)
        ok_js = proc.returncode == 0
        ok_py, det_py = action_guard.check(raiz, log)
        self.assertEqual(ok_py, ok_js, f"py={ok_py} js={ok_js}")
        self.assertEqual(("PASS " if ok_py else "FAIL ") + det_py,
                         proc.stdout.strip())


if __name__ == "__main__":
    unittest.main(verbosity=2)