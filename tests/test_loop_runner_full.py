#!/usr/bin/env python3
"""Testes focados em loop_runner.py — cobrir mais casos.

Medido 12/11/2026: coverage 4% apenas pelos subprocesses.
"""
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import loop_runner  # noqa: E402


class TestLoadConfig(unittest.TestCase):
    def test_load_config_com_threshold(self):
        """Should load config with threshold."""
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            cfg = {"name": "test", "threshold": 90, "checks": [{"name": "t", "cmd": "true", "weight": 100}]}
            json.dump(cfg, f)
            path = f.name
        try:
            result = loop_runner.load_config(path)
            assert result["threshold"] == 90
        finally:
            os.unlink(path)

    def test_load_config_sem_checks_erro(self):
        """Should exit when no checks defined."""
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            cfg = {"name": "test"}
            json.dump(cfg, f)
            path = f.name
        try:
            with self.assertRaises(SystemExit):
                loop_runner.load_config(path)
        finally:
            os.unlink(path)

    def test_load_config_check_sem_cmd_erro(self):
        """Should exit when check has no cmd."""
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            cfg = {"checks": [{"name": "t", "weight": 100}]}
            json.dump(cfg, f)
            path = f.name
        try:
            with self.assertRaises(SystemExit):
                loop_runner.load_config(path)
        finally:
            os.unlink(path)


class TestShell(unittest.TestCase):
    def test_shell_funciona(self):
        """Should return a valid shell command list."""
        result = loop_runner._shell()
        assert isinstance(result, list)
        assert len(result) >= 2  # cmd + args

    def test_shell_e_cacheado(self):
        """Should cache shell result."""
        first = loop_runner._shell()
        second = loop_runner._shell()
        assert first is second  # Same object reference due to caching


class TestAmbienteDoCheck(unittest.TestCase):
    def test_ambiente_basico(self):
        """Should return dict with PATH."""
        chk = {"cmd": "echo test", "weight": 100}
        env = loop_runner.ambiente_do_check(chk)
        assert isinstance(env, dict)
        assert "PATH" in env


class TestTreeBinding(unittest.TestCase):
    def test_tree_binding_sem_git(self):
        """Should return git: False when not in repo."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = loop_runner.tree_binding(tmpdir)
            assert result["git"] is False


if __name__ == "__main__":
    unittest.main(verbosity=2)