#!/usr/bin/env python3
"""Testes unitários de repo_probe — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage 0%.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import repo_probe  # noqa: E402


class TestCacheDir(unittest.TestCase):
    def test_cache_dir_dentro_do_repo(self):
        """Should return .cache inside repo for local paths."""
        result = repo_probe.cache_dir("/tmp/project")
        assert ".cache" in result


class TestPrepareRepo(unittest.TestCase):
    def test_prepare_repo_dentro_existente(self):
        """Should return path as-is for existing local directory."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            result = repo_probe.prepare_repo(tmpdir)
            assert result == tmpdir


class TestInconclusive(unittest.TestCase):
    def test_inconclusive_sem_checks(self):
        """Should be True when no checks were executed."""
        results = []
        assert repo_probe.inconclusive(results) is True

    def test_inconclusive_com_checks_passados(self):
        """Should be False when checks executed."""
        results = [{"name": "test", "passed": True, "weight": 100}]
        assert repo_probe.inconclusive(results) is False


class TestReclassify(unittest.TestCase):
    def test_reclassificar_mantem_resultados(self):
        """Should preserve results from checks."""
        results = [
            {"name": "test", "passed": True, "weight": 100, "reasons": []}
        ]
        novos, faltando = repo_probe.reclassify(results)
        assert len(novos) == 1


if __name__ == "__main__":
    unittest.main(verbosity=2)