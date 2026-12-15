"""Reproducao do gap runner_drift.

O pin do Roger (fora do repo, mantido por roger-runner-pin.py) congela o hash
do critic para o avaliado nao poder reescrever o codigo que aprova a entrega.
Hash divergente -> `GATE=blocked ... motivo=runner_drift`, exit 3.

Este teste compara o hash JS pinado (interface suportada `pin env --key js`)
com o hash real de scripts/loop_runner.js. Antes do re-pin falha (reproduz o
gap: pin apontava js=6d5550e5694629d1, runner em js=1af7d7815f161797);
depois do re-pin passa (verifica a correcao). E um guarda de regressao: qualquer
mudanca futura em scripts/loop_runner.js sem re-pin correspondente o faz cair.

Rodar: python3 -m pytest tests/test_runner_pin_integracao.py -q
"""
import hashlib
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
RUNNER_JS = RAIZ / "scripts" / "loop_runner.js"
PIN_PY = "/home/samuel/.hermes/hermes-agent/venv/bin/python3"
PIN_SCRIPT = "/home/samuel/.hermes/scripts/roger-runner-pin.py"
REPO = str(RAIZ)


def _hash_sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


@pytest.mark.skipif(not Path(PIN_SCRIPT).exists(), reason="roger-runner-pin.py nao esta disponível neste host")
def test_pin_js_bate_com_runner_js():
    """O hash JS pinado deve bater com scripts/loop_runner.js (sem drift)."""
    r = subprocess.run(
        [PIN_PY, PIN_SCRIPT, "env", "--key", "js", "--root", REPO],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, f"pin env falhou: rc={r.returncode} stderr={r.stderr.strip()}"
    pinado = (r.stdout or "").strip()
    assert pinado, "pin env devolveu hash vazio — nao ha pin para js"
    atual = _hash_sha256(RUNNER_JS)
    assert pinado == atual, (
        "runner_drift: o pin JS esta defasado em relacao a scripts/loop_runner.js. "
        f"pinado={pinado[:16]}... atual={atual[:16]}... "
        f"Repine com justificativa: {PIN_PY} {PIN_SCRIPT} pin --root {REPO} --by <quem/motivo>"
    )
