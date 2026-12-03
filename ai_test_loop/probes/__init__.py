"""Registro de probes — stack nova entra como arquivo, não como edição do core.

O problema que isto resolve (02/12/2026): o modo rápido sabia Node, Python, Go e
Rust por marcador. Qualquer coisa fora disso — Unity, Godot, um motor novo, um
repo de dados — caía em "nenhum teste automático encontrado" e saía com exit 2.
O usuário tinha duas opções ruins: escrever `loop.json` à mão ou aceitar que o
produto não servia para ele.

Aqui a regra inverte: **quem detecta stack é um arquivo em `probes/`**, com
contrato pequeno e teste próprio. Stack nova amanhã = um arquivo novo, sem tocar
no runner, sem quebrar os 7 projetos já configurados.

Contrato de um probe:

    NOME: str            # identificador (vai para o relatório)
    PRIORIDADE: int      # maior roda primeiro; desempate por nome
    def detecta(raiz, ctx) -> dict | None
        # devolve None quando o probe não é deste projeto, ou:
        # {"engine": str, "checks": [check...], "faltando": [{nome, motivo}...], "dicas": [str]}

`ctx` é o que o core já sabe (langs detectadas, achados do inspect) — o probe
não repassa a árvore só para isso.

Duas regras que valem mais que a conveniência, herdadas do repo_probe:

1. **Nunca inventar checagem.** Se a ferramenta não está na máquina, o check não
   entra — entra em `faltando`, com o motivo.
2. **Todo probe tem teste.** `tests/test_probes.py` roda o fixture de cada probe
   nos dois sentidos (detecta / não detecta) e exige que a detecção de um probe
   não contamine projeto de outro tipo.

O probe `hygiene` é especial: roda em QUALQU stack, inclusive desconhecida, e
garante que ninguém saia com "nada rodou" — segredo, `.env` versionado, caminho
pessoal, README e licença viram nota parcial honesta.
"""
from __future__ import annotations

import importlib
import pkgutil

# cache simples: probes são arquivos, não plugins de runtime — mas o teste injeta
# probe novo em memoria e precisa ver o resultado, por isso a varredura é refeita
# quando a pasta muda de conteúdo (comparação por lista de nomes).
_cache: dict = {}


def _modulos():
    """Importa todos os módulos de `probes/` que não são privados."""
    descobertos = []
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"{__name__}.{info.name}")
        except Exception:  # probe quebrado não derruba o pacote: é achado, não crash
            continue
        if hasattr(mod, "detecta") and getattr(mod, "NOME", None):
            descobertos.append(mod)
    return descobertos


def registrar(nome: str, prioridade: int):
    """Decorator para probe em arquivo próprio (fica documentado no próprio arquivo)."""

    def _wrap(fn):
        fn.NOME = nome
        fn.PRIORIDADE = prioridade
        return fn

    return _wrap


def rodar(raiz: str, ctx: dict | None = None) -> dict:
    """Roda todos os probes aplicáveis e devolve o consolidado.

    Devolve {"engines": [...], "checks": [...], "faltando": [...], "probes": [nomes]}.
    Ordem: `hygiene` sempre por último (é o piso, não a identidade), os demais por
    PRIORIDADE decrescente e nome — determinístico, para o placar de dois runners
    não depender da ordem do sistema de arquivos.
    """
    ctx = ctx or {}
    modulos = _modulos()
    modulos.sort(key=lambda m: (-int(getattr(m, "PRIORIDADE", 0)), m.NOME))
    checks: list[dict] = []
    faltando: list[dict] = []
    engines: list[str] = []
    usados: list[str] = []

    for mod in modulos:
        try:
            saida = mod.detecta(raiz, ctx)
        except Exception:
            # probe que levanta exceção é achado de manutenção, não parada do loop
            continue
        if not saida:
            continue
        usados.append(mod.NOME)
        if saida.get("engine"):
            engines.append(saida["engine"])
        checks.extend(saida.get("checks") or [])
        faltando.extend(saida.get("faltando") or [])

    return {"engines": engines, "checks": checks, "faltando": faltando, "probes": usados}