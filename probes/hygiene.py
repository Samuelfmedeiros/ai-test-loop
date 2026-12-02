"""Pacote honesto — o piso de nota para QUALQUER stack, inclusive desconhecida.

Medido 02/12/2026: repo de engine nova (ou de dados, ou de configuração) chegava
ao modo rápido e saía com "nenhum teste automático encontrado" + exit 2. Do lado
de quem usa, o produto dizia "não sirvo para você" — quando a verdade é "não sei
medir seus testes, mas sei medir seis coisas que valem para qualquer projeto".

Este probe garante o piso: nota parcial sempre, com o motivo do que falta. As
checagens são recomputadas em runtime por `hygiene_guard.py` (o probe decide o que
emitir; a guarda dá o veredito — se os dois divergirem, a guarda manda).

Pesos (total 100):

    README presente              15
    licença declarada            10
    nenhum segredo versionado    25
    nenhum .env versionado       20
    nenhum caminho pessoal       15
    .gitignore cobre o básico    15

Observação de desenho: os checks de segredo/`.env` têm peso alto mas **não são
`severity: block``** aqui de propósito — o gate de segurança do orquestrador cobre
isso com gitleaks/trufflehog e veto próprio. Duplicar o veto no modo rápido
mudaria o comportamento de todo projeto existente sem ninguém pedir.
"""
from __future__ import annotations

import os

NOME = "hygiene"
PRIORIDADE = -100  # sempre por último: é o piso, não a identidade do projeto

_PESOS = {
    "readme": 15,
    "licenca": 10,
    "segredo": 25,
    "env-versionado": 20,
    "caminho-pessoal": 15,
    "gitignore": 15,
}

_GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hygiene_guard.py")


def _cmd(root: str, check: str) -> str:
    import shlex
    import sys
    return (f"{shlex.quote(sys.executable)} {shlex.quote(_GUARD)} "
            f"--check {check} --root {shlex.quote(root)}")


def detecta(raiz: str, ctx: dict | None = None) -> dict:
    achados = (ctx or {}).get("achados") or {}
    # Sem varredura (--config), `achados` vem vazio e o probe não emite nada:
    # emitir check cego seria inventar veredito sobre um projeto que não olhamos.
    if not achados:
        return {"engine": "", "checks": [], "faltando": []}

    checks: list[dict] = []

    if not achados.get("readme"):
        checks.append({"name": "README presente", "cmd": _cmd(raiz, "readme"),
                       "weight": _PESOS["readme"], "timeout_s": 60, "cwd": raiz})

    if not achados.get("licenca"):
        checks.append({"name": "licença declarada", "cmd": _cmd(raiz, "licenca"),
                       "weight": _PESOS["licenca"], "timeout_s": 60, "cwd": raiz})

    if achados.get("segredos"):
        checks.append({"name": "nenhum segredo versionado", "cmd": _cmd(raiz, "segredo"),
                       "weight": _PESOS["segredo"], "timeout_s": 60, "cwd": raiz})

    if achados.get("env_versionado"):
        checks.append({"name": "nenhum .env versionado", "cmd": _cmd(raiz, "env-versionado"),
                       "weight": _PESOS["env_versionado"], "timeout_s": 60, "cwd": raiz})

    if achados.get("caminhos"):
        checks.append({"name": "nenhum caminho pessoal vazado",
                       "cmd": _cmd(raiz, "caminho-pessoal"),
                       "weight": _PESOS["caminho_pessoal"], "timeout_s": 60, "cwd": raiz})

    # .gitignore: julga em runtime (o inspect só olha a linha do .env).
    checks.append({"name": ".gitignore cobre o básico", "cmd": _cmd(raiz, "gitignore"),
                   "weight": _PESOS["gitignore"], "timeout_s": 60, "cwd": raiz})

    return {"engine": "", "checks": checks, "faltando": []}