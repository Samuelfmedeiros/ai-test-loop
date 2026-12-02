#!/usr/bin/env python3
"""Prova de aceite do modo jogo — os critérios do plano de 02/12/2026.

O plano dizia: num projeto Unity com 3 defeitos semeados, o Roger tem de (a) dar
nota < 100, (b) NOMEAR os 3 gaps, (c) vetar a entrega, (d) gerar cartão em
linguagem de gente, (e) nunca inventar verde — inclusive quando falta o .NET SDK
— e (f) os dois runners têm de dizer o mesmo número.

Este teste é o plano executável: semeia os defeitos, roda o CLI de verdade nos
dois idiomas e cobra cada item. Se um dia o modo jogo regredir, é aqui que cai.

Roda com `python3 tests/test_aceite_jogo.py`. Demora ~10s (sobe processo).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
RUNNER_PY = os.path.join(SCRIPTS, "loop_runner.py")
RUNNER_JS = os.path.join(SCRIPTS, "loop_runner.js")
TEM_NODE = bool(os.popen("command -v node").read().strip())
TEM_GIT = bool(os.popen("command -v git").read().strip())


def _escrever(raiz: str, rel: str, corpo: str) -> None:
    full = os.path.join(raiz, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(corpo))


def _fixture_com_defeitos(tmp: str) -> str:
    """Projeto Unity com os 3 defeitos do plano semeado por mão."""
    raiz = os.path.join(tmp, "Jogo")
    os.makedirs(raiz)
    if TEM_GIT:
        subprocess.run(["git", "init", "-q", raiz], capture_output=True, timeout=60)
    _escrever(raiz, ".gitignore", "Assets/\nobj/\n.vs/\n")          # defeito 1
    _escrever(raiz, "ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 2022.3.21f1\n")
    _escrever(raiz, "MeuJogo.sln", "Microsoft Visual Studio Solution File\n")
    _escrever(raiz, "Assets/Print.cs", """
        using UnityEngine;
        public class Print : MonoBehaviour {
            void Update() {
                Application.CaptureScreenshot("shot-" + Time.frameCount + ".png");
            }
        }
    """)                                                           # defeito 2
    _escrever(raiz, "Logs/Editor.log", "UnityException: boom na cena Foo\n")  # defeito 3
    _escrever(raiz, "Library/ArtifactDB", "lixo\n")
    if TEM_GIT:
        subprocess.run(["git", "-C", raiz, "add", "-A"], capture_output=True, timeout=60)
        subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qm", "fixture"], capture_output=True, timeout=60)
    return raiz


def _roda(runner: str, raiz: str, cache: str, *extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, AI_TEST_LOOP_CACHE=cache)
    if runner.endswith(".js"):
        cmd = ["node", runner]
    else:
        cmd = [sys.executable, runner]
    return subprocess.run(cmd + ["--repo", raiz, "--vistoria", *extra],
                          capture_output=True, text=True, timeout=600, env=env)


class TestAceite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-aceite-")

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_defeitos_semeados_sao_nomeados_e_vetados(self):
        raiz = _fixture_com_defeitos(self.tmp)
        proc = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "cache-py"))
        saida = proc.stdout
        self.assertNotIn("GATE=passed", saida, "defeito semeado passou no gate")

        score = float(re.search(r"^SCORE=([\d.]+)", saida, re.M).group(1))
        self.assertLess(score, 100.0)

        gaps = json.loads(re.search(r"^GAPS=(.*)$", saida, re.M).group(1))
        esperados = ("nenhum laço sem freio", "log sem exceção ou crash",
                     "caches fora do git", "nada de cache versionado")
        for nome in esperados:
            self.assertTrue(any(g.startswith(nome) for g in gaps),
                            f"gap não nomeado: {nome}\ngaps={gaps}")

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_cartao_existe_e_nao_tem_jargao(self):
        raiz = _fixture_com_defeitos(self.tmp)
        proc = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "cache-py2"))
        cartao = proc.stdout[proc.stdout.find("┌"):proc.stdout.find("┘") + 1]
        self.assertIn("NOTA", cartao)
        self.assertIn("REPROVADO", cartao)
        for jargao in ("SCORE=", "GAPS=", "GATE=", "exit code"):
            self.assertNotIn(jargao, cartao)

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_nunca_verde_sem_rodar(self):
        """Falta o .NET SDK: não pode virar FAIL, tem de virar 'não deu para checar'."""
        raiz = _fixture_com_defeitos(self.tmp)
        proc = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "cache-py3"))
        self.assertIn("compilação do jogo", proc.stdout)
        self.assertIn("não deu para checar", proc.stdout.lower())
        # exit code nunca 0 com gate failed
        self.assertNotIn("GATE=passed", proc.stdout)

    @unittest.skipIf(not (TEM_NODE and TEM_GIT), "node ou git ausente")
    def test_os_dois_runners_dizem_o_mesmo_numero(self):
        raiz = _fixture_com_defeitos(self.tmp)
        py = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "c1"))
        js = _roda(RUNNER_JS, raiz, os.path.join(self.tmp, "c2"))
        s_py = re.search(r"^SCORE=([\d.]+)", py.stdout, re.M).group(1)
        s_js = re.search(r"^SCORE=([\d.]+)", js.stdout, re.M).group(1)
        self.assertEqual(float(s_py), float(s_js), f"PY={s_py} JS={s_js}")

    @unittest.skipIf(not TEM_GIT, "git ausente")
    def test_defeito_consertado_sobe_a_nota(self):
        raiz = _fixture_com_defeitos(self.tmp)
        antes = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "c3"))
        nota_antes = float(re.search(r"^SCORE=([\d.]+)", antes.stdout, re.M).group(1))
        # conserta: gitignore completo, laço com freio, log sem exceção
        _escrever(raiz, ".gitignore", "/Library/\n/Temp/\n/Logs/\n/obj/\n.vs/\n")
        _escrever(raiz, "Assets/Print.cs", """
            using UnityEngine;
            public class Print : MonoBehaviour {
                int quadro;
                void Update() {
                    if (quadro++ % 300 == 0) Application.CaptureScreenshot("a.png");
                }
            }
        """)
        _escrever(raiz, "Logs/Editor.log", "Loaded scene 'Menu'\n")
        # pacote honesto também conta: README, licença e .gitignore completo
        _escrever(raiz, "README.md", "# Jogo\n")
        _escrever(raiz, "LICENSE", "MIT\n")
        _escrever(raiz, ".gitignore",
                  "/Library/\n/Temp/\n/Logs/\n/obj/\n.vs/\n.env\n__pycache__/\n"
                  "node_modules/\ndist/\nbuild/\n.venv/\n")
        subprocess.run(["git", "-C", raiz, "rm", "-rq", "--cached", "Library", "Logs"],
                       capture_output=True, timeout=60)
        subprocess.run(["git", "-C", raiz, "add", "-A"], capture_output=True, timeout=60)
        subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qm", "corrige"], capture_output=True, timeout=60)
        depois = _roda(RUNNER_PY, raiz, os.path.join(self.tmp, "c4"))
        nota_depois = float(re.search(r"^SCORE=([\d.]+)", depois.stdout, re.M).group(1))
        self.assertGreater(nota_depois, nota_antes)
        # gaps zerados: o nome do check aparece em linhas PASS, então o critério
        # é o GAPS (medido 02/12/2026: assert em.stdout dava falso "sobrou falha")
        gaps_depois = json.loads(re.search(r"^GAPS=(.*)$", depois.stdout, re.M).group(1))
        self.assertEqual(gaps_depois, [])
        self.assertIn("GATE=passed", depois.stdout)
        self.assertIn("compilação do jogo", depois.stdout)  # honesto sobre o que não rodou


if __name__ == "__main__":
    unittest.main(verbosity=2)