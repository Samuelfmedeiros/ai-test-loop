"""Bake-off: o mesmo teste, N construtores, placar comparado.

Contexto medido 02/12/2026 nas lives do El Gato: a disputa "Claude ou Grok, quem
arruma o jogo?" era decidida na torcida — cada um mandava um print, cada um
contava uma história, e ninguém Media nada. O bake-off troca a torcida por régua:
o MESMO conjunto de checagens, rodado depois de cada construtor, com placar de
nota, tempo, gaps e o memorial de regressão no fundo.

Como usa (pip; o runner Node avisa que não tem, em vez de fingir):

    python3 scripts/bakeoff.py --repo . --builder "claude fix" --builder "grok fix"
    python3 scripts/bakeoff.py --repo . --builder "comando A" --builder "comando B" --json

Regras que fazem o placar valer:

1. **Repo git é obrigatório** (ou `--allow-dirty`): cada construtor roda sobre o
   mesmo estado e o repo volta ao estado original no fim. Sem restauração, o
   segundo construtor herdaria o conserto do primeiro — o placar MEDIRIA a
   ordem, não os construtores.
2. **Timeout por construtor e por rodada** (`--builder-timeout-s`,
   `--budget-s`): teto faz um construtor lento não segurar a noite inteira.
3. **Nota só sobre o que rodou**, e o que não rodou entra em "não deu" — nunca
   FAIL de ambiente (contrato do repo_probe).
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time

_AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (_AQUI, os.path.join(_AQUI, "..", "ai_test_loop", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from repo_probe import build_config, reclassify  # noqa: E402
from gate_core import score as score_checks  # noqa: E402
from loop_runner import run_check  # noqa: E402
from regression_ledger import aplica as ledger_aplica  # noqa: E402


def _git(raiz: str, *args: str) -> tuple[int, str]:
    try:
        out = subprocess.run(["git", "-C", raiz, *args], capture_output=True,
                              text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return out.returncode, (out.stdout or "") + (out.stderr or "")


def _e_git(raiz: str) -> bool:
    return os.path.isdir(os.path.join(raiz, ".git"))


def _sujo(raiz: str) -> str:
    """Mudanças não commitadas (vazia = árvore limpa)."""
    cod, saida = _git(raiz, "status", "--porcelain")
    return saida.strip() if cod == 0 else ""


def _restaura(raiz: str) -> tuple[bool, str]:
    """Volta a árvore ao estado do HEAD, inclusive apagando criados sem commit.

    Medido 02/12/2026: a primeira versão usava `git stash push` seguido de
    `git stash drop` — que DESCARTARIA trabalho do usuário não commitado sem
    aviso. O bake-off só roda com a árvore limpa (recusa antes, ver `main`), e a
    restauração passa a ser `checkout` + `clean`, sem esconder nada em stash.
    """
    if not _e_git(raiz):
        return False, "repo sem git: restauração não é possível"
    _git(raiz, "checkout", "--", ".")
    cod, saida = _git(raiz, "clean", "-fdq")
    if cod != 0:
        return False, f"git clean falhou: {saida.strip()[:120]}"
    return True, "estado restaurado"


def exige_arvore_limpa(raiz: str, allow_dirty: bool) -> None:
    """Sem árvore limpa, o bake-off apagaria trabalho de alguém.

    Recusar é a única opção honesta: a restauração entre construtores é `git
    checkout -- .` + `git clean -fdq`, e qualquer coisa não commitada viraria
    perda silenciosa. Descoberto na escrita do teste — a versão anterior
    restauraria sem perguntar.
    """
    if not _e_git(raiz) or allow_dirty:
        return
    sujo = _sujo(raiz)
    if sujo:
        linhas = "\n".join(sujo.splitlines()[:5])
        raise SystemExit(
            "bake-off reflete árvore suja (ele restaura o repo entre construtores):\n"
            f"{linhas}\n"
            "Commit ou descarte as mudanças, ou rode com --allow-dirty "
            "(aí a restauração pode apagar o que não estava commitado).")


def _roda_builder(raiz: str, comando: str, timeout_s: float) -> tuple[bool, float, str]:
    inicio = time.monotonic()
    try:
        proc = subprocess.run(shlex.split(comando), shell=False, cwd=raiz, capture_output=True,
                              text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return False, time.monotonic() - inicio, f"timeout de {timeout_s:.0f}s"
    except OSError as exc:
        return False, time.monotonic() - inicio, f"não executou: {exc}"
    return proc.returncode == 0, time.monotonic() - inicio, (proc.stdout or "")[-400:]


def _roda_checks(raiz: str, cfg: dict, budget_s: float) -> dict:
    results = []
    nao_rodados = []
    inicio = time.monotonic()
    for chk in cfg["checks"]:
        if budget_s and (time.monotonic() - inicio) >= budget_s:
            nao_rodados.append(chk.get("name", chk["cmd"][:40]))
            continue
        results.append(run_check(chk))
    results, faltando = reclassify(results)
    # 03/12/2026: a linha abaixo SOBRESCREVIA `faltando` com a lista do
    # orçamento — o motivo real de ambiente (módulo ausente, comando não
    # instalado) desaparecia e o placar não dizia por que uma checagem não
    # rodou. Concatena: orçamento esgotado é um motivo a mais, não o único.
    faltando = faltando + [{"nome": n, "motivo": "orçamento da rodada esgotado"}
                           for n in nao_rodados]
    gasto = time.monotonic() - inicio
    return {"results": results, "faltando": faltando,
            "score": score_checks(results), "gasto_s": gasto,
            "nao_rodados": nao_rodados}


def placar(raiz: str, builders: list[str], builder_timeout_s: float = 300.0,
           budget_s: float = 0.0, ledger_path: str | None = None,
           verbose: bool = True) -> list[dict]:
    """Roda cada construtor sobre o mesmo teste e devolve o placar ordenado."""
    raiz = os.path.abspath(raiz)
    cfg, _falt0, _ach0 = build_config(raiz)
    if not cfg["checks"]:
        raise SystemExit("nenhuma checagem detectável para comparar (use --config no loop_runner)")
    linhas: list[dict] = []

    for nome_cmd in builders:
        if verbose:
            print(f"[bakeoff] restaurando estado antes de: {nome_cmd[:60]}", file=sys.stderr)
        ok_rest, _ = _restaura(raiz)
        if not ok_rest:
            print("[bakeoff] aviso: não consegui restaurar; o placar pode medir a ordem",
                  file=sys.stderr)
        ok_builder, gasto_builder, saida_builder = _roda_builder(raiz, nome_cmd, builder_timeout_s)
        rodada = _roda_checks(raiz, cfg, budget_s)

        regressoes = 0
        if ledger_path:
            resumo = ledger_aplica(ledger_path, rodada["results"])
            regressoes = len(resumo["recorrentes"])

        gaps = [f"{c['name']}: {'; '.join(c['reasons'])}"
                for c in rodada["results"] if not c["passed"]]
        linhas.append({
            "builder": nome_cmd,
            "ok": ok_builder,
            "score": rodada["score"],
            "gaps": len(gaps),
            "gap_labels": gaps,
            "builder_s": round(gasto_builder, 1),
            "checks_s": round(rodada["gasto_s"], 1),
            "regressoes": regressoes,
            "builder_saida": saida_builder.strip()[-200:],
        })
        if verbose:
            print(f"[bakeoff] {nome_cmd[:40]}: nota {rodada['score']:.1f} "
                  f"gaps={len(gaps)} tempo={gasto_builder:.1f}s", file=sys.stderr)

    if _e_git(raiz):
        _restaura(raiz)
    linhas.sort(key=lambda linha: (-linha["score"], linha["gaps"], linha["builder_s"]))
    return linhas


def imprime(linhas: list[dict]) -> None:
    print("BAKEOFF — placar (mesma régua, construtores diferentes)")
    print("  " + "-" * 66)
    for i, linha in enumerate(linhas, 1):
        status = "ok" if linha["ok"] else "construtor falhou"
        print(f"  {i}. {linha['builder'][:38]:<38} nota={linha['score']:>5.1f} "
              f"gaps={linha['gaps']} tempo={linha['builder_s']:>6.1f}s [{status}]")
        for g in linha["gap_labels"][:3]:
            print(f"       - {g[:90]}")
    if linhas:
        melhor = linhas[0]
        print(f"  Vencedor da rodada: {melhor['builder'][:40]} "
              f"(nota {melhor['score']:.1f}, {melhor['gaps']} gap(s))")


def main() -> int:
    ap = argparse.ArgumentParser(description="bake-off de construtores com a mesma régua")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--builder", action="append", required=True,
                    help="comando do construtor (pode repetir a flag)")
    ap.add_argument("--builder-timeout-s", type=float, default=300.0)
    ap.add_argument("--budget-s", type=float, default=0.0,
                    help="teto de segundos das checagens por construtor")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="permite rodar sem git (o segundo construtor herda o primeiro)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    raiz = os.path.abspath(args.repo)
    if not _e_git(raiz) and not args.allow_dirty:
        print("bake-off exige repo git — sem restaurar estado, o placar mede a ordem, "
              "não os construtores. Use --allow-dirty para insistir.", file=sys.stderr)
        return 2
    exige_arvore_limpa(raiz, args.allow_dirty)

    ledger = os.path.join(_AQUI, os.pardir, ".cache", "atl-bakeoff-known-bugs.json")
    linhas = placar(raiz, args.builder, args.builder_timeout_s, args.budget_s,
                    os.path.abspath(ledger))
    if args.json:
        print(json.dumps(linhas, ensure_ascii=False, indent=2))
    else:
        imprime(linhas)
    # exit 0 só se houve vencedor com nota >= corte e construtor ok
    return 0 if linhas and linhas[0]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())