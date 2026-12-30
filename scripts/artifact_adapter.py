#!/usr/bin/env python3
"""artifact_adapter — optional adapter for external evidence producers.

Extends the deterministic critic with an opt-in bridge to external analyzers and
surface auditors without coupling the runner to any private tool or local path.
It is dormant unless a config check explicitly invokes it (or the env var below
is set), so `ai-test-loop` keeps working with zero dependencies.

Contract:
    python3 scripts/artifact_adapter.py \
        --adapter "<argv of an external JSON producer>" \
        --tool <analyzer-name> [--artifact <file>] [--params-json '{...}'] \
        [--timeout-s 120] [--json]

    AI_TEST_LOOP_ADAPTER   default argv for --adapter
    AI_TEST_LOOP_ADAPTER_TOOL  default tool name

The provider is executed with a filtered environment, no shell, a hard timeout,
and is never allowed to execute the inspected artifact. It must emit JSON on
stdout with at least `"ok": true` and a digest (`sha256`, `digest`, or
`result.sha256`), unless `--artifact` is given (in which case this module hashes
the file locally).

`evidence_id` is a compound hash over (tool, sha256, params_norm), matching the
cache key shape `(tool, sha256, params)` and preventing collisions between
different analyzers looking at the same artifact.

Fail-closed: missing config, missing provider, non-zero exit, timeout, invalid
JSON, `"ok": false`, or missing digest produce `ok: false` with NO `evidence_id`
(a file digest alone is not proof of analysis) and exit code 2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time

EXCERPT_MAX = 2000
DEFAULT_TIMEOUT_S = 120
ENV_ADAPTER = "AI_TEST_LOOP_ADAPTER"
ENV_TOOL = "AI_TEST_LOOP_ADAPTER_TOOL"
PASS_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PYTHONIOENCODING")


def canon_params(params: dict) -> str:
    """Canonical JSON: key order never changes the evidence identity."""
    return json.dumps(params or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def evidence_id(tool: str, digest: str, params_norm: str) -> str:
    """Compound identity over (tool, sha256, params_norm) — 24 hex chars."""
    bruto = json.dumps([tool, digest, params_norm], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:24]


def sha256_file(path: str) -> str | None:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(65536), b""):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return None


def _digest_de(result: dict) -> str | None:
    for node in (result, result.get("result") or {}, result.get("evidence") or {}):
        if not isinstance(node, dict):
            continue
        for key in ("sha256", "digest"):
            val = node.get(key)
            if isinstance(val, str) and len(val) >= 32:
                return val
    return None


def _env_filtrado() -> dict:
    env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    env.update({k: v for k, v in os.environ.items() if k.startswith("AI_TEST_LOOP_ADAPTER_")})
    return env


def _falha(classe: str, erro: str, tool: str = "", params_norm: str = "{}") -> dict:
    return {
        "ok": False,
        "adapter": "artifact-v1",
        "classe": classe,
        "erro": erro,
        "tool": tool,
        "params_norm": params_norm,
        "evidence_id": None,
        "cache": False,
    }


def _imprime(saida: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(saida, ensure_ascii=False, sort_keys=True))
    else:
        if saida.get("ok"):
            print(f"OK evidence_id={saida['evidence_id']} tool={saida['tool']} digest={saida['digest'][:16]}")
        else:
            print(f"FALHA ({saida['classe']}): {saida['erro']}", file=sys.stderr)


def executar(argv: list[str], timeout_s: int = DEFAULT_TIMEOUT_S) -> dict:
    """Runs the external provider under a hard timeout; never uses shell=True."""
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=_env_filtrado(),
            shell=False,
            check=False,
        )
    except FileNotFoundError:
        return {"erro": f"provider NAO ENCONTRADO: {argv[0]}", "classe": "ambiente"}
    except subprocess.TimeoutExpired:
        return {"erro": f"provider TIMEOUT ({timeout_s}s)", "classe": "ambiente"}
    except OSError as exc:
        return {"erro": f"{type(exc).__name__}: {exc}", "classe": "ambiente"}

    duracao = round(time.monotonic() - t0, 2)
    try:
        resultado = json.loads(proc.stdout)
    except (ValueError, TypeError):
        return {
            "erro": "provider NAO DEVOLVEU JSON VALIDO",
            "classe": "bug",
            "resumo": proc.stdout.strip()[:EXCERPT_MAX],
            "exit": proc.returncode,
            "duracao_s": duracao,
        }
    if not isinstance(resultado, dict):
        return {"erro": "provider JSON NAO E OBJETO", "classe": "bug"}
    return {"resultado": resultado, "exit": proc.returncode, "duracao_s": duracao}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Optional external evidence adapter (fail-closed)")
    ap.add_argument("--adapter", default=os.environ.get(ENV_ADAPTER, ""), help="argv do provider externo")
    ap.add_argument("--tool", default=os.environ.get(ENV_TOOL, ""), help="nome do analisador")
    ap.add_argument("--artifact", default="", help="arquivo a hashar localmente (nunca e executado)")
    ap.add_argument("--params-json", default="{}", help="params normalizados do pedido")
    ap.add_argument("--timeout-s", type=int, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--json", action="store_true", help="uma linha JSON (padrao: humano)")
    args = ap.parse_args(argv)

    try:
        params = json.loads(args.params_json)
        if not isinstance(params, dict):
            raise ValueError("params-json deve ser objeto")
    except (ValueError, TypeError):
        saida = _falha("config", "params-json INVALIDO")
        _imprime(saida, args.json)
        return 2

    params_norm = canon_params(params)

    try:
        provider_argv = shlex.split(args.adapter) if args.adapter else []
    except ValueError:
        saida = _falha("config", "adapter argv INVALIDO", params_norm=params_norm)
        _imprime(saida, args.json)
        return 2

    if not provider_argv:
        saida = _falha("config", "adapter NAO CONFIGURADO (--adapter ou " + ENV_ADAPTER + ")", params_norm=params_norm)
        _imprime(saida, args.json)
        return 2

    tool = args.tool
    if not tool:
        saida = _falha("config", "tool NAO INFORMADO (--tool ou " + ENV_TOOL + ")", params_norm=params_norm)
        _imprime(saida, args.json)
        return 2

    digest = sha256_file(args.artifact) if args.artifact else None
    if args.artifact and not digest:
        saida = _falha("ambiente", "artefato NAO LEGIVEL", tool=tool, params_norm=params_norm)
        _imprime(saida, args.json)
        return 2

    timeout_s = args.timeout_s if args.timeout_s > 0 else DEFAULT_TIMEOUT_S
    exec_info = executar(provider_argv, timeout_s)
    if "resultado" not in exec_info:
        saida = _falha(
            exec_info.get("classe", "ambiente"),
            exec_info.get("erro", "provider FALHOU"),
            tool=tool,
            params_norm=params_norm,
        )
        _imprime(saida, args.json)
        return 2

    resultado = exec_info["resultado"]
    digest = digest or _digest_de(resultado)
    classe = str(resultado.get("classe_falha") or resultado.get("classe") or "bug")
    if not resultado.get("ok") or exec_info["exit"] != 0:
        saida = _falha(
            "ambiente" if classe == "ambiente" else classe,
            str(resultado.get("erro") or f"provider exit={exec_info['exit']}"),
            tool=tool,
            params_norm=params_norm,
        )
        _imprime(saida, args.json)
        return 2

    if not digest:
        saida = _falha("bug", "digest NAO DISPONIVEL (sem evidencia comprovada)", tool=tool, params_norm=params_norm)
        _imprime(saida, args.json)
        return 2

    eid = evidence_id(tool, digest, params_norm)
    saida = {
        "ok": True,
        "adapter": "artifact-v1",
        "evidence_id": eid,
        "tool": tool,
        "digest": digest,
        "params_norm": params_norm,
        "provider_exit": exec_info["exit"],
        "duracao_s": exec_info["duracao_s"],
        "resumo": json.dumps(resultado, ensure_ascii=False)[:EXCERPT_MAX],
    }
    _imprime(saida, args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
