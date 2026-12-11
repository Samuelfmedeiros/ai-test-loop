#!/usr/bin/env python3
"""Testes do registro de probes e das 3 camadas de detecção.

O contrato sob prova (02/12/2026):

1. **Stack desconhecida não fica sem nota.** Antes: "nenhum teste automático
   encontrado" + exit 2. Agora: o probe `hygiene` dá piso com 6 checagens reais.
2. **Probe novo entra sem editar o core.** Um arquivo em `probes/` aparece na
   varredura sozinho — é o que faz "stack futura" não virar release.
3. **Um probe não contamina outro tipo de projeto.** Projeto Node não recebe
   guarda de jogo e vice-versa.
4. **Paridade Py/Node** na lista de checks para o MESMO fixture.

Roda com `python3 tests/test_probes.py`, sem pytest.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "scripts")
for _p in (RAIZ, SCRIPTS, os.path.join(RAIZ, "ai_test_loop"),
           os.path.join(RAIZ, "ai_test_loop", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from probes import rodar as probes_rodar  # noqa: E402

TEM_NODE = bool(os.popen("command -v node").read().strip())


def _escrever(raiz: str, rel: str, corpo: str) -> None:
    full = os.path.join(raiz, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(corpo))


class TestPisoHonesto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-probe-")

    def test_stack_deshecida_ganha_checks_de_hygiene(self):
        raiz = os.path.join(self.tmp, "engine-x")
        os.makedirs(raiz)
        _escrever(raiz, "leiame.txt", "nada de manifest aqui\n")
        cons = probes_rodar(raiz, {"langs": [], "achados": {
            "segredos": [], "caminhos": [], "env_versionado": [],
            "readme": False, "licenca": False, "gitignore_env": False, "arquivos": 1}})
        self.assertIn("hygiene", cons["probes"])
        nomes = [c["name"] for c in cons["checks"]]
        self.assertIn("README presente", nomes)
        self.assertIn(".gitignore cobre o básico", nomes)

    def test_hygiene_nao_emite_sem_varredura(self):
        """--config não passa achados: probe cego seria veredito inventado."""
        raiz = os.path.join(self.tmp, "sem-achados")
        os.makedirs(raiz)
        cons = probes_rodar(raiz, {"langs": [], "achados": {}})
        self.assertEqual([c["name"] for c in cons["checks"] if "README" in c["name"]], [])

    def test_probe_jogo_nao_rui_em_projeto_web(self):
        raiz = os.path.join(self.tmp, "web")
        os.makedirs(raiz)
        _escrever(raiz, "package.json", '{"name":"site","scripts":{"test":"vitest"}}\n')
        _escrever(raiz, "index.js", "console.log(1)\n")
        cons = probes_rodar(raiz, {"langs": ["node"], "achados": {}})
        self.assertNotIn("jogo", cons["probes"])
        self.assertEqual([c for c in cons["checks"] if "caches" in c["name"]], [])

    def test_deteccao_por_conteudo_pega_unity_parcial(self):
        """2ª camada: projeto Unity versionado pela metade ainda é Unity."""
        raiz = os.path.join(self.tmp, "parcial")
        os.makedirs(raiz)
        _escrever(raiz, "Assets/Jogador.cs", """
            using UnityEngine;
            public class Jogador : MonoBehaviour { }
        """)
        cons = probes_rodar(raiz, {"langs": [], "achados": {}})
        self.assertIn("jogo", cons["probes"])
        self.assertIn("unity-parcial", cons["engines"])


class TestProbeNovoEntraSozinho(unittest.TestCase):
    def test_arquivo_novo_em_probes_e_descoberto(self):
        """A prova de "stack futura não vira release": um arquivo aparece na lista."""
        # sem underscore na frente: `_` é privado de propósito no registro.
        # 03/12/2026 — MEDIDO: o teste escrevia em `RAIZ/probes`, mas quem roda
        # a suíte tanto importa `probes` da raiz quanto de `ai_test_loop/probes`
        # (cópia distribuída). Escrever na raiz e importar a cópia fazia o
        # "probe novo" nunca aparecer. Escreve na pasta do pacote IMPORTADO.
        import probes as _pkg_probes
        pasta_probes = os.path.dirname(os.path.abspath(_pkg_probes.__file__))
        novo = os.path.join(pasta_probes, "probe_teste_tmp.py")
        with open(novo, "w", encoding="utf-8") as fh:
            fh.write(textwrap.dedent('''
                NOME = "stack-futura"
                PRIORIDADE = 10

                def detecta(raiz, ctx=None):
                    return {"engine": "stack-futura",
                            "checks": [{"name": "checagem futura", "cmd": "true",
                                        "weight": 10, "timeout_s": 5}],
                            "faltando": []}
            '''))
        try:
            cons = probes_rodar(os.path.join(RAIZ, "scripts"), {"langs": [], "achados": {}})
            self.assertIn("stack-futura", cons["probes"])
        finally:
            os.remove(novo)


class TestParidadeProbes(unittest.TestCase):
    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_mesma_lista_de_checks_nos_dois(self):
        raiz = tempfile.mkdtemp(prefix="atl-parprobe-")
        achados = {"segredos": [{"arquivo": "app.py", "tipo": "senha"}],
                   "caminhos": [], "env_versionado": [], "readme": False,
                   "licenca": False, "gitignore_env": False, "arquivos": 1}
        cons_py = probes_rodar(raiz, {"langs": [], "achados": achados})
        js = os.path.join(RAIZ, "probes", "index.js")
        codigo = (
            "const p = require(%r);\n"
            "console.log(JSON.stringify(p.rodar(%r, {langs: [], achados: %s})));\n"
        ) % (js, raiz, json.dumps(achados, ensure_ascii=False))
        proc = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cons_js = json.loads(proc.stdout)
        self.assertEqual([c["name"] for c in cons_py["checks"]],
                         [c["name"] for c in cons_js["checks"]],
                         "lista de checks divergente entre Python e Node")


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestGuardSegredoPlaceholder(unittest.TestCase):
    """11/12/2026 — medido no skills-shop: o copy do PRODUTO citava
    `senha='your-password'` num cmd de exemplo e o guard marcava como segredo
    versionado (falso positivo que deixava o gate vermelho com repo limpo).
    Scanners de segredo de verdade têm allowlist de placeholder: valor com
    cara de exemplo não é achado; valor com cara de real continua sendo."""

    GUARD = os.path.join(RAIZ, "probes", "hygiene_guard.js")

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atl-segredo-")
        if not os.path.isdir(os.path.join(RAIZ, "probes")):
            self.skipTest("probes/ ausente na distribuição")

    def _roda(self, corpo, nome="app.py"):
        _escrever(self.tmp, nome, corpo)
        r = subprocess.run(
            ["node", self.GUARD, "--check", "segredo", "--root", self.tmp],
            capture_output=True, text=True, timeout=60,
        )
        saida = (r.stdout or r.stderr).strip()
        return ("PASS" in saida), saida

    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_placeholder_nao_e_achado(self):
        ok, saida = self._roda(
            "x = abrir(senha='your-password')  # exemplo de uso\n")
        self.assertTrue(ok, f"placeholder marcado como segredo: {saida}")

    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_valor_real_continua_achado(self):
        ok, saida = self._roda(
            "x = abrir(senha='Rh7#kPq2!mZvTreal')  # segredo de verdade\n")
        self.assertFalse(ok, f"segredo real passou batido: {saida}")

    @unittest.skipIf(not TEM_NODE, "node ausente na máquina")
    def test_placeholders_conhecidos_nao_e_achado(self):
        ok, _ = self._roda("TOKEN = 'changeme'\n")
        self.assertTrue(ok, "'changeme' marcado como segredo")
