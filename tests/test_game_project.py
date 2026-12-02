#!/usr/bin/env python3
"""Testes do modo jogo (Unity/Godot/C#) — a porta dos vibe coders.

Nasce de uma medição de 02/12/2026: um projeto Unity caía como "sem teste
detectável" e o modo rápido respondia *"nada chegou a rodar"* — o jogo, que é o
caso onde a qualidade mais quebra, era o que o produto menos enxergava.

Dois contratos sob teste, na ordem do que pode doer:

1. **Detectar sem inventar.** Unity/Godot ganham os checks do guarda; projeto
   Node/Python comum NÃO ganha nada disso (falso positivo aqui seria ruído em
   todo projeto).
2. **Os dois runners concordam.** `game_guard.py` e `game_guard.js` têm de dar o
   mesmo veredito E a mesma linha de detalhe no mesmo fixture. Divergência entre
   npm e pip é o pior defeito possível deste modo.

Roda com `python3 tests/test_game_project.py`, sem pytest (stdlib-only).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(RAIZ, "..", "scripts"),
           os.path.join(RAIZ, "..", "ai_test_loop", "scripts")):
    _p = os.path.abspath(_p)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import repo_probe  # noqa: E402
import game_guard  # noqa: E402

TEM_NODE = bool(shutil.which("node"))
TEM_GIT = bool(shutil.which("git"))

GITIGNORE_BOM = ("/Library/\n/Temp/\n/Logs/\n/obj/\n/Build/\n.vs/\n")


def _escrever(raiz: str, rel: str, corpo: str) -> None:
    full = os.path.join(raiz, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(corpo))


def _git_init(raiz: str) -> None:
    subprocess.run(["git", "init", "-q", raiz], capture_output=True, timeout=60)
    subprocess.run(["git", "-C", raiz, "add", "-A"], capture_output=True, timeout=60)
    subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "fixture"], capture_output=True, timeout=60)


def _fixture_unity(tmp: str, git: bool = True, com_laco: bool = True,
                   cache_no_git: bool = True) -> str:
    raiz = os.path.join(tmp, "Jogo")
    os.makedirs(raiz)
    _escrever(raiz, "ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 2022.3.21f1\n")
    _escrever(raiz, "MeuJogo.sln", "Microsoft Visual Studio Solution File\n")
    _escrever(raiz, "Assets/Bom.cs", """
        using UnityEngine;
        public class Bom : MonoBehaviour {
            void Update() { transform.Rotate(0f, 1f, 0f); }
        }
    """)
    if com_laco:
        _escrever(raiz, "Assets/Print.cs", """
            using UnityEngine;
            public class Print : MonoBehaviour {
                void Update() {
                    Application.CaptureScreenshot("shot-" + Time.frameCount + ".png");
                }
            }
        """)
    if git:
        # .gitignore incompleto de propósito: é o outro defeito que o guarda pega.
        _escrever(raiz, ".gitignore", "Assets/\nobj/\n.vs/\n")
        _git_init(raiz)
        if cache_no_git:
            _escrever(raiz, "Library/ArtifactDB", "lixo\n")
            subprocess.run(["git", "-C", raiz, "add", "Library/ArtifactDB"],
                           capture_output=True, timeout=60)
            subprocess.run(["git", "-C", raiz, "-c", "user.email=t@t", "-c", "user.name=t",
                            "commit", "-qm", "sujo"], capture_output=True, timeout=60)
    return raiz


class TestDeteccaoJogo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-jogo-")

    def test_unity_e_reconhecido(self):
        raiz = _fixture_unity(self.tmp, git=True)
        info = repo_probe.detecta_jogo(raiz)
        self.assertEqual(info["engine"], "unity")
        self.assertTrue(info["tem_sln"])

    def test_projeto_unity_ganha_guards_e_nao_ganha_lint_de_web(self):
        raiz = _fixture_unity(self.tmp, git=True)
        cfg, falt, _ = repo_probe.build_config(raiz)
        self.assertEqual(cfg["project_type"], "jogo-unity")
        nomes = [c["name"] for c in cfg["checks"]]
        self.assertIn("nenhum laço sem freio", nomes)
        self.assertIn("projeto Unity completo", nomes)
        self.assertNotIn("padrão do código", nomes)  # ruff é de projeto Python

    def test_godot_e_reconhecido(self):
        raiz = os.path.join(self.tmp, "godot")
        os.makedirs(raiz)
        _escrever(raiz, "project.godot", "config_version=5\n")
        self.assertEqual(repo_probe.detecta_jogo(raiz)["engine"], "godot")

    def test_projeto_web_nao_ganha_check_de_jogo(self):
        """Regressão: falso positivo aqui poria guarda de jogo em todo projeto."""
        raiz = os.path.join(self.tmp, "web")
        os.makedirs(raiz)
        _escrever(raiz, "package.json", '{"name":"site","scripts":{"test":"vitest"}}\n')
        _escrever(raiz, "index.js", "console.log(1)\n")
        info = repo_probe.detecta_jogo(raiz)
        self.assertEqual(info["engine"], "")
        cfg, _, _ = repo_probe.build_config(raiz)
        self.assertEqual(cfg["project_type"], "")
        nomes = [c["name"] for c in cfg["checks"]]
        self.assertTrue(any("testes" in n for n in nomes), nomes)
        self.assertNotIn("nenhum laço sem freio", nomes)


class TestGuardasJogo(unittest.TestCase):
    """Cada guarda nos dois sentidos: reprova o defeito e aprova o projeto limpo."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-guard-")

    def _guard(self, check, raiz):
        return game_guard.CHECKS[check](raiz)

    def test_elprint_reprova_captura_em_update_sem_freio(self):
        raiz = _fixture_unity(self.tmp, git=True)
        ok, detalhe = self._guard("elprint-guard", raiz)
        self.assertFalse(ok)
        self.assertIn("Assets/Print.cs", detalhe)
        self.assertIn("captura de tela", detalhe)

    def test_elprint_aprova_quando_tem_throttle(self):
        raiz = _fixture_unity(self.tmp, git=True, com_laco=False)
        _escrever(raiz, "Assets/Foto.cs", """
            using UnityEngine;
            public class Foto : MonoBehaviour {
                int contador;
                void Update() {
                    if (contador++ % 300 == 0) Application.CaptureScreenshot("a.png");
                }
            }
        """)
        ok, _ = self._guard("elprint-guard", raiz)
        self.assertTrue(ok)

    def test_elprint_reprova_laço_infinito(self):
        raiz = _fixture_unity(self.tmp, git=True, com_laco=False)
        _escrever(raiz, "Assets/Loop.cs", """
            using UnityEngine;
            public class Loop : MonoBehaviour {
                void Start() { while (true) { Debug.Log("queimando token"); } }
            }
        """)
        ok, detalhe = self._guard("elprint-guard", raiz)
        self.assertFalse(ok)
        self.assertIn("Debug.Log", detalhe)

    def test_elprint_aprova_projeto_limpo(self):
        raiz = _fixture_unity(self.tmp, git=True, com_laco=False)
        ok, _ = self._guard("elprint-guard", raiz)
        self.assertTrue(ok)

    def test_gitignore_reprova_cache_exposto(self):
        raiz = _fixture_unity(self.tmp, git=False)
        _escrever(raiz, ".gitignore", "Assets/\nobj/\n")
        ok, detalhe = self._guard("unity-gitignore", raiz)
        self.assertFalse(ok)
        self.assertIn("Library", detalhe)

    def test_gitignore_aprova_completo(self):
        raiz = _fixture_unity(self.tmp, git=False)
        _escrever(raiz, ".gitignore", GITIGNORE_BOM)
        ok, _ = self._guard("unity-gitignore", raiz)
        self.assertTrue(ok)

    def test_sem_gitignore_reprova(self):
        raiz = _fixture_unity(self.tmp, git=False)
        ok, detalhe = self._guard("unity-gitignore", raiz)
        self.assertFalse(ok)
        self.assertIn("sem .gitignore", detalhe)

    def test_projeto_unity_completo_reprova_sem_projectversion(self):
        raiz = _fixture_unity(self.tmp, git=False)
        os.remove(os.path.join(raiz, "ProjectSettings", "ProjectVersion.txt"))
        ok, detalhe = self._guard("unity-project", raiz)
        self.assertFalse(ok)
        self.assertIn("ProjectVersion.txt", detalhe)

    def test_log_limpo_reprova_excecao_no_log(self):
        raiz = _fixture_unity(self.tmp, git=False)
        _escrever(raiz, "Logs/Editor.log", "Loaded scene 'Menu'\n"
                                           "UnityException: boom na cena Foo\n")
        ok, detalhe = self._guard("log-limpo", raiz)
        self.assertFalse(ok)
        self.assertIn("Logs/Editor.log", detalhe)

    def test_log_limpo_aprova_log_sem_excecao(self):
        raiz = _fixture_unity(self.tmp, git=False)
        _escrever(raiz, "Logs/Editor.log", "Loaded scene 'Menu'\nUnloading 5 Unused Assets\n")
        ok, _ = self._guard("log-limpo", raiz)
        self.assertTrue(ok)

    def test_sem_log_nao_emite_check_de_log(self):
        """Contrato: o que não dá para julgar não entra na lista."""
        raiz = _fixture_unity(self.tmp, git=False)
        cfg, _, _ = repo_probe.build_config(raiz)
        self.assertNotIn("log sem exceção ou crash",
                         [c["name"] for c in cfg["checks"]])

    def test_com_log_emite_check_de_log(self):
        raiz = _fixture_unity(self.tmp, git=False)
        _escrever(raiz, "Logs/Editor.log", "Loaded scene 'Menu'\n")
        cfg, _, _ = repo_probe.build_config(raiz)
        self.assertIn("log sem exceção ou crash", [c["name"] for c in cfg["checks"]])

    def test_sem_git_nao_emite_check_de_versionado(self):
        """Contrato: o que não dá para julgar não vira FAIL — a checagem não entra."""
        raiz = _fixture_unity(self.tmp, git=False)
        cfg, _, _ = repo_probe.build_config(raiz)
        self.assertNotIn("nada de cache versionado",
                         [c["name"] for c in cfg["checks"]])

    @unittest.skipIf(not TEM_GIT, "git ausente na máquina")
    def test_versionado_reprova_cache_no_git(self):
        raiz = _fixture_unity(self.tmp, git=True)
        ok, detalhe = self._guard("unity-untracked", raiz)
        self.assertFalse(ok)
        self.assertIn("Library/ArtifactDB", detalhe)


class TestParidadeComNode(unittest.TestCase):
    """O mesmo fixture, os dois idiomas: veredito e detalhe têm de coincidir."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-par-")

    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_mesmo_veredito_nos_dois_runners(self):
        raiz = _fixture_unity(self.tmp, git=True)
        js = os.path.join(RAIZ, "..", "scripts", "game_guard.js")
        for check in ("unity-project", "unity-gitignore", "unity-untracked", "elprint-guard"):
            ok_py, det_py = game_guard.CHECKS[check](raiz)
            proc = subprocess.run(["node", js, "--check", check, "--root", raiz],
                                  capture_output=True, text=True, timeout=120)
            ok_js = proc.returncode == 0
            det_js = proc.stdout.strip()
            self.assertEqual(ok_py, ok_js, f"{check}: py={ok_py} js={ok_js}")
            self.assertEqual(("PASS " if ok_py else "FAIL ") + det_py, det_js,
                             f"{check}: detalhe divergente entre Python e Node")

    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_config_de_jogo_igual_nos_dois_probes(self):
        raiz = _fixture_unity(self.tmp, git=True)
        sys.path.insert(0, os.path.join(RAIZ, "..", "scripts"))
        cfg_py, _, _ = repo_probe.build_config(raiz)
        proc = subprocess.run(["node", "-e", f"""
            const probe = require({os.path.join(RAIZ, '..', 'scripts', 'repo_probe.js')!r});
            const [cfg] = probe.buildConfig({raiz!r}, {raiz!r});
            console.log(JSON.stringify(cfg));
        """.strip()], capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        import json
        cfg_js = json.loads(proc.stdout)
        self.assertEqual(cfg_py["project_type"], cfg_js["project_type"])
        self.assertEqual([c["name"] for c in cfg_py["checks"]],
                         [c["name"] for c in cfg_js["checks"]],
                         "lista de checks de jogo divergente entre Python e Node")


if __name__ == "__main__":
    unittest.main(verbosity=2)