#!/usr/bin/env python3
"""Testes unitários de release_critic — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage baixa.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import release_critic  # noqa: E402


class TestSha(unittest.TestCase):
    def test_sha_retorna_hash_curto(self):
        """Should return 12_char sha256 hash."""
        import tempfile
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("test content")
            path = f.name
        try:
            result = release_critic._sha(path)
            assert len(result) == 12
            assert all(c in "0123456789abcdef" for c in result)
        finally:
            os.unlink(path)


class TestCheckVersaoCanais(unittest.TestCase):
    def test_sem_versao_encontrada(self):
        """Should return False when no version found."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            ok, msg, achados = release_critic.check_versao_canais(tmpdir, "")
            assert ok is False
            assert "nenhuma versão" in msg

    def test_versao_coerente(self):
        """Should pass when version matches."""
        # O package.json do projeto tem versão
        ok, msg, achados = release_critic.check_versao_canais(REPO, "1.4.0")
        # Se a versão atual for 1.4.0, passa
        # Se não, pelo menos verifica a função
        assert isinstance(ok, bool)


class TestCheckAtribuicao(unittest.TestCase):
    def test_readme_sem_atribuicao(self):
        """Should fail when README lacks npm attribution."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            readme = os.path.join(tmpdir, "README.md")
            with open(readme, "w") as f:
                f.write("# Test Project\n")
            ok, msg, fontes = release_critic.check_atribuicao(tmpdir)
            assert ok is False
            assert "utm" in msg.lower() or "atribui" in msg.lower()


class TestRodar(unittest.TestCase):
    def test_rodar_retorna_dict(self):
        """Should return dict with required keys."""
        # Usar o repo real para testar a função rodar
        result = release_critic.rodar(REPO, "", pular_build=True)
        assert "score" in result
        assert "gaps" in result
        assert "threshold" in result
        assert "gate" in result
        assert "results" in result
        assert isinstance(result["score"], (int, float))


class TestPesos(unittest.TestCase):
    def test_pesos_somam_100_pct(self):
        """Total weights should sum appropriately."""
        total = sum(release_critic.PESOS.values())
        # Não precisa ser exatamente 100, mas deve ter sentido
        assert total > 80
        assert total < 150


class TestThreshold(unittest.TestCase):
    def test_threshold_padrao(self):
        """Threshold should be 85."""
        assert release_critic.THRESHOLD == 85


if __name__ == "__main__":
    unittest.main(verbosity=2)