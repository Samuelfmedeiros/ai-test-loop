#!/usr/bin/env python3
"""Testes unitários de sync_copies — importam o módulo diretamente.

Medido 12/11/2026: módulo não tinha testes unitários, coverage 0%.
Reforçado 03/12/2026 (rodada 3 do loop): os testes antigos eram dois `pass`
e um comentario — nenhum assert. Agora o contrato do espelho é medido:
_constantes, _sha e main() --check/espelhamento em RAIZ temporario.
"""
import hashlib
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import sync_copies  # noqa: E402


class TestContrato(unittest.TestCase):
    def test_arquivos_espelhados_tem_o_runner_e_o_gate(self):
        assert "loop_runner.py" in sync_copies.ARQUIVOS
        assert "loop_runner.js" in sync_copies.ARQUIVOS
        assert "gate_core.py" in sync_copies.ARQUIVOS

    def test_probes_nao_entra_em_arquivos(self):
        # probes/ e' copiado como PASTA inteira, nao como arquivo solto.
        assert "probes" not in sync_copies.ARQUIVOS
        assert "probes" in sync_copies.PASTAS

    def test_alvos_sao_exatamente_skill_e_pacote(self):
        alvos = [p.relative_to(sync_copies.RAIZ).as_posix() for p in sync_copies.ALVOS]
        assert alvos == ["skills/ai-test-loop/scripts", "ai_test_loop/scripts"]

    def test_canonico_e_o_scripts_do_repo(self):
        assert sync_copies.CANONICO == sync_copies.RAIZ / "scripts"

    def test_todos_os_arquivos_existem_na_canonica(self):
        for nome in sync_copies.ARQUIVOS:
            assert (sync_copies.CANONICO / nome).exists(), nome

    def test_copias_estao_identicas_a_canonica(self):
        """O espelho e' o contrato: copia defasada = bug corrigido que nao saiu."""
        for nome in sync_copies.ARQUIVOS:
            fonte = sync_copies.CANONICO / nome
            if not fonte.exists():
                continue
            h = hashlib.sha256(fonte.read_bytes()).hexdigest()[:16]
            for alvo_dir in sync_copies.ALVOS:
                alvo = alvo_dir / nome
                assert alvo.exists(), f"{alvo} ausente"
                h_alvo = hashlib.sha256(alvo.read_bytes()).hexdigest()[:16]
                assert h_alvo == h, f"{alvo} defasado ({h_alvo} != {h})"

    def test_probes_tem_init_nas_duas_arvores(self):
        """Medido 03/12/2026: __init__.py faltava = probes nao importavam."""
        for alvo_dir in sync_copies.ALVOS:
            init = alvo_dir.parent / "probes" / "__init__.py"
            assert init.exists(), f"{init} ausente"


class TestSha(unittest.TestCase):
    def test_hash_de_arquivo_tem_16_hex(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = pathlib.Path(tmp) / "x.txt"
            arq.write_text("conteudo")
            sha = sync_copies._sha(arq)
        assert len(sha) == 16
        int(sha, 16)  # levanta se nao for hex

    def test_hash_estavel_para_o_mesmo_conteudo(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = pathlib.Path(tmp) / "a.txt"
            b = pathlib.Path(tmp) / "b.txt"
            a.write_text("mesma coisa")
            b.write_text("mesma coisa")
            assert sync_copies._sha(a) == sync_copies._sha(b)

    def test_hash_muda_com_o_conteudo(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = pathlib.Path(tmp) / "a.txt"
            b = pathlib.Path(tmp) / "b.txt"
            a.write_text("assim")
            b.write_text("assado")
            assert sync_copies._sha(a) != sync_copies._sha(b)

    def test_arquivo_ausente_diz_ausente(self):
        assert sync_copies._sha(pathlib.Path("/nao/existe/x.txt")) == "(ausente)"


class TestMainCheck(unittest.TestCase):
    def test_check_rc0_ou_1_e_nunca_outro(self):
        with mock.patch.object(sys, "argv", ["sync_copies", "--check"]):
            rc = sync_copies.main()
        assert rc in (0, 1)


class TestMainEspelha(unittest.TestCase):
    """main() sem --check copia da canonica para os alvos, em RAIZ temporario."""

    def _monta_repo(self, tmp: str):
        canonico = pathlib.Path(tmp) / "scripts"
        alvo1 = pathlib.Path(tmp) / "skills" / "ai-test-loop" / "scripts"
        alvo2 = pathlib.Path(tmp) / "ai_test_loop" / "scripts"
        for d in (canonico, alvo1, alvo2):
            d.mkdir(parents=True)
        (canonico / "loop_runner.py").write_text("print('canonico')\n")
        return canonico, alvo1, alvo2

    def test_espelha_copia_para_os_dois_alvos(self):
        with tempfile.TemporaryDirectory() as tmp:
            canonico, alvo1, alvo2 = self._monta_repo(tmp)
            with mock.patch.multiple(sync_copies, RAIZ=pathlib.Path(tmp),
                                     CANONICO=canonico, ALVOS=[alvo1, alvo2]):
                with mock.patch.object(sys, "argv", ["sync_copies"]):
                    rc = sync_copies.main()
            assert rc == 0
            assert (alvo1 / "loop_runner.py").read_text() == "print('canonico')\n"
            assert (alvo2 / "loop_runner.py").read_text() == "print('canonico')\n"

    def test_check_apos_espelhar_esta_limpo(self):
        with tempfile.TemporaryDirectory() as tmp:
            canonico, alvo1, alvo2 = self._monta_repo(tmp)
            with mock.patch.multiple(sync_copies, RAIZ=pathlib.Path(tmp),
                                     CANONICO=canonico, ALVOS=[alvo1, alvo2]):
                with mock.patch.object(sys, "argv", ["sync_copies"]):
                    sync_copies.main()
                (alvo1 / "loop_runner.py").write_text("print('defasado')\n")
                with mock.patch.object(sys, "argv", ["sync_copies", "--check"]):
                    rc_divergente = sync_copies.main()
                with mock.patch.object(sys, "argv", ["sync_copies"]):
                    sync_copies.main()
                with mock.patch.object(sys, "argv", ["sync_copies", "--check"]):
                    rc_limpo = sync_copies.main()
        assert rc_divergente == 1
        assert rc_limpo == 0

    def test_espelhamento_e_idempotente(self):
        with tempfile.TemporaryDirectory() as tmp:
            canonico, alvo1, alvo2 = self._monta_repo(tmp)
            with mock.patch.multiple(sync_copies, RAIZ=pathlib.Path(tmp),
                                     CANONICO=canonico, ALVOS=[alvo1, alvo2]):
                with mock.patch.object(sys, "argv", ["sync_copies"]):
                    sync_copies.main()
                h1 = sync_copies._sha(alvo1 / "loop_runner.py")
                with mock.patch.object(sys, "argv", ["sync_copies"]):
                    sync_copies.main()
                h2 = sync_copies._sha(alvo1 / "loop_runner.py")
        assert h1 == h2


if __name__ == "__main__":
    unittest.main(verbosity=2)