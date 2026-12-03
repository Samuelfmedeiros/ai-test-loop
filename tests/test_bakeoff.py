#!/usr/bin/env python3
"""Testes do bake-off (`scripts/bakeoff.py`).

O que está sob prova é o que faz o placar VALER, não a formatação da tabela:

1. **Repo git é obrigatório** sem `--allow-dirty`: sem restaurar estado, o segundo
   construtor herdaria o conserto do primeiro e o placar mediria a ORDEM.
2. **Placar ordenado** por nota, depois gaps, depois tempo.
3. **Construtor que falha** aparece como `ok: false` e o exit code não é 0.
4. **Construtor que conserta de verdade** Ganha de quem não conserta.

Roda com `python3 tests/test_bakeoff.py`, sem pytest.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
BAKEOFF = os.path.join(SCRIPTS, "bakeoff.py")
TEM_GIT = bool(os.popen("command -v git").read().strip())


def _repo_com_check(tmp: str) -> str:
    """Repo com um teste que passa e um que falha (o defeito a consertar)."""
    raiz = os.path.join(tmp, "proj")
    os.makedirs(raiz)
    with open(os.path.join(raiz, "pyproject.toml"), "w", encoding="utf-8") as fh:
        fh.write("[project]\nname = 'proj'\nversion = '0.1'\n")
    os.makedirs(os.path.join(raiz, "tests"))
    with open(os.path.join(raiz, "tests", "test_ok.py"), "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent("""
            def test_ok():
                assert True
        """))
    with open(os.path.join(raiz, "tests", "test_defeito.py"), "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent("""
            def test_defeito():
                assert False, "defeito semeado para o bake-off"
        """))
    with open(os.path.join(raiz, ".gitignore"), "w", encoding="utf-8") as fh:
        fh.write("__pycache__/\n")
    subprocess.run(["git", "init", "-q", raiz], capture_output=True, timeout=60)
    subprocess.run(["git", "-C", raiz, "add", "-A"], capture_output=True, timeout=60)
    subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "base"], capture_output=True, timeout=60)
    return raiz


class TestBakeoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-bake-")

    def _roda(self, raiz, builders, *extra):
        return subprocess.run([sys.executable, BAKEOFF, "--repo", raiz]
                              + sum([["--builder", b] for b in builders], []) + list(extra),
                              capture_output=True, text=True, timeout=600)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_exige_git_sem_allow_dirty(self):
        raiz = os.path.join(self.tmp, "semgit")
        os.makedirs(raiz)
        with open(os.path.join(raiz, "pyproject.toml"), "w", encoding="utf-8") as fh:
            fh.write("[project]\nname='x'\nversion='0'\n")
        proc = self._roda(raiz, ["true"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("repo git", proc.stderr.lower())

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_placar_ordena_por_nota(self):
        raiz = _repo_com_check(self.tmp)
        # "A" não faz nada; "B" conserta o teste semeado
        proc = self._roda(raiz, ["true", "sed -i 's/assert False/assert True/' tests/test_defeito.py"])
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        saida = proc.stdout
        self.assertIn("BAKEOFF", saida)
        self.assertIn("Vencedor", saida)
        self.assertGreater(saida.find("true"), 0)
        # vencedor (nota maior) vem antes no placar.
        # Medido 03/12/2026: a asserção anterior comparava posições de
        # "nota=100.0" / "nota=  0.0" — duas strings de FORMATAÇÃO. A largura
        # do campo mudou (`{:>5.1f}`) e o teste passou a reprovar por
        # alinhamento, não por placar errado. Extrai os valores e compara.
        notas = [float(n) for n in re.findall(r"nota=\s*([0-9.]+)", saida)]
        self.assertGreaterEqual(len(notas), 2, saida)
        self.assertGreater(notas[0], notas[1],
                           f"vencedor tem que ter nota maior que o outro: {notas}")

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_construtor_que_falha_fica_marcado(self):
        raiz = _repo_com_check(self.tmp)
        proc = self._roda(raiz, ["false", "sed -i 's/assert False/assert True/' tests/test_defeito.py"])
        self.assertIn("construtor falhou", proc.stdout)
        # exit 0 porque houve vencedor que rodou: o placar é de quem consertou
        self.assertEqual(proc.returncode, 0)

    def test_inguem_conserta_da_exit_nao_zero(self):
        raiz = _repo_com_check(self.tmp)
        proc = self._roda(raiz, ["false"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("construtor falhou", proc.stdout)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_repo_volta_ao_estado_original(self):
        raiz = _repo_com_check(self.tmp)
        antes = subprocess.run(["git", "-C", raiz, "status", "--porcelain"],
                               capture_output=True, text=True).stdout
        self._roda(raiz, ["sed -i 's/assert False/assert True/' tests/test_defeito.py"])
        depois = subprocess.run(["git", "-C", raiz, "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        self.assertEqual(antes, depois, "bake-off deixou o repo sujo")

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_json_tem_os_campos_do_placar(self):
        raiz = _repo_com_check(self.tmp)
        proc = self._roda(raiz, ["true"], "--json")
        dados = json.loads(proc.stdout)
        self.assertEqual(len(dados), 1)
        for campo in ("builder", "ok", "score", "gaps", "builder_s", "checks_s"):
            self.assertIn(campo, dados[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)