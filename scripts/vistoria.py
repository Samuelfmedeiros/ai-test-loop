"""Cartão de vistoria — o veredito em 10 linhas, em português de gente.

Quem pede a nota muitas vezes não é programador: é o dono do produto, o
streamer, o cliente. A saída técnica (`SCORE=`, `GAPS=`, fingerprints) continua
existindo porque CI e script dependem dela — mas ela não responde à pergunta
"meu projeto está bom?".

Medido em 02/12/2026 com as lives do El Gato: ele lê um PDF de 9 seções? Não.
Ele lê um cartão com a nota, o que quebrou e o que fazer agora.

Regras do cartão (testadas em tests/test_vistoria.py):

1. **No máximo 10 linhas de conteúdo.** Estourou, corta — o cartão não é relatório.
2. **No máximo 3 itens de correção**, os de maior peso primeiro. A lista completa
   vive no `EVIDENCE=`; o cartão é o que se age hoje.
3. **Zero jargão**: nada de `SCORE`, `GATE`, `exit code`, `fingerprint`, `check`.
   Nota, veredito, o que consertar, o que não deu para verificar.
4. **Regressão aparece antes de tudo**: bug que voltou é o que mais importa,
   porque a rodada anterior já tinha deixado passar.
"""
from __future__ import annotations

MAX_LINHAS = 10
MAX_ITENS = 3

# Tradução do jargão do runner para o cartão. A chave é o que aparece no
# relatório técnico; o valor é o que o leitor entende sem tradução mental.
TRADUCAO = (
    ("exit code", "código de saída"),
    ("fingerprint", "impressão digital"),
    ("config_drift", "mudança de régua"),
    ("blocking_gap", "item que veta a entrega"),
)


def _traduz(texto: str) -> str:
    for de, para in TRADUCAO:
        texto = texto.replace(de, para)
    return texto


def _encurta(texto: str, n: int = 78) -> str:
    t = " ".join((texto or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def render(nome: str, nota: float, corte: float, gate: str,
           itens: list[str] | None = None,
           regressoes: int = 0, nao_verificado: list[str] | None = None,
           orcamento_nao_rodados: int = 0) -> str:
    """Monta o cartão. `itens` = rótulos curtos do que consertar, já ordenados."""
    itens = list(itens or [])[:MAX_ITENS]
    nao_verificado = list(nao_verificado or [])
    titulo = f"VISTORIA — {nome}"
    borda = "─" * max(44, len(titulo) + 2)
    linhas: list[str] = [f"┌{borda}┐"]

    ok = gate == "passed"
    veredito = "APROVADO" if ok else ("REPROVADO" if gate in ("failed", "blocked") else "SEM VEREDITO")
    linhas.append(f"  NOTA {nota:.0f}/100   ( Precisa de {corte:.0f} )   →  {veredito}")
    linhas.append("")

    if regressoes:
        linhas.append(f"  ⚠ {regressoes} problema(s) que VOLTOU(aram) — a rodada anterior já tinha liberado.")
        linhas.append("    Isso veta a entrega sozinho: corrija antes de qualquer coisa.")

    if itens:
        linhas.append("  O que consertar (na ordem):")
        for i, item in enumerate(itens, 1):
            linhas.append(f"    {i}. {_encurta(_traduz(item))}")
    else:
        linhas.append("  Nenhum problema encontrado no que deu para verificar."
                      if ok else "  Nada lista de conserto — veja o relatório completo.")
    linhas.append("")

    if nao_verificado:
        linhas.append(f"  Não deu para verificar ({len(nao_verificado)}): "
                      + "; ".join(_encurta(x, 34) for x in nao_verificado[:MAX_ITENS])
                      + (" …" if len(nao_verificado) > MAX_ITENS else ""))
    if orcamento_nao_rodados:
        linhas.append(f"  {orcamento_nao_rodados} verificação(ões) não rodou(aram) por falta de tempo.")
    linhas.append(f"└{borda}┘")

    # Corte de segurança: o cartão nunca passa de 10 linhas de conteúdo.
    return "\n".join(linhas[: 2 + MAX_LINHAS])


def cartao_de_resultados(cfg: dict, results: list[dict], score: float, gate: str,
                         faltando: list[dict] | None = None,
                         regressoes: int = 0, orcamento_nao_rodados: int = 0) -> str:
    """Deriva o cartão a partir dos resultados do runner.

    `gate` é a STRING do relatório ("passed"/"failed"/"blocked"/"inconclusive").
    Medido 02/12/2026: a primeira versão fazia `"passed" if gate else ...` —
    `"failed"` é string não-vazia, portanto VERDADEIRA, e o cartão dizia APROVADO
    com nota 40. Cartão que aprova reprovado é pior que não ter cartão.
    """
    ruins = [r for r in results if not r["passed"] and r.get("required", True)]
    # maior peso primeiro: o que mais custa na nota é o que se conserta antes
    ruins.sort(key=lambda r: -(r.get("weight") or 0))
    itens = []
    for r in ruins:
        ev = (r.get("evidence") or "").strip().splitlines()
        motivo = ev[-1][:80] if ev else ""
        itens.append(f"{r['name']}{f' — {motivo}' if motivo else ''}")
    nao_verificado = [f.get("nome", "?") for f in (faltando or [])]
    return render(cfg.get("name", "projeto"), score, float(cfg.get("threshold", 85)),
                  gate, itens, regressoes, nao_verificado, orcamento_nao_rodados)