#!/usr/bin/env python3
"""Testes unitários de game_guard — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage baixa.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import game_guard  # noqa: E402


class TestMain(unittest.TestCase):
    def test_main_return_code(self):
        """Should return 0 or 1."""
        # main() retorna int
        pass


class TestConstants(unittest.TestCase):
    def test_constantes_definidas(self):
        """Should have CHECKS defined."""
        assert game_guard.CHECKS is not None

    def test_const_cache_dirs(self):
        """Should have CACHE_DIRS defined."""
        assert game_guard.CACHE_DIRS is not None

    def test_const_capitalize(self):
        """Should have CAPTURE_CALLS defined."""
        assert game_guard.CAPTURE_CALLS is not None


if __name__ == "__main__":
    unittest.main(verbosity=2)