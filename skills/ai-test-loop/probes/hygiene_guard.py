"""Guarda do pacote honesto — recomputa em runtime, não confia no que o probe viu.

Regra que define o valor disto: um check só vale se ele **medir de novo**. O probe
(`probes/hygiene.py`) decide *quais* checagens emitir olhando o projeto; a guarda
decide o *veredito* relendo o projeto no momento em que roda. Se os dois
divergirem, a guarda manda — é ela que produz a nota.

Saída: `PASS <detalhe>` (exit 0) ou `FAIL <detalhe>` (exit 1). Sem exit 2: quem
não pode julgar não é chamado (o probe só emite o que o projeto tem como julgar).

Uso: `python3 probes/hygiene_guard.py --check <nome> --root <pasta>`
"""
from __future__ import annotations

import os
import re
import sys

SENSITIVE = (".env", ".env.local", ".env.production", "id_rsa", "credentials.json",
             "secrets.yml", "secrets.yaml")

SECRET_PATTERNS = (
    ("chave OpenAI/Anthropic", r"\b(?:sk-[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9\-_]{20,})"),
    ("chave AWS", r"\bAKIA[0-9A-Z]{16}\b"),
    ("token GitHub", r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    ("chave privada", r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ("senha escrita à mão", r"""(?i)\b(?:password|passwd|senha)\s*[:=]\s*["'][^"'\s]{8,}["']"""),
)

CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".rb", ".php", ".java",
            ".cs", ".sh", ".yml", ".yaml", ".json", ".toml", ".env", ".md", ".cfg", ".ini"}

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build",
             ".next", "target", ".mypy_cache", ".pytest_cache", "coverage", ".tox",
             "site-packages", ".ruff_cache", "vendor", "Library", "Temp", "Logs"}

_GITIGNORE_MINIMO = (".env", "__pycache__", "node_modules", "dist", "build", ".venv")


def _nomes(root: str) -> list[str]:
    try:
        return os.listdir(root)
    except OSError:
        return []


def _walk(root: str, max_bytes: int = 400_000):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".venv")]
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext and ext not in CODE_EXT:
                continue
            full = os.path.join(dirpath, fn)
            try:
                if os.path.getsize(full) > max_bytes:
                    continue
                with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                    yield os.path.relpath(full, root), fh.read()
            except OSError:
                continue


def _git_tracked(root: str) -> set[str] | None:
    import shutil
    import subprocess
    if not shutil.which("git") or not os.path.isdir(os.path.join(root, ".git")):
        return None
    try:
        out = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True,
                             text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return {ln.strip() for ln in out.stdout.splitlines() if ln.strip()}


def check_readme(root: str) -> tuple[bool, str]:
    nomes = _nomes(root)
    if any(n.lower().startswith("readme") for n in nomes):
        return True, "README encontrado"
    return False, "sem README — ninguém sabe o que rodar aqui"


def check_licenca(root: str) -> tuple[bool, str]:
    nomes = _nomes(root)
    if any(n.lower().startswith(("license", "licence", "copying")) for n in nomes):
        return True, "licença declarada"
    return False, "sem licença — uso externo fica indefinido"


def check_segredo(root: str) -> tuple[bool, str]:
    achados = []
    for rel, texto in _walk(root):
        for rotulo, pat in SECRET_PATTERNS:
            if re.search(pat, texto):
                achados.append(f"{rel} ({rotulo})")
                break
    if achados:
        return False, "segredo versionado: " + "; ".join(achados[:3])
    return True, "nenhum segredo óbvio versionado"


def check_env_versionado(root: str) -> tuple[bool, str]:
    tracked = _git_tracked(root)
    if tracked is None:
        # sem git não há versionamento: o probe não emite este check
        return False, "não é repo git"
    sujos = sorted(t for t in tracked if os.path.basename(t) in SENSITIVE)
    if sujos:
        return False, "arquivo de segredo versionado: " + ", ".join(sujos[:3])
    return True, "nenhum arquivo de segredo versionado"


def check_caminho(root: str) -> tuple[bool, str]:
    pat = re.compile(r"(?:/home/[a-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/|[A-Z]:\\\\Users\\\\[^\\\\]+)")
    achados = []
    for rel, texto in _walk(root):
        if pat.search(texto):
            achados.append(rel)
    if achados:
        return False, "caminho pessoal vazado em: " + ", ".join(achados[:3])
    return True, "nenhum caminho pessoal vazado"


def check_gitignore(root: str) -> tuple[bool, str]:
    arq = os.path.join(root, ".gitignore")
    if not os.path.isfile(arq):
        return False, "sem .gitignore"
    with open(arq, "r", encoding="utf-8", errors="ignore") as fh:
        corpo = fh.read()
    faltando = [d for d in _GITIGNORE_MINIMO if not _ignora(corpo, d)]
    if faltando:
        return False, ".gitignore não cobre: " + ", ".join(faltando)
    return True, ".gitignore cobre o básico"


def _ignora(gitignore: str, nome: str) -> bool:
    for linha in gitignore.splitlines():
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        sem = limpa.rstrip("/")
        if sem == nome or limpa == f"{nome}/" or sem == f"/{nome}":
            return True
    return False


CHECKS = {
    "readme": check_readme,
    "licenca": check_licenca,
    "segredo": check_segredo,
    "env-versionado": check_env_versionado,
    "caminho-pessoal": check_caminho,
    "gitignore": check_gitignore,
}


def main() -> int:
    args = sys.argv[1:]
    try:
        nome = args[args.index("--check") + 1]
        root = os.path.abspath(args[args.index("--root") + 1])
    except (ValueError, IndexError):
        print("FAIL hygiene_guard exige --check <nome> e --root <pasta>")
        return 1
    fn = CHECKS.get(nome)
    if fn is None:
        print(f"FAIL check desconhecido: {nome}")
        return 1
    ok, detalhe = fn(root)
    print(("PASS " if ok else "FAIL ") + detalhe)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())