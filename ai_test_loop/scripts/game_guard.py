"""Guardas determinísticas de projeto de jogo — o caso que o modo rápido não via.

Contexto medido em 02/12/2026 com as lives do El Gato (Super Hero Royale, Unity/C#):
o método antigo olhava o repositório, via um jogo Unity como "projeto sem teste
detectável" e devolvia *"nada chegou a rodar"*. O jogo ficava sem nota — e é
justamente onde a qualidade mais quebra:

  - projeto Unity sem `Library/` no .gitignore versiona gigabytes e estoura token
    de agente antes de qualquer análise;
  - pasta `Library/` ou `Temp/` versionada polui cada varredura;
  - ferramenta que tira print dentro de `Update()` ou de `while (true)` — o
    "El Print" que estourou o limite de tokens dele na live;
  - `Debug.Log` no mesmo laço, queimando tokens sem ninguém perceber.

Regras deste módulo (as mesmas do `repo_probe`):

1. **Nunca inventar veredito.** Só é chamado quando o projeto tem o que checar
   (existe `.gitignore`, é repo git, existe `Assets/`). O que não dá para julgar
   não vira FAIL: o `repo_probe` simplesmente não emite a checagem.
2. **Saída de uma linha, com prefixo.** `PASS <detalhe>`, `FAIL <detalhe>`.
   Exit 0 = passou, 1 = reprovou. Nada de exit 2: quem não pode julgar não roda.
3. **Espelho Node obrigatório.** `game_guard.js` implementa os mesmos checks com a
   mesma saída; o teste de paridade roda o mesmo fixture nos dois (ver
   `tests/test_game_project.py`).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

# Pastas do Unity que NUNCA devem estar versionadas. A lista é a documentada pelo
# próprio Unity (collaborate.unity3d.com "Unity .gitignore"), copiada aqui para o
# check não depender de rede.
CACHE_DIRS = ("Library", "Temp", "Logs", "Obj", "obj", "Build", "Builds")

# Chamadas que capturam imagem — o formato do "El Print".
CAPTURE_CALLS = (
    r"Application\s*\.\s*CaptureScreenshot",
    r"ScreenCapture\s*\.\s*CaptureScreenshot",
    r"System\s*\.\s*IO\s*\.\s*File\s*\.\s*Copy\s*\(\s*[" + '"' + r"]?[^" + '"' + r"]*\.png",
)

# Laços sem condição de parada ou quadro a quadro.
LOOP_SEMPRE = (
    r"while\s*\(\s*(?:true|1|!0)\s*\)",
    r"for\s*\(\s*;\s*;\s*\)",
    r"for\s*\(\s*;;\s*\)",
)

# Evidência de que o laço tem freio (throttle, cooldown, timer, repetição limitada).
TEM_FREIO = (
    r"%\s*\d+",                       # a cada N quadros
    r"Time\s*\.\s*time",              # cooldown por tempo
    r"Time\s*\.\s*deltaTime",
    r"Time\s*\.\s*frameCount",
    r"InvokeRepeating",
    r"\.Invoke\s*\(",
    r"new\s+System\s*\.\s*Threading\s*\.\s*Timer",
    r"Timer",
    r"async\s+Task",
    r"await\s+Task",
    r"yield\s+return",
    r"coroutine",
    r"WaitForSeconds",
)


def _raiz(args: list[str]) -> str:
    try:
        i = args.index("--root")
        return os.path.abspath(args[i + 1])
    except (ValueError, IndexError):
        print("FAIL game_guard exige --root <pasta>")
        raise SystemExit(1)


def _check_nome(args: list[str]) -> str:
    try:
        return args[args.index("--check") + 1]
    except (ValueError, IndexError):
        print("FAIL game_guard exige --check <nome>")
        raise SystemExit(1)


def _arquivos_cs(root: str, max_bytes: int = 300_000):
    """Arquivos .cs do projeto, ignorando as pastas de cache do Unity."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in ("Library", "Temp", "Logs", "obj", "Obj", "Build",
                                    "Builds", ".git", "node_modules", "__pycache__")]
        for fn in filenames:
            if not fn.endswith(".cs"):
                continue
            full = os.path.join(dirpath, fn)
            try:
                if os.path.getsize(full) > max_bytes:
                    continue
                with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                    yield os.path.relpath(full, root), fh.read()
            except OSError:
                continue


def _linhas(texto: str, padrao: re.Pattern) -> list[int]:
    achados = []
    for n, linha in enumerate(texto.splitlines(), 1):
        if padrao.search(linha):
            achados.append(n)
    return achados


def check_unity_project(root: str) -> tuple[bool, str]:
    """`ProjectSettings/ProjectVersion.txt` existe e tem versão pinada."""
    arq = os.path.join(root, "ProjectSettings", "ProjectVersion.txt")
    if not os.path.isfile(arq):
        return False, "ProjectSettings/ProjectVersion.txt não existe — a pasta não é um projeto Unity versionado"
    try:
        with open(arq, "r", encoding="utf-8", errors="ignore") as fh:
            corpo = fh.read()
    except OSError as exc:
        return False, f"ProjectVersion.txt ilegível ({exc.__class__.__name__})"
    m = re.search(r"m_EditorVersion:\s*([0-9][\w.\-]*)", corpo)
    if not m:
        return False, "ProjectVersion.txt sem m_EditorVersion — versão do editor não está pinada"
    return True, f"editor pinado em {m.group(1)}"


def check_gitignore(root: str) -> tuple[bool, str]:
    """.gitignore cobre as pastas de cache do Unity."""
    arq = os.path.join(root, ".gitignore")
    if not os.path.isfile(arq):
        return False, "sem .gitignore — Library/, Temp/ e Logs/ podem ser versionados"
    with open(arq, "r", encoding="utf-8", errors="ignore") as fh:
        corpo = fh.read()
    faltando = [d for d in ("Library", "Temp", "Logs", "obj") if not _ignora(corpo, d)]
    if faltando:
        return False, ".gitignore não ignora: " + ", ".join(faltando)
    return True, "caches do cofre fora do git"


def _ignora(gitignore: str, nome: str) -> bool:
    for linha in gitignore.splitlines():
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        sem_barra = limpa.rstrip("/")
        if sem_barra == nome or limpa == nome + "/" or sem_barra == "/" + nome:
            return True
        if limpa.startswith("/") and limpa.lstrip("/").rstrip("/") == nome:
            return True
    return False


def check_nada_versionado(root: str) -> tuple[bool, str]:
    """Nenhum arquivo das pastas de cache está no índice do git."""
    if not os.path.isdir(os.path.join(root, ".git")):
        # Sem git não há o que versionar; o repo_probe não emite este check.
        return False, "não é repo git"
    try:
        out = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True,
                             text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"git não respondeu ({exc.__class__.__name__})"
    if out.returncode != 0:
        return False, "git ls-files falhou"
    sujos = [f for f in out.stdout.splitlines()
             if f.split("/", 1)[0] in CACHE_DIRS and "/.gitignore" not in f]
    if sujos:
        amostra = ", ".join(sujos[:3])
        extra = f" (+{len(sujos) - 3})" if len(sujos) > 3 else ""
        return False, f"{len(sujos)} arquivo(s) de cache versionado(s): {amostra}{extra}"
    return True, "nenhum arquivo de cache no git"


# Métodos do Unity que rodam a cada quadro: freio obrigatório para qualquer
# captura ou log dentro deles.
POR_QUADRO = ("Update", "FixedUpdate", "LateUpdate", "OnGUI", "OnRenderObject")

# Janela de decisão: quantas linhas acima da chamada procurar a assinatura
# do método por-quadro ou do laço infinito. 30 cobre um Update() com corpo real
# sem custar memória.
JANELA = 30


def _laço_no_linha_anterior(linhas: list[str], n: int) -> tuple[bool, str, int] | None:
    """Existe método por-quadro ou laço infinito por trás da chamada da linha `n`?

    Devolve (achou, tipo, linha_de_início). Duas formas são aceitas:

    - método Unity por-quadro (`Update`, `FixedUpdate`, `LateUpdate`, `OnGUI`) —
      assinatura na mesma linha (método de uma linha) ou numa das anteriores;
    - laço sem parada (`while (true)`, `for(;;)`) na mesma linha ou antes.

    Substituiu a extração de método por chaves: quebrava em método de uma linha
    (`void Update() { Capture(); }`) e um guarda que erra o caso comum não serve.
    """
    n_antes = linhas[n - 1] if n >= 1 else ""
    m = re.search(r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:\{|$)", n_antes)
    if m and m.group(1) in POR_QUADRO:
        return True, m.group(1), n
    if re.search("|".join(LOOP_SEMPRE), n_antes):
        return True, "laço infinito", n
    for i in range(n - 2, max(-1, n - 2 - JANELA), -1):
        linha = linhas[i]
        mm = re.search(r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{?\s*$", linha)
        if mm and mm.group(1) in POR_QUADRO:
            return True, mm.group(1), i + 1
        if re.search("|".join(LOOP_SEMPRE), linha):
            return True, "laço infinito", i + 1
        if re.match(r"^\s*[}\]]?\s*$", linha):
            continue
    return None


def _sem_a_chamada(linha: str, padroes) -> str:
    """A linha sem a chamada — mantém o que vem antes dela (possível freio)."""
    for pad in padroes:
        m = re.search(pad, linha)
        if m:
            return linha[:m.start()]
    return linha


def check_elprint(root: str) -> tuple[bool, str]:
    """Ferramenta que tira print (ou loga) dentro de laço sem freio.

    É a assinatura do que estourou o limite de tokens na live: captura em `Update()`
    ou dentro de `while (true)`/`for(;;)` sem throttle. Falha listando arquivo e
    linha, para o worker saber onde cortar o laço.

    Regra que custou um teste quebrado e agora é fixada: **o freio tem de estar
    FORA da linha da chamada.** `CaptureScreenshot("shot-" + Time.frameCount + ".png")`
    menciona `Time.frameCount` no nome do arquivo — se a própria linha contasse como
    evidência de throttle, o defeito original passaria por aprovado.
    """
    achados: list[str] = []
    for rel, texto in _arquivos_cs(root):
        linhas = texto.splitlines()
        capturas: list[int] = []
        for pad in CAPTURE_CALLS:
            capturas += _linhas(texto, re.compile(pad))
        logs = _linhas(texto, re.compile(r"Debug\s*\.\s*Log"))
        alvos = set(capturas)
        chamadas = sorted(alvos if alvos else set(logs))
        if not chamadas:
            continue
        tipo = "captura de tela" if alvos else "Debug.Log"
        padroes = CAPTURE_CALLS if alvos else (r"Debug\s*\.\s*Log",)
        encontrou = None
        for n in chamadas:
            alvo = _laço_no_linha_anterior(linhas, n)
            if not alvo:
                continue
            _, _, ini = alvo
            # Região = da assinatura até a chamada. Nas linhas de chamada fica só
            # o que vem ANTES dela: `if (c++ % 300 == 0) Application.Capture(...)`
            # tem o throttle à esquerda, e cortar a linha inteira esconderia o
            # freio e reprovaria um código correto (medido duas vezes hoje).
            regiao = []
            for i in range(ini, n + 1):
                linha = linhas[i - 1]
                if i in chamadas:
                    linha = _sem_a_chamada(linha, padroes)
                regiao.append(linha)
            tem_freio = any(re.search(p, "\n".join(regiao)) for p in TEM_FREIO)
            if not tem_freio:
                encontrou = n
                break  # um por arquivo basta
        if encontrou:
            achados.append(f"{rel}:{encontrou} ({tipo})")
    if achados:
        amostra = "; ".join(achados[:3])
        extra = f" (+{len(achados) - 3} arquivos)" if len(achados) > 3 else ""
        return False, f"laço sem freio: {amostra}{extra}"
    return True, "nenhum laço de captura/log sem throttle"


# Assinaturas de que o jogo (ou o Editor) morreu durante a importação/boot.
# Só o que é inquestionável: exceção reconhecida, crash do processo ou o
# "Fatal Error" do Unity. Erro de console de jogo (vermelho no Debug) NÃO entra:
# não há como separar log de desenvolvimento de log de falha sem o Editor.
LOG_FATAL = (
    r"\bUnityException\b",
    r"\bSystem\.[A-Za-z.]*Exception\b",
    r"\bNullReferenceException\b",
    r"\bIndexOutOfRangeException\b",
    r"\bFatal Error\b",
    r"\bSegmentation fault\b",
    r"\bCrash\b",
    r"^\s*Aborted\b",
)


def _logs(root: str) -> list[str]:
    """Arquivos .log dentro de Logs/ (onde o Unity deixa o do Editor/Worker)."""
    achados = []
    pasta = os.path.join(root, "Logs")
    for dirpath, _dirnames, filenames in os.walk(pasta):
        for fn in filenames:
            if fn.lower().endswith((".log", ".txt")):
                achados.append(os.path.relpath(os.path.join(dirpath, fn), root))
    return sorted(achados)


def check_log_limpo(root: str) -> tuple[bool, str]:
    """Nenhum log do projeto registra exceção, crash ou aborto.

    Só é chamado quando existe pelo menos um log em `Logs/`: sem log não há o que
    julgar, e o `repo_probe` não emite a checagem (mesmo contrato das outras).
    """
    rels = _logs(root)
    if not rels:
        return False, "nenhum log em Logs/ para julgar"
    mortes: list[str] = []
    for rel in rels:
        try:
            with open(os.path.join(root, rel), "r", encoding="utf-8", errors="ignore") as fh:
                for n, linha in enumerate(fh, 1):
                    if any(re.search(p, linha) for p in LOG_FATAL):
                        mortes.append(f"{rel}:{n}")
                        break
        except OSError:
            continue
    if mortes:
        amostra = "; ".join(mortes[:2])
        extra = f" (+{len(mortes) - 2})" if len(mortes) > 2 else ""
        return False, f"log com exceção/crash: {amostra}{extra}"
    return True, f"{len(rels)} log(s) sem exceção ou crash"


CHECKS = {
    "unity-project": check_unity_project,
    "unity-gitignore": check_gitignore,
    "unity-untracked": check_nada_versionado,
    "elprint-guard": check_elprint,
    "log-limpo": check_log_limpo,
}


def main() -> int:
    args = sys.argv[1:]
    nome = _check_nome(args)
    root = _raiz(args)
    fn = CHECKS.get(nome)
    if fn is None:
        print(f"FAIL check desconhecido: {nome}")
        return 1
    ok, detalhe = fn(root)
    print(("PASS " if ok else "FAIL ") + detalhe)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())