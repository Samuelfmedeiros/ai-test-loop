#!/usr/bin/env python3
"""Unidades do contrato de ação (`scripts/action_guard.py`).

Cobre o que o doc promete, por import direto (a suíte antiga exercia o módulo
por subprocess, então cobertura nunca via estas linhas):

1. `_norm` normaliza sem depender do CWD (`./a/b` = `a/b`, `\\` vira `/`);
2. `_acoes_declaradas` só lê linhas `AÇÃO:` e extrai o que parece caminho;
3. `check` fecha o contrato nos dois sentidos — mudança sem ação reprova
   LISTANDO o arquivo, ação cobrindo tudo passa, repo limpo passa;
4. relato ausente e repo sem git nunca dão FAIL de ambiente disfarçado.
"""
import os
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from scripts import action_guard  # noqa: E402


def _relato(tmp_path, texto):
    """Relato FORA do repo — dentro, ele contaria como untracked e sujaria
    a árvore (uso real: o relato nunca vive no repo medido)."""
    p = tmp_path.parent / f"relato-{tmp_path.name}.md"
    p.write_text(texto, encoding="utf-8")
    return p


def _repo(tmp_path):
    """Repo git minimo: um commit, para ter HEAD e conseguir sujar a arvore."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    return tmp_path


def _norm(caminho):
    return action_guard._norm(caminho)


class TestNorm:
    def test_prefixo_ponto_e_barra(self):
        assert _norm("./a/b.py") == "a/b.py"

    def test_backslash_vira_barra(self):
        assert _norm("Scripts\\App.py") == "scripts/app.py"

    def test_minúsculas_e_espaco(self):
        assert _norm("  ./Foo.PY ") == "foo.py"


class TestAcoesDeclaradas:
    def test_so_linhas_de_acao(self):
        relato = ("AÇÃO: ajustei scripts/app.py e docs/lei.md\n"
                  "sem ação: scripts/outro.py\n"
                  "Papinho solto sobre x.py\n")
        citados = action_guard._acoes_declaradas(relato)
        assert "scripts/app.py" in citados
        assert "docs/lei.md" in citados
        assert "scripts/outro.py" not in citados

    def test_relato_vazio(self):
        assert action_guard._acoes_declaradas("") == set()

    def test_acao_sem_caminho_nao_cita_nada(self):
        assert action_guard._acoes_declaradas("AÇÃO: revisei o projeto\n") == set()


class TestCheck:
    def test_relato_ausente(self, tmp_path):
        ok, detalhe = action_guard.check(str(tmp_path), str(tmp_path / "nope.md"))
        assert ok is False
        assert "relato do worker não encontrado" in detalhe

    def test_repo_sem_git(self, tmp_path):
        relato = tmp_path / "r.md"
        relato.write_text("AÇÃO: mexi\n", encoding="utf-8")
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is False
        assert "não é repo git" in detalhe

    def test_repo_limpo_passa(self, tmp_path):
        _repo(tmp_path)
        relato = _relato(tmp_path, "AÇÃO: nada\n")
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is True
        assert "nenhuma mudança no repo" in detalhe

    def test_mudanca_sem_acao_reprova_listando(self, tmp_path):
        _repo(tmp_path)
        (tmp_path / "app.py").write_text("x = 2\n", encoding="utf-8")
        relato = _relato(tmp_path, " tirei um print\n")
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is False
        assert "mudança sem ação declarada" in detalhe
        assert "app.py" in detalhe

    def test_acao_citando_arquivo_passa(self, tmp_path):
        _repo(tmp_path)
        (tmp_path / "app.py").write_text("x = 3\n", encoding="utf-8")
        relato = _relato(tmp_path, "AÇÃO: corrigi app.py\n")
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is True
        assert "todos citados" in detalhe

    def test_acao_com_prefixo_de_diretorio_cobre(self, tmp_path):
        _repo(tmp_path)
        (tmp_path / "pkg" / "sub").mkdir(parents=True)
        (tmp_path / "pkg" / "sub" / "core.py").write_text("y = 1\n", encoding="utf-8")
        # contrato real: o match é `d + "/"` após _norm (normpath come a barra
        # final), então citar "pkg/sub/" vira d="pkg/sub" e cobre
        # "pkg/sub/core.py" — citar "pkg/core" NÃO cobriria "pkg/core.py".
        relato = _relato(tmp_path, "AÇÃO: ajustei pkg/sub/\n")
        ok, _ = action_guard.check(str(tmp_path), str(relato))
        assert ok is True

    def test_prefixo_sem_barra_nao_cobre(self, tmp_path):
        _repo(tmp_path)
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "core.py").write_text("y = 1\n", encoding="utf-8")
        relato = _relato(tmp_path, "AÇÃO: ajustei pkg/core\n")
        ok, _ = action_guard.check(str(tmp_path), str(relato))
        assert ok is False  # "pkg/core" não é prefixo-com-barra de "pkg/core.py"

    def test_amostra_de_tres_e_contador(self, tmp_path):
        _repo(tmp_path)
        for i in range(5):
            (tmp_path / f"f{i}.py").write_text(f"v = {i}\n", encoding="utf-8")
        relato = _relato(tmp_path, "AÇÃO: nada citado\n")
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is False
        assert "(+2)" in detalhe  # 5 arquivos, amostra de 3

    def test_relato_ilegivel(self, tmp_path):
        _repo(tmp_path)
        (tmp_path / "app.py").write_text("x = 9\n", encoding="utf-8")
        relato = tmp_path / "dir.md"  # caminho que existe e é diretório
        relato.mkdir()
        ok, detalhe = action_guard.check(str(tmp_path), str(relato))
        assert ok is False
        assert "relato" in detalhe


class TestMain:
    def test_sem_argumentos(self, capsys):
        # main lê sys.argv; isola o teste do argv do pytest
        argv = sys.argv[:]
        sys.argv = ["action_guard"]
        try:
            from scripts.action_guard import main
            rc = main()
        finally:
            sys.argv = argv
        saida = capsys.readouterr().out
        assert rc == 1
        assert "FAIL" in saida and "--root" in saida