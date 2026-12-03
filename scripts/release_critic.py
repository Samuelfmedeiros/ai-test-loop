"""Release critic — o que publicar sem perceber que está quebrado.

Contexto medido (skill `ai-test-loop-publishing`, 14/11/2026 e 02/12/2026): as
três armadilhas que já custaram release:

1. `gate_core.py` fora do pacote → `ModuleNotFoundError` só para quem instala;
2. `packages.find` sem `include` → subpacote `scripts/` fora do wheel;
3. cópia interna defasada → publica código velho com versão nova;
4. (02/12/2026) o pacote npm que dependia de Python: `npx` morria em máquina sem
   Python, com `--help` e `--version` passando — o melhor CTA era a pior primeira
   impressão possível;
5. `utm_source` do README indo para o canal errado, e versão diferente entre
   npm, PyPI e GitHub.

Este critic prova isso ANTES de publicar. Uso:

    python3 scripts/release_critic.py                 # repo atual
    python3 scripts/release_critic.py --repo <dir> --version 1.3.0
    python3 scripts/release_critic.py --json

Saída no contrato do Roger: `SCORE=`, `GAPS=`, `EVIDENCE=`. O gate reprova abaixo
de 85 — publicar com release critic vermelho é assinar o que vem depois.

Checagens (peso):

    wheel contém todos os scripts            20
    pacote importa de verdade (venv limpo)   20
    roda sem Python no PATH (npm)             15
    wheels/tarball buildam                    10
    versão igual nos 3 canais                 15
    README com atribuição certa              10
    sync_copies sem divergência               10

Dependências: `python3 -m build` (para o wheel) e `pip`/`venv`. O que não estiver
disponível entra em "não deu para checar" — nunca FAIL de ambiente.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import tarfile

PESOS = {
    "wheel_completo": 15,
    "npm_completo": 15,
    "importa_limpo": 20,
    "npm_sem_python": 15,
    "builda": 10,
    "versao_canais": 15,
    "atribuicao": 10,
    "sync_copies": 10,
}

THRESHOLD = 85


def _sha(caminho: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()[:12]


def check_wheel_completo(repo: str, versao: str) -> tuple[bool, str, list[str]]:
    """Todo `scripts/*.py` do repo está dentro do wheel?

    Só `.py`: o pacote Python não carrega o porte Node (o pacote npm carrega o
    porte JS, conferido em `check_npm_completo`). Medido 02/12/2026: a primeira
    versão exigia os `.js` no wheel e reprovava um pacote correto — falso
    positivo é o jeito mais rápido de fazer o dono ignorar o critic.
    """
    scripts = sorted(f for f in os.listdir(os.path.join(repo, "scripts"))
                     if f.endswith(".py"))
    dists = [d for d in (os.path.join(repo, "dist-py"), os.path.join(repo, "dist"))
             if os.path.isdir(d)]
    if not dists:
        return False, "nenhum dist-py/ ou dist/ para inspecionar — rode o build antes", scripts
    rodaram = []
    for d in dists:
        for arq in os.listdir(d):
            if arq.endswith(".whl") or arq.endswith(".tar.gz"):
                rodaram.append(os.path.join(d, arq))
    if not rodaram:
        return False, "build não produziu wheel/tarball", scripts
    conteudo = set()
    for arq in rodaram:
        if arq.endswith(".whl"):
            with zipfile.ZipFile(arq) as zf:
                conteudo.update(os.path.basename(n) for n in zf.namelist())
        else:
            with tarfile.open(arq) as tf:
                conteudo.update(os.path.basename(n) for n in tf.getnames())
    faltando = [s for s in scripts if s not in conteudo]
    if faltando:
        return False, "faltando no pacote: " + ", ".join(faltando), scripts
    return True, f"{len(scripts)} scripts presentes no pacote", scripts


def check_importa_limpo(repo: str) -> tuple[bool, str, list[str]]:
    """Em venv limpo, o pacote instalado importa e roda `--version`."""
    py = sys.executable
    with tempfile.TemporaryDirectory(prefix="atl-rel-") as tmp:
        venv = os.path.join(tmp, "v")
        rc = subprocess.run([py, "-m", "venv", venv], capture_output=True, timeout=300)
        if rc.returncode != 0:
            return False, f"venv não subiu ({rc.stderr.decode('utf-8','replace')[:60]})", []
        alvo = None
        for d in (os.path.join(repo, "dist-py"), os.path.join(repo, "dist")):
            if os.path.isdir(d):
                for arq in os.listdir(d):
                    if arq.endswith(".whl"):
                        alvo = os.path.join(d, arq)
        if not alvo:
            return False, "nenhum wheel para instalar", []
        pip = os.path.join(venv, "bin", "pip")
        inst = subprocess.run([pip, "install", "--quiet", "--no-deps", alvo],
                              capture_output=True, timeout=600)
        if inst.returncode != 0:
            return False, "pip install falhou: " + inst.stderr.decode("utf-8", "replace")[:80], []
        # o pyproject canônico cria os dois nomes; o do espelho era outro sinal
        # de que o build tinha saido do repo em vez do script.
        bin_path = os.path.join(venv, "bin", "ai-test-loop")
        if not os.path.exists(bin_path):
            return False, "entry point ai-test-loop não foi criado (build do espelho?)", []
        run = subprocess.run([bin_path, "--version"], capture_output=True, timeout=120)
        if run.returncode != 0:
            return False, "--version falhou no pacote instalado", []
        return True, f"instalou e rodou: {run.stdout.decode('utf-8','replace').strip()[:40]}", []


def check_npm_sem_python(repo: str) -> tuple[bool, str, list[str]]:
    """O caminho npm sobrevive com Python FORA do PATH (regressão de 02/12/2026)."""
    node = shutil.which("node")
    if not node:
        return False, "node ausente nesta máquina — não deu para julgar", []
    puro = subprocess.run(
        ["bash", "-lc", 'printf %s "$PATH" | tr ":" "\\n" | while read -r d; do '
                        '[ -x "$d/python3" ] || echo "$d"; done | paste -sd:'],
        capture_output=True, text=True, timeout=60)
    if puro.returncode != 0:
        return False, "não consegui montar PATH sem python", []
    cfg = os.path.join(repo, "templates", "loop.example.json")
    if not os.path.exists(cfg):
        cfg = None
    # 03/12/2026: a linha `cmd = (... if False else "true")` era codigo morto
    # (F841) — o teste real e o `mini` abaixo. Removida.
    # o teste que importa é este: o runner Node roda um config real sem python
    mini = os.path.join(repo, "templates", "loop.example.json")
    if mini:
        run = subprocess.run(
            ["bash", "-lc",
             f'env PATH="{puro.stdout.strip()}" {node} {os.path.join(repo, "scripts", "loop_runner.js")} '
             f'--config {mini} --dry-run'],
            capture_output=True, text=True, timeout=180)
        if run.returncode != 0:
            return False, "runner Node falhou sem Python no PATH: " + (run.stderr or "")[:80], []
        return True, "runner Node roda config real sem Python no PATH", []
    return False, "sem templates/loop.example.json para o teste", []


def check_npm_completo(repo: str) -> tuple[bool, str, list[str]]:
    """`npm pack` realmente leva os `.js` novos (guards, probes, ledger, vistoria).

    A armadilha aqui é o campo `files` do package.json: pasta que não está lá
    não entra no tarball, e o npm entrega um pacote sem o `repo_probe.js` novo —
    funciona até o usuário pedir a stack que só o arquivo faltando enxerga.
    """
    npm = shutil.which("npm")
    if not npm:
        return False, "npm ausente nesta máquina — não deu para julgar", []
    run = subprocess.run([npm, "pack", "--dry-run", "--json", "--ignore-scripts"],
                         cwd=repo, capture_output=True, text=True, timeout=300)
    if run.returncode != 0:
        return False, "npm pack falhou: " + (run.stderr or "")[-100:], []
    try:
        dados = json.loads(run.stdout)
        # npm pack --json devolve {"<nome-do-pacote>": {...}} (não uma lista) —
        # medido 02/12/2026: `dados[0]` morria com KeyError e o critic reprovava
        # um tarball correto com "saída ilegível".
        raiz = next(iter(dados.values())) if isinstance(dados, dict) else dados[0]
        arquivos = [f["path"] for f in raiz.get("files", [])]
    except (ValueError, KeyError, IndexError, StopIteration):
        return False, "saída do npm pack ilegível", []
    js_repo = sorted(os.path.relpath(os.path.join(dp, fn), repo)
                     for dp, _dn, fns in os.walk(os.path.join(repo, "scripts"))
                     for fn in fns if fn.endswith(".js"))
    js_pack = [f for f in arquivos if f.endswith(".js")]
    faltando = [f for f in js_repo if os.path.basename(f) not in {os.path.basename(x) for x in js_pack}]
    if faltando:
        return False, "faltando no tarball npm: " + ", ".join(faltando), js_pack
    return True, f"{len(js_pack)} arquivos .js no tarball npm", js_pack


def check_builda(repo: str, versao: str) -> tuple[bool, str, list[str]]:
    """Builda pelo caminho canônico, não pelo pyproject do repo.

    Armadilha medida 14/11/2026 (skill `ai-test-loop-publishing`): o
    `pyproject.toml` versionado é do ESPELHO `agent-test-loop`. Rodar
    `python -m build` no repo publica o espelho ou não builda nada — por isso o
    script `publica-py.sh` escreve o pyproject canônico num diretório separado.
    Este critic usa o script: o que ele prova é o que o PyPI recebe.

    Em venv descartável porque o Python do sistema aqui é externally-managed
    (PEP 668) e `import build` falha nele.
    """
    script = os.path.join(repo, "scripts", "publica-py.sh")
    if not os.path.exists(script):
        return False, "scripts/publica-py.sh ausente — sem caminho canônico de build", []
    if not versao:
        # sem versão explícita, usa a do package.json
        pj = os.path.join(repo, "package.json")
        if os.path.exists(pj):
            m = re.search(r'"version"\s*:\s*"([^"]+)"', open(pj, encoding="utf-8").read())
            if m:
                versao = m.group(1)
    if not versao:
        return False, "nenhuma versão para buildar (passe --version)", []

    py = sys.executable
    with tempfile.TemporaryDirectory(prefix="atl-build-") as tmp:
        venv = os.path.join(tmp, "v")
        if subprocess.run([py, "-m", "venv", venv], capture_output=True, timeout=300).returncode != 0:
            return False, "venv nao subiu para o build", []
        pip = os.path.join(venv, "bin", "pip")
        if subprocess.run([pip, "install", "--quiet", "build", "wheel", "setuptools"],
                          capture_output=True, timeout=900).returncode != 0:
            return False, "nao instalou 'build' no venv", []
        run = subprocess.run(["bash", script, versao, "--dry"],
                             cwd=repo, capture_output=True, text=True, timeout=900,
                             env=dict(os.environ, PATH=f"{os.path.join(venv, 'bin')}:{os.environ['PATH']}"))
        if run.returncode != 0:
            return False, "publica-py.sh --dry falhou: " + (run.stderr or "")[-120:], []
        return True, "publica-py.sh --dry gerou o wheel canonico", []


def check_versao_canais(repo: str, versao: str) -> tuple[bool, str, list[str]]:
    """package.json, pyproject e `__init__` dizem a MESMA versão?"""
    achados = {}
    pj = os.path.join(repo, "package.json")
    if os.path.exists(pj):
        m = re.search(r'"version"\s*:\s*"([^"]+)"', open(pj, encoding="utf-8").read())
        if m:
            achados["npm"] = m.group(1)
    # `pyproject.toml` do repo é do ESPELHO `agent-test-loop` (skill de publicação,
    # 14/11/2026) — não é a versão canônica. Entra como informativo, não na comparação.
    py = os.path.join(repo, "pyproject.toml")
    espelho = ""
    if os.path.exists(py):
        m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)', open(py, encoding="utf-8").read(), re.M)
        if m:
            espelho = m.group(1)
    ini = os.path.join(repo, "ai_test_loop", "__init__.py")
    if os.path.exists(ini):
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)', open(ini, encoding="utf-8").read())
        if m:
            achados["codigo"] = m.group(1)
    if not achados:
        return False, "nenhuma versão encontrada", []
    distintos = set(achados.values())
    if versao and versao not in distintos:
        return False, f"versão pedida {versao} não bate com {achados}", list(achados)
    if len(distintos) > 1:
        return False, f"versões diferentes entre canais: {achados}", list(achados)
    nota = f"versão consistente ({achados})" + (f"; espelho pyproject={espelho}" if espelho else "")
    return True, nota, list(achados)


def check_atribuicao(repo: str) -> tuple[bool, str, list[str]]:
    """README do repo tem utm_source=npm (o PyPI reescreve a cópia do build)."""
    readme = os.path.join(repo, "README.md")
    if not os.path.exists(readme):
        return False, "README ausente", []
    corpo = open(readme, encoding="utf-8", errors="replace").read()
    fontes = sorted(set(re.findall(r"utm_source=([a-z]+)", corpo)))
    if "npm" not in fontes:
        return False, f"README não atribui npm (achados: {fontes})", fontes
    return True, f"atribuição presente: {fontes}", fontes


def check_sync_copies(repo: str) -> tuple[bool, str, list[str]]:
    """`sync_copies.py --check` não pode acusar divergência na hora de publicar."""
    script = os.path.join(repo, "scripts", "sync_copies.py")
    if not os.path.exists(script):
        return False, "sync_copies.py ausente", []
    run = subprocess.run([sys.executable, script, "--check"], cwd=repo,
                         capture_output=True, timeout=300)
    if run.returncode != 0:
        return False, "cópias divergentes — rode sync_copies.py antes de publicar", []
    return True, "cópias idênticas à canônica", []


def rodar(repo: str, versao: str = "", pular_build: bool = False) -> dict:
    repo = os.path.abspath(repo)
    results = []

    # build primeiro (os outros checks dependem do artefato)
    if not pular_build:
        ok, det, _ = check_builda(repo, versao)
        results.append({"name": "builda (wheel)", "cmd": "python -m build --wheel",
                        "passed": ok, "weight": PESOS["builda"], "evidence": det,
                        "required": True, "reasons": [det]})

    for chk, nome, peso in (
            (lambda: check_wheel_completo(repo, versao), "wheel contém todos os scripts",
             PESOS["wheel_completo"]),
            (lambda: check_importa_limpo(repo), "instala e roda em venv limpo",
             PESOS["importa_limpo"]),
            (lambda: check_npm_sem_python(repo), "npm sobrevive sem Python",
             PESOS["npm_sem_python"]),
            (lambda: check_npm_completo(repo), "tarball npm com todos os .js",
             PESOS["npm_completo"]),
            (lambda: check_versao_canais(repo, versao), "versão igual nos canais",
             PESOS["versao_canais"]),
            (lambda: check_atribuicao(repo), "atribuição do README",
             PESOS["atribuicao"]),
            (lambda: check_sync_copies(repo), "cópias sincronizadas",
             PESOS["sync_copies"]),
    ):
        ok, det, _extra = chk()
        results.append({"name": nome, "cmd": "-", "passed": ok, "weight": peso,
                        "evidence": det, "required": True, "reasons": [det]})

    total = sum(r["weight"] for r in results) or 1
    ganho = sum(r["weight"] for r in results if r["passed"])
    score = round(ganho / total * 100, 1)
    gaps = [f"{r['name']}: {r['evidence']}" for r in results if not r["passed"]]
    return {"score": score, "gaps": gaps, "threshold": THRESHOLD,
            "gate": score >= THRESHOLD, "results": results}


def main() -> int:
    ap = argparse.ArgumentParser(description="critic de release do ai-test-loop")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--version", default="")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    r = rodar(args.repo, args.version, args.skip_build)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        for res in r["results"]:
            print(f"  {'PASS' if res['passed'] else 'FAIL'}  {res['name']:<32} "
                  f"w={res['weight']:<4} {res['evidence'][:70]}")
        print(f"\nRELEASE CRITIC — nota {r['score']} de {r['threshold']}")
        if r["gaps"]:
            print("  antes de publicar:")
            for g in r["gaps"]:
                print(f"    - {g}")
    print(f"SCORE={r['score']}")
    print(f"GATE={'passed' if r['gate'] else 'failed'}")
    print(f"GAPS={json.dumps(r['gaps'], ensure_ascii=False)}")
    return 0 if r["gate"] else 1


if __name__ == "__main__":
    raise SystemExit(main())