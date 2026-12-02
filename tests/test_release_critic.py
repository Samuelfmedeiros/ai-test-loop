#!/usr/bin/env python3
"""Testes do release critic — incluindo a sabotagem que prova que ele reprova.

Regra permanente deste ecossistema: *check que não bloqueia o defeito semeado é
documentação, não código*. Então cada check aqui roda nos dois sentidos.

Roda com `python3 tests/test_release_critic.py`, sem pytest. Não builda de
verdade (é caro): sabota fixtures em disco.
"""
import json
import os
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
sys.path.insert(0, SCRIPTS)

import release_critic as rc  # noqa: E402


def _repo_minimo(tmp: str, versao_pkg="1.3.0", versao_init="1.3.0", com_utm=True) -> str:
    raiz = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(raiz, "scripts"))
    os.makedirs(os.path.join(raiz, "ai_test_loop"))
    os.makedirs(os.path.join(raiz, "templates"))
    with open(os.path.join(raiz, "package.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "ai-test-loop", "version": versao_pkg,
                   "files": ["bin/", "scripts/", "templates/"]}, fh)
    with open(os.path.join(raiz, "ai_test_loop", "__init__.py"), "w", encoding="utf-8") as fh:
        fh.write(f'__version__ = "{versao_init}"\n')
    with open(os.path.join(raiz, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("# x\n" + ("https://skills.seu.pet/p/ai-test-loop?utm_source=npm\n"
                            if com_utm else "sem utm\n"))
    with open(os.path.join(raiz, "templates", "loop.example.json"), "w", encoding="utf-8") as fh:
        fh.write('{"name":"ex","threshold":85,"max_rounds":1,"checks":[]}')
    for nome in ("loop_runner.py", "repo_probe.py"):
        with open(os.path.join(raiz, "scripts", nome), "w", encoding="utf-8") as fh:
            fh.write("# stub\n")
    with open(os.path.join(raiz, "scripts", "sync_copies.py"), "w", encoding="utf-8") as fh:
        fh.write("import sys\nsys.exit(0)\n")
    return raiz


class TestVersaoCanais(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-rel-")

    def test_versoes_iguais_passam(self):
        raiz = _repo_minimo(self.tmp)
        ok, det, _ = rc.check_versao_canais(raiz, "1.3.0")
        self.assertTrue(ok, det)

    def test_versoes_diferentes_reprovam(self):
        raiz = _repo_minimo(self.tmp, versao_init="1.2.9")
        ok, det, _ = rc.check_versao_canais(raiz, "1.3.0")
        self.assertFalse(ok, "código defasado tem de reprovar")
        self.assertIn("diferentes", det)

    def test_versao_pedida_que_nao_bate_reprov(self):
        raiz = _repo_minimo(self.tmp)
        ok, det, _ = rc.check_versao_canais(raiz, "9.9.9")
        self.assertFalse(ok)


class TestAtribuicao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-atr-")

    def test_sem_utm_reprov(self):
        raiz = _repo_minimo(self.tmp, com_utm=False)
        ok, det, _ = rc.check_atribuicao(raiz)
        self.assertFalse(ok)
        self.assertIn("não atribui npm", det)


class TestWheelCompleto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-whl-")

    def _dist(self, raiz: str, com: list[str]):
        d = os.path.join(raiz, "dist-py")
        os.makedirs(d, exist_ok=True)
        import zipfile
        alvo = os.path.join(d, "ai_test_loop-1.3.0-py3-none-any.whl")
        with zipfile.ZipFile(alvo, "w") as zf:
            for nome in com:
                zf.writestr(f"ai_test_loop/scripts/{nome}", "# stub\n")
        return alvo

    def test_faltando_script_reprov(self):
        raiz = _repo_minimo(self.tmp)
        self._dist(raiz, ["loop_runner.py"])  # falta repo_probe.py
        ok, det, _ = rc.check_wheel_completo(raiz, "1.3.0")
        self.assertFalse(ok, "script fora do wheel tem de reprovar (armadilha 14/11)")
        self.assertIn("repo_probe.py", det)

    def test_completo_pass(self):
        raiz = _repo_minimo(self.tmp)
        self._dist(raiz, ["loop_runner.py", "repo_probe.py", "sync_copies.py"])
        ok, det, _ = rc.check_wheel_completo(raiz, "1.3.0")
        self.assertTrue(ok, det)

    def test_js_no_wheel_nao_e_falha(self):
        """O wheel Python não carrega o porte Node — exigir isso era falso positivo."""
        raiz = _repo_minimo(self.tmp)
        with open(os.path.join(raiz, "scripts", "loop_runner.js"), "w", encoding="utf-8") as fh:
            fh.write("// stub\n")
        self._dist(raiz, ["loop_runner.py", "repo_probe.py", "sync_copies.py"])
        ok, det, _ = rc.check_wheel_completo(raiz, "1.3.0")
        self.assertTrue(ok, det)


class TestSyncCopies(unittest.TestCase):
    def test_sync_divergente_reprov(self):
        tmp = tempfile.mkdtemp(prefix="atl-sync-")
        raiz = _repo_minimo(tmp)
        with open(os.path.join(raiz, "scripts", "sync_copies.py"), "w", encoding="utf-8") as fh:
            fh.write("import sys\nsys.exit(1)\n")  # simula divergência
        ok, det, _ = rc.check_sync_copies(raiz)
        self.assertFalse(ok)
        self.assertIn("divergentes", det)


if __name__ == "__main__":
    unittest.main(verbosity=2)