#!/usr/bin/env python3
"""Testes unitários de game_guard — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage baixa.
Reforçado 03/12/2026 (rodada 3 do loop): os testes antigos só conferiam
`is not None` e um `pass` — aprovavam sem provar nada. Agora cada caso monta
fixture em pasta temporária e exige o veredito (PASS/FAIL) + o motivo.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import game_guard  # noqa: E402


def _escreve(raiz: str, rel: str, corpo: str) -> str:
    caminho = os.path.join(raiz, rel)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as fh:
        fh.write(corpo)
    return caminho


class TestIgnora(unittest.TestCase):
    def test_ignora_barra_final(self):
        assert game_guard._ignora("Library/\nTemp\n", "Library") is True

    def test_ignora_absoluto(self):
        assert game_guard._ignora("/Library\n", "Library") is True

    def test_ignora_comentario_nao_conta(self):
        assert game_guard._ignora("# Library\n", "Library") is False

    def test_nao_ignora_nome_parecido(self):
        assert game_guard._ignora("LibraryX\n", "Library") is False

    def test_vazio_nao_ignora(self):
        assert game_guard._ignora("", "Temp") is False


class TestUnityProject(unittest.TestCase):
    def test_sem_projectsettings_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg = game_guard.check_unity_project(tmp)
        assert ok is False
        assert "ProjectSettings/ProjectVersion.txt" in msg

    def test_versao_pinada_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "ProjectSettings/ProjectVersion.txt",
                     "m_EditorVersion: 2022.3.18f1\n")
            ok, msg = game_guard.check_unity_project(tmp)
        assert ok is True
        assert msg == "editor pinado em 2022.3.18f1"

    def test_versao_ausente_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "ProjectSettings/ProjectVersion.txt", "m_BundleVersion: 1.0\n")
            ok, msg = game_guard.check_unity_project(tmp)
        assert ok is False
        assert "m_EditorVersion" in msg


class TestGitignore(unittest.TestCase):
    def test_sem_gitignore_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg = game_guard.check_gitignore(tmp)
        assert ok is False
        assert "sem .gitignore" in msg

    def test_gitignore_completo_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, ".gitignore", "Library/\nTemp/\nLogs/\nobj/\n")
            ok, msg = game_guard.check_gitignore(tmp)
        assert ok is True
        assert msg == "caches do cofre fora do git"

    def test_gitignore_incompleto_falha_nomeando_o_que_falta(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, ".gitignore", "Library/\n")
            ok, msg = game_guard.check_gitignore(tmp)
        assert ok is False
        assert "Temp" in msg


class TestNadaVersionado(unittest.TestCase):
    def test_sem_git_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg = game_guard.check_nada_versionado(tmp)
        assert ok is False
        assert msg == "não é repo git"


class TestElprint(unittest.TestCase):
    def test_log_dentro_de_update_sem_freio_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Assets/Player.cs",
                     "public class Player {\n"
                     "    void Update() {\n"
                     "        Debug.Log(\"ainda aqui\");\n"
                     "    }\n"
                     "}\n")
            ok, msg = game_guard.check_elprint(tmp)
        assert ok is False
        assert "laço sem freio" in msg
        assert "Assets/Player.cs:3" in msg

    def test_log_com_freio_na_linha_anterior_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Assets/Player.cs",
                     "public class Player {\n"
                     "    void Update() {\n"
                     "        if (Time.frameCount % 300 == 0) Debug.Log(\"ainda aqui\");\n"
                     "    }\n"
                     "}\n")
            ok, msg = game_guard.check_elprint(tmp)
        assert ok is True
        assert msg == "nenhum laço de captura/log sem throttle"

    def test_captura_em_while_true_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Assets/Shot.cs",
                     "public class Shot {\n"
                     "    void Run() {\n"
                     "        while (true) {\n"
                     "            Application.CaptureScreenshot(\"shot.png\");\n"
                     "        }\n"
                     "    }\n"
                     "}\n")
            ok, msg = game_guard.check_elprint(tmp)
        assert ok is False
        assert "Assets/Shot.cs:4" in msg

    def test_fora_de_laco_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Assets/Menu.cs",
                     "public class Menu {\n"
                     "    void OnClick() {\n"
                     "        Debug.Log(\"clicou\");\n"
                     "    }\n"
                     "}\n")
            ok, msg = game_guard.check_elprint(tmp)
        assert ok is True

    def test_pasta_de_cache_do_unity_nao_e_varrida(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Library/Player.cs",
                     "public class Player {\n"
                     "    void Update() {\n"
                     "        Debug.Log(\"lixo de cache\");\n"
                     "    }\n"
                     "}\n")
            ok, _msg = game_guard.check_elprint(tmp)
        assert ok is True


class TestLogLimpo(unittest.TestCase):
    def test_sem_log_falha_com_motivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg = game_guard.check_log_limpo(tmp)
        assert ok is False
        assert msg == "nenhum log em Logs/ para julgar"

    def test_log_com_excecao_falha(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Logs/Editor.log", "carregando cena\nNullReferenceException\n")
            ok, msg = game_guard.check_log_limpo(tmp)
        assert ok is False
        assert "log com exceção/crash" in msg
        assert "Logs/Editor.log:2" in msg

    def test_log_limpo_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "Logs/Editor.log", "carregando cena\npronto\n")
            ok, msg = game_guard.check_log_limpo(tmp)
        assert ok is True
        assert msg == "1 log(s) sem exceção ou crash"


class TestMain(unittest.TestCase):
    def test_check_desconhecido_rc1(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(sys, "argv",
                                   ["game_guard", "--check", "nao-existe", "--root", tmp]):
                with mock.patch("builtins.print") as dizer:
                    rc = game_guard.main()
        assert rc == 1
        assert "check desconhecido" in dizer.call_args[0][0]

    def test_check_valido_usa_o_veredito_do_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Projeto Unity sem ProjectSettings: o check tem de reprovar.
            with mock.patch.object(sys, "argv",
                                   ["game_guard", "--check", "unity-project", "--root", tmp]):
                with mock.patch("builtins.print") as dizer:
                    rc = game_guard.main()
        assert rc == 1
        assert dizer.call_args[0][0].startswith("FAIL ")

    def test_check_valido_passa_em_fixture_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escreve(tmp, "ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.1f1\n")
            with mock.patch.object(sys, "argv",
                                   ["game_guard", "--check", "unity-project", "--root", tmp]):
                with mock.patch("builtins.print") as dizer:
                    rc = game_guard.main()
        assert rc == 0
        assert dizer.call_args[0][0] == "PASS editor pinado em 6000.0.1f1"

    def test_root_ausente_sai_com_erro(self):
        with mock.patch.object(sys, "argv", ["game_guard", "--check", "unity-project"]):
            with self.assertRaises(SystemExit) as ctx:
                with mock.patch("builtins.print"):
                    game_guard.main()
        assert ctx.exception.code == 1


class TestConstants(unittest.TestCase):
    def test_checks_cobre_os_cinco_gaps_de_jogo(self):
        assert set(game_guard.CHECKS) == {
            "unity-project", "unity-gitignore", "unity-untracked",
            "elprint-guard", "log-limpo",
        }

    def test_cache_dirs_tem_as_pastas_do_unity(self):
        for pasta in ("Library", "Temp", "Logs", "obj", "Obj", "Build", "Builds"):
            assert pasta in game_guard.CACHE_DIRS

    def test_capture_calls_tem_capture_e_copia_de_png(self):
        assert len(game_guard.CAPTURE_CALLS) >= 2
        assert any("CaptureScreenshot" in p for p in game_guard.CAPTURE_CALLS)

    def test_por_quadro_tem_update_e_ongui(self):
        assert "Update" in game_guard.POR_QUADRO
        assert "OnGUI" in game_guard.POR_QUADRO

    def test_log_fatal_tem_excecao_e_crash(self):
        assert any("Exception" in p for p in game_guard.LOG_FATAL)
        assert any("Fatal Error" in p for p in game_guard.LOG_FATAL)


if __name__ == "__main__":
    unittest.main(verbosity=2)