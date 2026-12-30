#!/usr/bin/env python3
"""Testes do adapter opcional de evidencia externa (fail-closed, sem rede)."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import artifact_adapter as aa  # noqa: E402

DIGEST = "a" * 64
PROVIDER_OK = f'{sys.executable} -c "import json;print(json.dumps({{ \'ok\': True, \'sha256\': \'{DIGEST}\', \'toolchain\': \'x\' }}))"'


def _roda(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = aa.main([*args, "--json"])
    linha = out.getvalue().strip().splitlines()
    return rc, (json.loads(linha[-1]) if linha else None), err.getvalue()


class TestIdentidade(unittest.TestCase):
    def test_evidence_id_inclui_tool(self):
        """Mesmo artefato e params, ferramentas diferentes nao colidem."""
        a = aa.evidence_id("inspect_android_package", DIGEST, "{}")
        b = aa.evidence_id("open_binary", DIGEST, "{}")
        self.assertNotEqual(a, b)
        self.assertEqual(len(a), 24)

    def test_params_canonico_ignora_ordem(self):
        p1 = aa.canon_params({"b": 2, "a": 1})
        p2 = aa.canon_params({"a": 1, "b": 2})
        self.assertEqual(p1, p2)
        self.assertEqual(aa.evidence_id("t", DIGEST, p1), aa.evidence_id("t", DIGEST, p2))

    def test_params_mudam_identidade(self):
        self.assertNotEqual(
            aa.evidence_id("t", DIGEST, aa.canon_params({"depth": 1})),
            aa.evidence_id("t", DIGEST, aa.canon_params({"depth": 2})),
        )


class TestFailClosed(unittest.TestCase):
    def test_sem_adapter_configurado(self):
        rc, saida, _ = _roda("--tool", "inspect_android_package")
        self.assertEqual(rc, 2)
        self.assertFalse(saida["ok"])
        self.assertEqual(saida["classe"], "config")
        self.assertIsNone(saida["evidence_id"])

    def test_sem_tool(self):
        rc, saida, _ = _roda("--adapter", PROVIDER_OK)
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "config")
        self.assertIsNone(saida["evidence_id"])

    def test_params_invalidos(self):
        rc, saida, _ = _roda("--adapter", PROVIDER_OK, "--tool", "t", "--params-json", "[]")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "config")

    def test_provider_ausente(self):
        rc, saida, _ = _roda("--adapter", "/nonexistent/provider-xyz", "--tool", "t")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "ambiente")
        self.assertIsNone(saida["evidence_id"])

    def test_provider_nao_devolve_json(self):
        cmd = f'{sys.executable} -c "print(\'nao-e-json\')"'
        rc, saida, _ = _roda("--adapter", cmd, "--tool", "t")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "bug")
        self.assertIsNone(saida["evidence_id"])

    def test_provider_ok_falso_nao_carrega_evidence_id(self):
        cmd = f'{sys.executable} -c "import json;print(json.dumps({{\'ok\': False, \'classe_falha\': \'ambiente\', \'erro\': \'provider_unavailable\', \'sha256\': \'{DIGEST}\'}}))"'
        rc, saida, _ = _roda("--adapter", cmd, "--tool", "t")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "ambiente")
        self.assertIsNone(saida["evidence_id"])

    def test_provider_sem_digest_falha(self):
        cmd = f'{sys.executable} -c "import json;print(json.dumps({{\'ok\': True}}))"'
        rc, saida, _ = _roda("--adapter", cmd, "--tool", "t")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "bug")
        self.assertIsNone(saida["evidence_id"])

    def test_timeout_fecha_gate(self):
        cmd = f'{sys.executable} -c "import time;time.sleep(2)"'
        rc, saida, _ = _roda("--adapter", cmd, "--tool", "t", "--timeout-s", "1")
        self.assertEqual(rc, 2)
        self.assertEqual(saida["classe"], "ambiente")
        self.assertIn("TIMEOUT", saida["erro"])


class TestSucesso(unittest.TestCase):
    def test_evidencia_composta_e_resumo_limitado(self):
        longo = "x" * 5000
        cmd = f'{sys.executable} -c "import json;print(json.dumps({{\'ok\': True, \'result\': {{\'sha256\': \'{DIGEST}\', \'blob\': \'{longo}\'}}}}))"'
        rc, saida, _ = _roda("--adapter", cmd, "--tool", "inspect_android_package", "--params-json", '{"depth": 1}')
        self.assertEqual(rc, 0)
        self.assertTrue(saida["ok"])
        self.assertEqual(saida["digest"], DIGEST)
        expected = aa.evidence_id("inspect_android_package", DIGEST, aa.canon_params({"depth": 1}))
        self.assertEqual(saida["evidence_id"], expected)
        self.assertLessEqual(len(saida["resumo"]), aa.EXCERPT_MAX)

    def test_artifact_hashado_localmente(self):
        with tempfile.NamedTemporaryFile(delete=False) as fh:
            fh.write(b"artefato de teste")
            path = fh.name
        try:
            local_digest = aa.sha256_file(path)
            cmd = f'{sys.executable} -c "import json;print(json.dumps({{\'ok\': True}}))"'
            rc, saida, _ = _roda("--adapter", cmd, "--tool", "t", "--artifact", path)
            self.assertEqual(rc, 0)
            self.assertEqual(saida["digest"], local_digest)
            self.assertEqual(saida["evidence_id"], aa.evidence_id("t", local_digest, "{}"))
        finally:
            os.unlink(path)


class TestContratoPublico(unittest.TestCase):
    def test_sem_paths_ou_nomes_privados_no_codigo(self):
        """AGENTS.md: produto publico nao cita paths/configs locais do dono."""
        with open(os.path.join(REPO, "scripts", "artifact_adapter.py"), encoding="utf-8") as fh:
            src = fh.read()
        for proibido in ("/home/samuel", ".hermes", "roger_rea", "artex-"):
            self.assertNotIn(proibido, src)

    def test_integracao_com_loop_runner_como_check(self):
        """O adapter entra como cmd de check sem alterar o core do runner."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "loop.json")
            provider = os.path.join(tmp, "provider.py")
            with open(provider, "w", encoding="utf-8") as fh:
                fh.write(f'import json\nprint(json.dumps({{"ok": True, "sha256": "{DIGEST}"}}))\n')
            cmd = (
                f'{sys.executable} {os.path.join(REPO, "scripts", "artifact_adapter.py")} '
                f'--adapter "{sys.executable} {provider}" --tool inspect_android_package --json'
            )
            with open(cfg, "w", encoding="utf-8") as fh:
                json.dump({"name": "adapter-smoke", "threshold": 100, "checks": [
                    {"name": "external evidence", "cmd": cmd, "weight": 100}
                ]}, fh)
            import subprocess
            res = subprocess.run(
                [sys.executable, os.path.join(REPO, "scripts", "loop_runner.py"), "--config", cfg],
                capture_output=True, text=True, check=False,
            )
            self.assertIn("SCORE=100", res.stdout, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
