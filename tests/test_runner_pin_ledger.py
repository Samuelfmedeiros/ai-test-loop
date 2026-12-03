"""Identidade do critic: o que o pin do orquestrador congela e trava.

Contexto medido 03/12/2026 (rodada 2 do loop, gap `runner_drift`): o
orquestrador (FORA do repo) guarda o hash de `scripts/loop_runner.py` e injeta
`ROGER_RUNNER_PY_SHA256`. Com hash divergente o gate sai `GATE=blocked ... 
motivo=runner_drift`, exit 3. O caso legitimo exige
`--approve-runner --approve-runner-reason "<motivo>"` — aceitar sem motivo nao
e aceitar.

Este arquivo trava o CONTRATO do pin de dentro do repo, porque o drift so
aparece no relatorio de quem avalia:

  1. os 3 exemplares do runner (canonica + espelho skill + espelho wheel) tem
     o mesmo hash — pin que mede a canonica e usuario que instalou o pacote
     nao podem discordar;
  2. `runner_fingerprint()` mede os MESMOS arquivos que o pin mede;
  3. pin divergente bloqueia (py e js), pin igual nao bloqueia, pin vazio nao
     bloqueia e aprovar sem motivo continua bloqueado;
  4. os DOIS caminhos de import do runner exportam a mesma API (regressao do
     fallback que nao re-exportava CHECK_KEYS/TOP_LEVEL_KEYS/...).

Rodar: python3 -m pytest tests/test_runner_pin_ledger.py -q
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
PY_RUNNER = RAIZ / "scripts" / "loop_runner.py"
JS_RUNNER = RAIZ / "scripts" / "loop_runner.js"
SCRIPTS = RAIZ / "scripts"
ESPELHOS = [
    RAIZ / "skills" / "ai-test-loop" / "scripts",
    RAIZ / "ai_test_loop" / "scripts",
]
TEM_NODE = shutil.which("node") is not None

CFG = {
    "name": "pin", "threshold": 50, "max_rounds": 2,
    "checks": [{"name": "ok", "cmd": "true", "weight": 100}],
}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _cfg(tmp_path: Path) -> Path:
    p = tmp_path / "pin.json"
    p.write_text(json.dumps(CFG), encoding="utf-8")
    return p


def _roda(cmd, cfg: Path, env_extra=None, args=()):
    env = dict(os.environ)
    env.pop("ROGER_RUNNER_PY_SHA256", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([*cmd, "--config", str(cfg), *args],
                          capture_output=True, text=True,
                          cwd=str(cfg.parent), env=env)


PY_CMD = [sys.executable, str(PY_RUNNER)]
JS_CMD = ["node", str(JS_RUNNER)]
RUNNERS = [(PY_CMD, "py")]
if TEM_NODE:
    RUNNERS.append((JS_CMD, "js"))

IDS = [r[1] for r in RUNNERS]


# ------------------------------------------------------------------ espelhos
def test_espelhos_tem_o_mesmo_hash_do_runner_canonico():
    """Pin que mede a canonica e instalacao que usa o espelho tem de bater.

    Medido 03/12/2026 no commit 34db0fa: a canonica avancou e os dois espelhos
    ficaram com a versao anterior. Aqui o hash dos 3 exemplares e comparado.
    """
    canonico = _sha(PY_RUNNER)
    for alvo in ESPELHOS:
        assert (alvo / "loop_runner.py").exists(), f"espelho ausente: {alvo}"
        assert _sha(alvo / "loop_runner.py") == canonico, (
            f"{alvo / 'loop_runner.py'} defasado do canonico — "
            f"rode python3 scripts/sync_copies.py")
    if TEM_NODE:
        js_canonico = _sha(JS_RUNNER)
        for alvo in ESPELHOS:
            assert _sha(alvo / "loop_runner.js") == js_canonico, (
                f"{alvo / 'loop_runner.js'} defasado do canonico")


def test_runner_fingerprint_mede_o_arquivo_que_o_pin_congela():
    """`runner_fingerprint()` tem de hashear loop_runner.py + loop_runner.js.

    Enquanto ele medir outro arquivo (ex.: `__file__`, gate_core.py), o
    orquestrador acusa `runner_drift` para sempre: dois hashes de coisas
    diferentes nunca coincidem.
    """
    sys.path.insert(0, str(SCRIPTS))
    try:
        import gate_core  # noqa: PLC0415
    finally:
        sys.path.pop(0)
    fp = gate_core.runner_fingerprint()
    assert fp["py_sha256"] == _sha(PY_RUNNER), (
        "py_sha256 nao mede scripts/loop_runner.py — o pin nunca vai bater")
    assert fp["js_sha256"] == _sha(JS_RUNNER), (
        "js_sha256 nao mede scripts/loop_runner.js")


# ----------------------------------------------------------- pin x veredito
def _esta_bloqueado(out) -> bool:
    return "motivo=runner_drift" in (out.stdout or "") + (out.stderr or "")


@pytest.mark.parametrize("cmd,nome", RUNNERS, ids=IDS)
def test_pin_divergente_bloqueia(cmd, nome, tmp_path):
    cfg = _cfg(tmp_path)
    errado = "0" * 64
    r = _roda(cmd, cfg, {"ROGER_RUNNER_PY_SHA256": errado})
    assert _esta_bloqueado(r), (
        f"[{nome}] hash de pin diferente do runner nao bloqueou — "
        f"stdout={r.stdout!r}")
    assert r.returncode == 3, f"[{nome}] drift deveria sair com exit 3"


@pytest.mark.parametrize("cmd,nome", RUNNERS, ids=IDS)
def test_pin_igual_nao_bloqueia(cmd, nome, tmp_path):
    cfg = _cfg(tmp_path)
    certo = _sha(PY_RUNNER)
    r = _roda(cmd, cfg, {"ROGER_RUNNER_PY_SHA256": certo})
    assert not _esta_bloqueado(r), (
        f"[{nome}] pin certo acusou drift: {r.stdout!r}")
    assert r.returncode == 0, f"[{nome}] score 100 com pin certo tem de passar"


@pytest.mark.parametrize("cmd,nome", RUNNERS, ids=IDS)
def test_pin_vazio_nao_acusar_drift(cmd, nome, tmp_path):
    """Pin ausente/env vazio NAO pode bloquear: `bool("")` e falso.

    O gap da rodada 2 vinha de um pin sem valor (`... != None`): o runner so
    compara quando existe hash esperado, sem hash nao ha o que comparar.
    """
    cfg = _cfg(tmp_path)
    for valor in ("", None):
        env = {"ROGER_RUNNER_PY_SHA256": valor} if valor is not None else None
        r = _roda(cmd, cfg, env)
        assert not _esta_bloqueado(r), (
            f"[{nome}] pin {valor!r} bloqueou sem ter o que comparar")
        assert r.returncode == 0


@pytest.mark.parametrize("cmd,nome", RUNNERS, ids=IDS)
def test_aprovar_sem_motivo_nao_e_aprovacao(cmd, nome, tmp_path):
    cfg = _cfg(tmp_path)
    r = _roda(cmd, cfg, {"ROGER_RUNNER_PY_SHA256": "0" * 64},
              args=("--approve-runner",))
    assert _esta_bloqueado(r), (
        f"[{nome}] --approve-runner sem motivo aprovou runner alterado")
    assert r.returncode == 3


@pytest.mark.parametrize("cmd,nome", RUNNERS, ids=IDS)
def test_aprovar_com_motivo_destrava(cmd, nome, tmp_path):
    cfg = _cfg(tmp_path)
    r = _roda(cmd, cfg, {"ROGER_RUNNER_PY_SHA256": "0" * 64},
              args=("--approve-runner", "--approve-runner-reason",
                    "fix medido: hash novo legitimo, ver commit"))
    assert not _esta_bloqueado(r), (
        f"[{nome}] motivo explicito nao destravou: {r.stdout!r}")


# --------------------------------------------------------- paridade de API
_PROBE = (
    "import importlib.util, json, sys\n"
    "spec = importlib.util.spec_from_file_location('lr_probe', sys.argv[1])\n"
    "m = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(m)\n"
    "sys.path.insert(0, sys.argv[2])\n"
    "import gate_core\n"
    "pub = [n for n in dir(gate_core) if not n.startswith('__')]\n"
    "print(json.dumps({'expostos': sorted(n for n in pub if hasattr(m, n)),"
    " 'faltando': sorted(n for n in pub if not hasattr(m, n))}))\n"
)


def _probe_api(cwd: Path):
    r = subprocess.run([sys.executable, "-c", _PROBE, str(PY_RUNNER), str(SCRIPTS)],
                       capture_output=True, text=True, cwd=str(cwd))
    assert r.returncode == 0, f"probe falhou: {r.stderr}"
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_ramos_de_import_expoem_a_mesma_api():
    """Pacote (`from scripts.gate_core`) e direto (`from gate_core`) === API.

    Medido 03/12/2026: carregado pelo caminho direto (pytest faz
    spec_from_file_location sem o RAIZ no sys.path) o runner caia no
    `except ImportError`, que nao re-exportava nada alem de 8 nomes —
    `mod.CHECK_KEYS` explodia com AttributeError e tests/
    test_fingerprint_schema.py ficava vermelho.
    """
    via_pacote = _probe_api(RAIZ)       # sys.path[0] = '' -> raiz do repo
    via_direto = _probe_api(SCRIPTS)    # sys.path[0] = '' -> scripts/
    assert via_pacote == via_direto, (
        f"os dois caminhos de import exportam APIs diferentes: "
        f"só no pacote={set(via_pacote['expostos']) - set(via_direto['expostos'])}, "
        f"só no direto={set(via_direto['expostos']) - set(via_pacote['expostos'])}")
    assert not via_direto["faltando"], (
        f"nomes de gate_core NAO re-exportados por loop_runner.py: "
        f"{via_direto['faltando']}")