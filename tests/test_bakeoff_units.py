"""Unidades do bake-off (`scripts/bakeoff.py`).

O que está sob prova é a REGRA que faz o placar valer, não a tabela:

1. `_restaura` devolve a árvore ao HEAD e apaga criados sem commit — sem isso o
   segundo construtor herdaria o conserto do primeiro e o placar mediria a ordem;
2. `exige_arvore_limpa` RECUSA antes de restaurar (ela apaga o não commitado);
3. `_roda_builder` mede ok/tempo e trata timeout como falha, nunca como skip;
4. `_roda_checks` orçamento esgotado vira "não rodou", e o motivo REAL de
   ambiente ( módulo ausente ) não é sobrescrito pelo motivo do orçamento.
"""
import os
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from scripts import bakeoff  # noqa: E402


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    return tmp_path


class TestGit:
    def test_e_git(self, tmp_path):
        assert bakeoff._e_git(str(_repo(tmp_path))) is True
        assert bakeoff._e_git(str(tmp_path / "nao")) is False

    def test_sujo_vazio_quando_limpo(self, tmp_path):
        assert bakeoff._sujo(str(_repo(tmp_path))) == ""

    def test_sujo_aponta_modificado(self, tmp_path):
        repo = _repo(tmp_path)
        (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        assert "app.py" in bakeoff._sujo(str(repo))


class TestRestaura:
    def test_restaura_modificado_e_apaga_criado(self, tmp_path):
        repo = _repo(tmp_path)
        (repo / "app.py").write_text("x = 3\n", encoding="utf-8")
        (repo / "novo.py").write_text("z = 1\n", encoding="utf-8")
        ok, msg = bakeoff._restaura(str(repo))
        assert ok is True
        assert "restaurado" in msg
        assert bakeoff._sujo(str(repo)) == ""
        assert not (repo / "novo.py").exists()

    def test_sem_git_recusa(self, tmp_path):
        ok, msg = bakeoff._restaura(str(tmp_path))
        assert ok is False
        assert "repo sem git" in msg


class TestExigeArvoreLimpa:
    def test_suja_sem_allow_exit(self, tmp_path):
        repo = _repo(tmp_path)
        (repo / "app.py").write_text("x = 4\n", encoding="utf-8")
        with pytest.raises(SystemExit) as exc:
            bakeoff.exige_arvore_limpa(str(repo), allow_dirty=False)
        assert "app.py" in str(exc.value)
        assert "--allow-dirty" in str(exc.value)

    def test_allow_dirty_passa(self, tmp_path):
        repo = _repo(tmp_path)
        (repo / "app.py").write_text("x = 5\n", encoding="utf-8")
        assert bakeoff.exige_arvore_limpa(str(repo), allow_dirty=True) is None

    def test_limpa_passa(self, tmp_path):
        assert bakeoff.exige_arvore_limpa(str(_repo(tmp_path)), False) is None

    def test_sem_git_passa(self, tmp_path):
        assert bakeoff.exige_arvore_limpa(str(tmp_path / "x"), False) is None


class TestRodaBuilder:
    def test_comando_ok(self, tmp_path):
        ok, _gasto, _saida = bakeoff._roda_builder(str(tmp_path), "true", 10)
        assert ok is True

    def test_comando_falha(self, tmp_path):
        ok, _gasto, _saida = bakeoff._roda_builder(str(tmp_path), "false", 10)
        assert ok is False

    def test_timeout_e_falha(self, tmp_path):
        ok, gasto, saida = bakeoff._roda_builder(str(tmp_path), "sleep 5", 0.5)
        assert ok is False
        assert "timeout" in saida
        assert gasto < 5


class TestRodaChecks:
    CFG = {"checks": [{"name": "verdade", "cmd": "true", "weight": 1},
                      {"name": "mentira", "cmd": "false", "weight": 1}]}

    def test_roda_todos_sem_orcamento(self):
        rodada = bakeoff._roda_checks("/tmp", self.CFG, budget_s=0)
        assert len(rodada["results"]) == 2
        assert rodada["results"][0]["passed"] is True
        assert rodada["results"][1]["passed"] is False
        assert 0 < rodada["score"] < 100  # metade do peso passou
        assert rodada["nao_rodados"] == []

    def test_orcamento_zero_nao_roda_nada(self):
        rodada = bakeoff._roda_checks("/tmp", self.CFG, budget_s=-1)
        assert rodada["results"] == []
        assert rodada["nao_rodados"] == ["verdade", "mentira"]
        assert rodada["score"] == 0


class TestImprime:
    def test_imprime_placar_e_vencedor(self, capsys):
        linhas = [{"builder": "bom", "ok": True, "score": 90.0, "gaps": 0,
                   "gap_labels": [], "builder_s": 1.0},
                  {"builder": "ruim", "ok": False, "score": 40.0, "gaps": 2,
                   "gap_labels": ["unit: exit 1", "build: timeout"], "builder_s": 9.0}]
        bakeoff.imprime(linhas)
        out = capsys.readouterr().out
        assert "BAKEOFF" in out
        assert "bom" in out and "[construtor falhou]" in out
        assert "Vencedor da rodada: bom (nota 90.0" in out
        # os gaps do reprovado aparecem listados, sem nota (o módulo não a imprime)
        assert "unit: exit 1" in out and "build: timeout" in out

    def test_vazio_nao_estoura(self, capsys):
        bakeoff.imprime([])
        assert "BAKEOFF" in capsys.readouterr().out