"""Probe de jogo — Unity/Godot/Unreal/C#, como arquivo do registro.

Esta lógica morava dentro de `repo_probe` desde 02/12/2026. Ela sai para cá por
um motivo de desenho: stack nova entra como arquivo, não como edição do core.
Quem adicionar "Love2D amanhã" escreve um `probes/love2d.py`, não mexe no runner.

Contrato preservado: os guardas determinísticos (`game_guard.py`) continuam sendo
quem dá o veredito — este probe só decide o que emitir.
"""
from __future__ import annotations

import os
import shlex
import sys

NOME = "jogo"
PRIORIDADE = 50

_GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "scripts", "game_guard.py")

# Marcadores de conteúdo: 2ª camada de detecção. Quando os marcadores de pasta
# faltam (repo que versiona só parte do projeto), o código ainda entrega a stack.
_MARCADORES_CONTEUDO = (
    "using UnityEngine;",
    "using Godot;",
    "MonoBehaviour",
    "ProjectSettings/ProjectVersion.txt",
    "project.godot",
)


def _tem_marcador_conteudo(raiz: str) -> bool:
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in dirnames
                       if d not in ("Library", "Temp", "Logs", "node_modules", ".git",
                                    "__pycache__", "dist", "build")]
        for fn in filenames:
            if not fn.endswith((".cs", ".gd", ".tscn")):
                continue
            try:
                with open(os.path.join(dirpath, fn), "r", encoding="utf-8",
                          errors="ignore") as fh:
                    texto = fh.read(20000)
            except OSError:
                continue
            if any(m in texto for m in _MARCADORES_CONTEUDO):
                return True
    return False


def _engine(raiz: str) -> str:
    if os.path.isdir(os.path.join(raiz, "ProjectSettings")):
        return "unity"
    if os.path.isfile(os.path.join(raiz, "project.godot")):
        return "godot"
    for nome in os.listdir(raiz) if os.path.isdir(raiz) else []:
        if nome.endswith(".uproject"):
            return "unreal"
    return ""


def _cmd(root: str, check: str) -> str:
    return (f"{shlex.quote(sys.executable)} {shlex.quote(_GUARD)} "
            f"--check {check} --root {shlex.quote(root)}")


def detecta(raiz: str, ctx: dict | None = None) -> dict | None:
    ctx = ctx or {}
    # 1ª camada: marcadores de pasta/arquivo (o que o core já sabia desde 1.3.0)
    engine = _engine(raiz)
    # 2ª camada: conteúdo — projeto Unity versionado pela metade ainda é Unity
    if not engine and _tem_marcador_conteudo(raiz):
        engine = "unity-parcial"
    if not engine:
        return None

    checks: list[dict] = []
    faltando: list[dict] = []

    # 3ª camada: só emite o que a máquina consegue rodar de verdade
    tem_dotnet = _which("dotnet")
    tem_sln = _glob(raiz, ".sln")
    if engine in ("unity", "godot", "unity-parcial") and tem_sln:
        if tem_dotnet:
            checks.append({"name": "compilação do jogo", "cmd": "dotnet build -nologo -v q",
                           "weight": 30, "timeout_s": 900, "cwd": raiz})
        else:
            faltando.append({"nome": "compilação do jogo",
                             "motivo": "dotnet não instalado (Unity e Godot com C# "
                                       "compilam pelo .NET SDK)"})

    guardas = [("unity-gitignore", "caches fora do git", 10),
               ("elprint-guard", "nenhum laço sem freio", 20)]
    if engine.startswith("unity"):
        guardas.append(("unity-project", "projeto Unity completo", 10))
    if os.path.isdir(os.path.join(raiz, ".git")):
        guardas.append(("unity-untracked", "nada de cache versionado", 10))
    if _tem_log(raiz):
        guardas.append(("log-limpo", "log sem exceção ou crash", 15))
    for check, rotulo, peso in guardas:
        checks.append({"name": rotulo, "cmd": _cmd(raiz, check),
                       "weight": peso, "timeout_s": 180, "cwd": raiz})

    return {"engine": engine, "checks": checks, "faltando": faltando,
            "dicas": [f"stack detectada por probe 'jogo' ({engine})"]}


def _tem_log(raiz: str) -> bool:
    pasta = os.path.join(raiz, "Logs")
    for _dp, _dn, filenames in os.walk(pasta):
        if any(f.lower().endswith((".log", ".txt")) for f in filenames):
            return True
    return False


def _glob(raiz: str, ext: str) -> list[str]:
    achados = []
    for dirpath, dirnames, filenames in os.walk(raiz):
        if dirpath.count(os.sep) - os.path.abspath(raiz).count(os.sep) >= 2:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames
                       if d not in ("Library", "Temp", "Logs", "node_modules", ".git")]
        for fn in filenames:
            if fn.lower().endswith(ext):
                achados.append(os.path.relpath(os.path.join(dirpath, fn), raiz))
    return achados


def _which(binario: str) -> bool:
    import shutil
    return bool(shutil.which(binario))