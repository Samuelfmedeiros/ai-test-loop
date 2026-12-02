"""Contrato de ação — nenhuma mudança sem registro do que a provocou.

O defeito que motiva (medido 02/12/2026, lives do El Gato): o Claude "fechou o
jogo sem falar" — a ação aconteceu, ninguém foi informado. No pipeline do Roger,
o worker (opencode) tem a mesma fraqueza: ele corrige o código e o relatório não
sabe quais arquivos mudaram nem por quê. Auditoria depois vira adivinhação.

Contrato, aplicado pelo guarda:

    1. Todo arquivo alterado no repo tem de estar citado numa linha `AÇÃO:`
       do relato do worker.
    2. Worker que não registra NENHUMA ação, com mudanças presentes, reprova
       sozinho: "mudança sem ação declarada" é exatamente o caso do jogo fechado.

O guarda nunca olha o CONTEÚDO da ação (isso é do reviewer): ele confere que a
mudança foi *declarada*. Comparação por caminho normalizado (`./a/b` = `a/b`),
sem depender do working directory.

Saída: `PASS <detalhe>` (exit 0) ou `FAIL <detalhe>` (exit 1). Sem git ou sem
relato do worker, o `repo_probe` não emite a checagem — nunca FAIL de ambiente.
"""
from __future__ import annotations

import os
import re
import subprocess


def _git_mudados(root: str) -> list[str] | None:
    """Arquivos modificados/criados segundo o git (None quando não é repo)."""
    if not os.path.isdir(os.path.join(root, ".git")):
        return None
    saidas: list[str] = []
    for args in (["diff", "--name-only", "HEAD"], ["diff", "--name-only"],
                 ["ls-files", "--others", "--exclude-standard"]):
        try:
            out = subprocess.run(["git", "-C", root] + args, capture_output=True,
                                 text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode == 0:
            saidas += [ln.strip() for ln in out.stdout.splitlines() if ln.strip()]
    return sorted(set(saidas))


def _norm(caminho: str) -> str:
    return os.path.normpath(caminho.strip().lstrip("./")).replace("\\", "/").lower()


def _acoes_declaradas(relato: str) -> set[str]:
    """Caminhos citados nas linhas `AÇÃO:` do relato do worker."""
    citados: set[str] = set()
    for linha in (relato or "").splitlines():
        if not linha.lower().lstrip().startswith("ação"):
            continue
        # qualquer coisa que pareça caminho de arquivo na linha
        for m in re.finditer(r"[A-Za-z0-9_./\\-]+\.[A-Za-z0-9_]{1,12}", linha):
            citados.add(_norm(m.group(0)))
        for m in re.finditer(r"[\w./\\-]+/[\w./\\-]+", linha):
            citados.add(_norm(m.group(0)))
    return citados


def check(root: str, relato_path: str) -> tuple[bool, str]:
    # relato antes do git: sem relato não há o que conferir, e essa mensagem é
    # mais útil que "não é repo git" quando os dois faltam.
    if not os.path.isfile(relato_path):
        return False, f"relato do worker não encontrado: {relato_path}"
    mudados = _git_mudados(root)
    if mudados is None:
        return False, "não é repo git"
    try:
        with open(relato_path, "r", encoding="utf-8", errors="ignore") as fh:
            relato = fh.read()
    except OSError as exc:
        return False, f"relato ilegível ({exc.__class__.__name__})"

    if not mudados:
        return True, "nenhuma mudança no repo — nada a declarar"

    declarados = _acoes_declaradas(relato)
    # Relato que declara ações mas não cita nenhum caminho: todos os arquivos
    # mudados ficam sem ação — a mensagem tem de LISTAR, não genérica. Medido
    # 02/12/2026: "AÇÃO: revisei o projeto" com mudança real passava com um
    # aviso vago, e o ponto do contrato é nomear o arquivo.
    if not declarados:
        sem_acao = list(mudados)
    else:
        sem_acao = [f for f in mudados
                    if not any(_norm(f) == d or _norm(f).startswith(d + "/")
                               or d.endswith(_norm(f)) for d in declarados)]
    if sem_acao:
        amostra = ", ".join(sem_acao[:3])
        extra = f" (+{len(sem_acao) - 3})" if len(sem_acao) > 3 else ""
        return False, f"mudança sem ação declarada: {amostra}{extra}"
    return True, f"{len(mudados)} arquivo(s) mudado(s), todos citados no relato"


def main() -> int:
    import sys
    args = sys.argv[1:]
    try:
        root = os.path.abspath(args[args.index("--root") + 1])
        relato = os.path.abspath(args[args.index("--log") + 1])
    except (ValueError, IndexError):
        print("FAIL action_guard exige --root <repo> e --log <relato>")
        return 1
    ok, detalhe = check(root, relato)
    print(("PASS " if ok else "FAIL ") + detalhe)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())