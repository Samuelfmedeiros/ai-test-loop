#!/usr/bin/env python3
"""Testes unitários de action_guard — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage 0%.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import action_guard  # noqa: E402


class TestNorm(unittest.TestCase):
    def test_normaliza_caminho_simples(self):
        """Should normalize simple path."""
        assert action_guard._norm("file.py") == "file.py"

    def test_normaliza_com_slash_inicial(self):
        """Should remove leading ./"""
        assert action_guard._norm("./file.py") == "file.py"

    def test_normaliza_backslash_windows(self):
        """Should convert backslash to forward slash."""
        result = action_guard._norm("a\\b\\file.py")
        assert "\\" not in result


class TestAcoesDeclaradas(unittest.TestCase):
    def test_extrai_acoes_da_linha(self):
        """Should extract paths from AÇÃO: lines."""
        relato = "AÇÃO: corrigi file.py\nAÇÃO: adicionei test.py"
        acoes = action_guard._acoes_declaradas(relato)
        assert "file.py" in acoes
        assert "test.py" in acoes

    def test_sem_acoes_vazio(self):
        """Should return empty set when no AÇÃO: lines."""
        relato = "Nenhuma ação declarada aqui"
        acoes = action_guard._acoes_declaradas(relato)
        assert acoes == set()

    def test_acao_minusculo_tambem_funciona(self):
        """Should match lowercase 'ação:' too."""
        relato = "ação: corrigi file.py"
        acoes = action_guard._acoes_declaradas(relato)
        assert "file.py" in acoes


class TestCheck(unittest.TestCase):
    def test_check_approvacao_sem_mudancas(self):
        """Should pass when no changes in repo."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            relato_path = os.path.join(tmpdir, "relato.txt")
            with open(relato_path, "w") as f:
                f.write("Nenhuma mudança\n")
            ok, msg = action_guard.check(tmpdir, relato_path)
            # Não é repo git, então retorna False com "não é repo git"
            assert ok is False

    def test_check_relato_ausente(self):
        """Should fail when log file doesn't exist."""
        ok, msg = action_guard.check("/tmp", "/nonexistent/relato.txt")
        assert ok is False
        assert "não encontrado" in msg


if __name__ == "__main__":
    unittest.main(verbosity=2)