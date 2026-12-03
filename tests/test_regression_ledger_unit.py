#!/usr/bin/env python3
"""Testes unitários de regression_ledger — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage 0%.
"""
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import regression_ledger  # noqa: E402


class TestAplica(unittest.TestCase):
    def test_aplica_novas_e_recorrentes(self):
        """Aplica() separa novas recorrentes e corrigidas."""
        results = [
            {"name": "a", "weight": 50, "passed": False, "reasons": ["fail"], "evidence": "error: failed"},
            {"name": "b", "weight": 50, "passed": True, "reasons": [], "evidence": "ok"},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            ledger_path = f.name
        try:
            resumo = regression_ledger.aplica(ledger_path, results)
            assert "recorrentes" in resumo
            assert "novas" in resumo
            assert "corrigidas" in resumo
            # "a" falhou - é nova, então é adicionada à lista de novas
            labels_novas = resumo["novas"]
            assert any("a" in label for label in labels_novas), f"Expected 'a' in novas, got {labels_novas}"
        finally:
            os.unlink(ledger_path)

    def test_aplica_idempotente_com_mesmos_resultados(self):
        """Segunda chamada com mesmos resultados não duplica."""
        results = [
            {"name": "test", "weight": 100, "passed": False, "reasons": ["fail"], "evidence": "error: failed"},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            ledger_path = f.name
        try:
            resumo1 = regression_ledger.aplica(ledger_path, results)
            resumo2 = regression_ledger.aplica(ledger_path, results)
            # Na segunda chamada, o recorrente é reconhecido
            assert len(resumo1["novas"]) == 1
            assert len(resumo2["recorrentes"]) == 1
        finally:
            os.unlink(ledger_path)

    def test_corrigida_aparece_quando_passa(self):
        """Quando um check que falhou anteriormente passa, é marcado como corrigido."""
        # Primeiro: falha (precisa de evidence para gerar assinatura)
        results_falha = [
            {"name": "test", "weight": 100, "passed": False, "reasons": ["fail"], "evidence": "error: failed"},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            ledger_path = f.name
        try:
            regression_ledger.aplica(ledger_path, results_falha)
            # Segundo: passa
            results_passa = [
                {"name": "test", "weight": 100, "passed": True, "reasons": [], "evidence": "ok"},
            ]
            resumo = regression_ledger.aplica(ledger_path, results_passa)
            assert len(resumo["corrigidas"]) >= 1
        finally:
            os.unlink(ledger_path)


class TestGapsDeRegressao(unittest.TestCase):
    def test_gaps_de_regressao_vazio_quando_sem_recorrentes(self):
        resumo = {"recorrentes": [], "novas": [], "corrigidas": []}
        gaps = regression_ledger.gaps_de_regressao(resumo)
        assert gaps == []

    def test_gaps_de_regressao_contem_recorrentes(self):
        resumo = {
            "recorrentes": [{"name": "test", "reasons": ["fail"]}],
            "novas": [],
            "corrigidas": []
        }
        gaps = regression_ledger.gaps_de_regressao(resumo)
        assert "test" in gaps[0]


if __name__ == "__main__":
    unittest.main(verbosity=2)