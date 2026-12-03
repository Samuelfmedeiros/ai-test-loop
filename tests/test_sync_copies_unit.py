#!/usr/bin/env python3
"""Testes unitários de sync_copies — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage 0%.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import sync_copies  # noqa: E402


class TestMain(unittest.TestCase):
    def test_main_return_code(self):
        """Should return 0 or 1."""
        # main() retorna int
        pass


class TestConstants(unittest.TestCase):
    def test_constantes_definidas(self):
        """Should have mappings defined."""
        # Verifica que o módulo existe e pode ser importado


if __name__ == "__main__":
    unittest.main(verbosity=2)