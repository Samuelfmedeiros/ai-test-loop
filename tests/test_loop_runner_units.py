"""Unidades do runner (`scripts/loop_runner.py`).

A API pública que o bake-off e o gate consomem, provada por import direto —
antes estas linhas só eram medidas via subprocess (cobertura 13%):

1. `ambiente_do_check` monta ambiente determinístico: nada de vazar variável
   de sessão, só base + `env_passthrough` + `env` literal;
2. `tree_binding` amarra o veredito à árvore (fora de git: `git: false`,
   nunca "limpo"); ruído do próprio gate (*-state.json, loop.json) não suja;
3. `load_config` recusa config quebrada COM mensagem (exit 2, não traceback);
4. `run_check` mede de verdade: exit code, must_match, fail_if, timeout é FAIL
   (nunca skip), e `min_passed` sem sumário é NÃO VERIFICÁVEL.
"""
import json
import os
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from scripts import loop_runner as lr  # noqa: E402


class TestAmbienteDoCheck:
    def test_base_present_e_sem_vazamento(self, monkeypatch):
        monkeypatch.setenv("PATH", "/usr/bin:/bin")
        monkeypatch.setenv("HOME", "/home/t")
        monkeypatch.setenv("SEGREDO_DA_SESSAO", "nao-deve-vazar")
        env = lr.ambiente_do_check({"cmd": "true"})
        assert env["PATH"] == "/usr/bin:/bin"
        assert env["HOME"] == "/home/t"
        assert "SEGREDO_DA_SESSAO" not in env

    def test_path_default_sem_ambiente(self, monkeypatch):
        monkeypatch.delenv("PATH", raising=False)
        assert lr.ambiente_do_check({})["PATH"] == "/usr/local/bin:/usr/bin:/bin"

    def test_passthrough_str_list_e_prefixo(self, monkeypatch):
        monkeypatch.setenv("KIMI_X", "vx")
        monkeypatch.setenv("KIMI_OUTRA", "vy")
        monkeypatch.setenv("SOLTA", "nao")
        chk = {"env_passthrough": ["KIMI_X", "KIMI_*"]}
        env = lr.ambiente_do_check(chk)
        assert env["KIMI_X"] == "vx"
        assert env["KIMI_OUTRA"] == "vy"
        assert "SOLTA" not in env

    def test_env_literal(self):
        env = lr.ambiente_do_check({"env": {"KIMI_LITERAL": 42, "OUTRA": "z"}})
        assert env["KIMI_LITERAL"] == "42"  # sempre str: subprocess exige
        assert env["OUTRA"] == "z"


class TestTreeBinding:
    def _repo(self, tmp_path):
        subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
        (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
        return tmp_path

    def test_fora_de_git(self, tmp_path):
        info = lr.tree_binding(str(tmp_path))
        assert info["git"] is False
        assert info["head"] is None
        assert info["dirty"] is None

    def test_limpo(self, tmp_path):
        info = lr.tree_binding(str(self._repo(tmp_path)))
        assert info["git"] is True
        assert info["head"] and len(info["head"]) == 40
        assert info["branch"] in ("master", "main")
        assert info["dirty"] is False
        assert len(info["diff_sha256"]) == 64

    def test_modificado_suja(self, tmp_path):
        repo = self._repo(tmp_path)
        (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        info = lr.tree_binding(str(repo))
        assert info["dirty"] is True
        assert info["dirty_files"] == 1

    def test_ruido_do_gate_nao_suja(self, tmp_path):
        repo = self._repo(tmp_path)
        (repo / "loop.json").write_text("{}\n", encoding="utf-8")
        (repo / ".loop-state.json").write_text("{}\n", encoding="utf-8")
        (repo / "loop-report-r1.json").write_text("{}\n", encoding="utf-8")
        info = lr.tree_binding(str(repo))
        assert info["dirty"] is False

    def test_untracked_real_suja(self, tmp_path):
        repo = self._repo(tmp_path)
        (repo / "codigo_novo.py").write_text("v = 1\n", encoding="utf-8")
        assert lr.tree_binding(str(repo))["dirty"] is True


class TestLoadConfig:
    def _cfg(self, tmp_path, dados):
        p = tmp_path / "loop.json"
        p.write_text(json.dumps(dados), encoding="utf-8")
        return str(p)

    def test_valida(self, tmp_path):
        cfg = lr.load_config(self._cfg(tmp_path, {
            "checks": [{"name": "t", "cmd": "true", "weight": 3, "severity": "score"}]}))
        assert cfg["threshold"] == 85  # default documentado
        assert cfg["max_rounds"] == 8
        assert cfg["name"] == tmp_path.name

    def test_inexistente(self, tmp_path):
        with pytest.raises(SystemExit, match="config not found"):
            lr.load_config(str(tmp_path / "nao.json"))

    def test_json_quebrado(self, tmp_path):
        p = tmp_path / "loop.json"
        p.write_text("{nao json", encoding="utf-8")
        with pytest.raises(SystemExit, match="not valid JSON"):
            lr.load_config(str(p))

    def test_sem_checks(self, tmp_path):
        with pytest.raises(SystemExit, match="non-empty 'checks'"):
            lr.load_config(self._cfg(tmp_path, {"checks": []}))

    def test_check_sem_cmd(self, tmp_path):
        with pytest.raises(SystemExit, match="has no 'cmd'"):
            lr.load_config(self._cfg(tmp_path, {"checks": [{"weight": 1}]}))

    def test_peso_invalido(self, tmp_path):
        with pytest.raises(SystemExit, match="positive 'weight'"):
            lr.load_config(self._cfg(tmp_path, {"checks": [{"cmd": "true", "weight": 0}]}))

    def test_threshold_nulo_vira_default(self, tmp_path):
        # 13/11/2026: setdefault não substitui nulo; sem normalizar estourava
        # em float(None) na hora do gate.
        cfg = lr.load_config(self._cfg(tmp_path, {
            "threshold": None,
            "checks": [{"cmd": "true", "weight": 1, "severity": "score"}]}))
        assert cfg["threshold"] == 85


class TestShell:
    def test_pipefail_no_linux(self):
        sh = lr._shell()
        assert "bash" in sh[0] and "pipefail" in sh


class TestKillProcessGroup:
    def test_mata_o_grupo(self):
        proc = subprocess.Popen(["sleep", "60"], start_new_session=True)
        lr._kill_process_group(proc)
        assert proc.poll() is not None  # morto, não órfão


class TestRunCheck:
    def test_passou(self, tmp_path):
        r = lr.run_check({"name": "t", "cmd": "true", "weight": 3})
        assert r["passed"] is True
        assert r["exit_code"] == 0
        assert r["reasons"] == []
        assert r["weight"] == 3.0

    def test_falhou_exit(self):
        r = lr.run_check({"name": "t", "cmd": "false", "weight": 1})
        assert r["passed"] is False
        assert "exit code 1, expected 0" in r["reasons"][0]

    def test_must_match(self):
        assert lr.run_check({"name": "t", "cmd": "echo ola-mundo",
                             "weight": 1, "must_match": "mundo"})["passed"] is True
        r = lr.run_check({"name": "t", "cmd": "echo ola",
                          "weight": 1, "must_match": "mundo"})
        assert r["passed"] is False
        assert "does not match required pattern" in r["reasons"][0]

    def test_fail_if_output_matches(self):
        r = lr.run_check({"name": "t", "cmd": "echo leaks found: 2",
                          "weight": 1, "fail_if_output_matches": r"leaks found: [1-9]"})
        assert r["passed"] is False
        assert "matched failure pattern" in r["reasons"][0]

    def test_timeout_e_falha_nunca_skip(self):
        r = lr.run_check({"name": "t", "cmd": "sleep 30", "weight": 1, "timeout_s": 1})
        assert r["passed"] is False
        assert "timed out after 1s" in r["reasons"][0]
        assert r["exit_code"] is None

    def test_ambiente_nao_vaza_e_literal_entra(self, monkeypatch):
        monkeypatch.setenv("KIMI_X", "vx")
        monkeypatch.setenv("SEGREDO_DA_SESSAO", "nao")
        r = lr.run_check({
            "name": "env", "weight": 1,
            "cmd": "python3 -c \"import os;"
                   "print(os.environ.get('KIMI_X'), os.environ.get('KIMI_LIT'),"
                   " os.environ.get('SEGREDO_DA_SESSAO'))\"",
            "env_passthrough": ["KIMI_X"], "env": {"KIMI_LIT": "lit"},
            "must_match": r"vx lit None",
        })
        assert r["passed"] is True

    def test_min_passed_sem_sumario_nao_verificavel(self):
        r = lr.run_check({"name": "t", "cmd": "echo sem sumario",
                          "weight": 1, "min_passed": 10})
        assert r["passed"] is False
        assert "NOT VERIFIABLE" in r["reasons"][0]

    def test_min_passed_com_sumario(self):
        r = lr.run_check({"name": "t", "cmd": "echo '1 passed in 0.01s'",
                          "weight": 1, "min_passed": 1})
        assert r["passed"] is True
        assert r["counts"].get("passed") == 1

    def test_skip_reprovado_sem_allow(self):
        r = lr.run_check({"name": "t", "cmd": "echo '1 passed, 2 skipped in 1s'",
                          "weight": 1, "allow_skipped": False})
        assert r["passed"] is False
        assert "skip/xfail nao conta" in r["reasons"][0]

    def test_evidencia_gravada_fora_do_repo(self, tmp_path, monkeypatch):
        monkeypatch.setattr(lr, "EVIDENCE_DIR", str(tmp_path))
        r = lr.run_check({"name": "meu check", "cmd": "echo prova-integral", "weight": 1})
        assert r["evidence_path"]
        gravado = open(r["evidence_path"], encoding="utf-8").read()
        assert "prova-integral" in gravado  # integral, não o recorte
        assert len(r["evidence_sha256"]) == 64
        assert r["evidence_lines"] >= 1

    def test_evidencia_truncada_marca_flag(self, monkeypatch):
        r = lr.run_check({"name": "t", "cmd": "python3 -c \"print('x'*20000)\"",
                          "weight": 1})
        assert r["evidence_truncated"] is True
        assert len(r["evidence"]) <= lr.MAX_OUTPUT_CHARS