"""Memorial de regressão — o bug que "voltou" deixa de passar em silêncio.

O problema medido em 02/12/2026 com as lives do El Gato: ele conserta o braço do
personagem, o Claude diz "arrumei", e no dia seguinte o braço está bugado de novo.
O runner já comparava notas entre rodadas, mas não sabia **quem** era o bug de
ontem — um FAIL novo e um FAIL antigo tinham o mesmo peso no relatório.

Este módulo dá nome às falhas: cada gap que falha recebe uma assinatura estável
(nome da checagem + motivo normalizado). O memorial guarda o histórico e o runner
passa a dizer, além do SCORE:

    REGRESSOES: novas=2 recorrentes=1 corrigidas=0

Regra que define o valor disto: **falha recorrente vira gap bloqueante.** Não é
desconto de ponto — é veto, do mesmo tipo do `blocking_gaps`. Entregar duas vezes
o mesmo defeito com o gate verde é exatamente o que o produto existe para impedir.

Contrato de arquivo (nunca dentro do projeto do usuário):
`<dir>/.<config-stem>-known-bugs.json`, ao lado do state. Estrutura:

    {"bugs": {"<sha1>": {"label": ..., "hits": N, "first_seen": iso,
                         "last_seen": iso, "status": "open"|"fixed"}}}

Regras de honestidade (mesmas do repo_probe): a assinatura NUNCA inclui tempo de
execução, caminho absoluto nem linha que mude sem o defeito mudar. Um bug que
muda de mensagem de erro vira assinatura nova — dito como "nova", nunca escondido
como "recorrente".
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import re
import unicodedata


def normaliza(texto: str) -> str:
    """Minúsculas, sem acento, sem número de linha, sem espaços repetidos.

    Tira o que muda sem o defeito mudar: número de linha do log, caminho
    absoluto, contagem de tokens. Mantém o que identifica a falha.
    """
    if not texto:
        return ""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower()
    # timestamp e hora mudam entre duas ocorrências do MESMO bug (medido 02/12/2026
    # no memorial de crons: "[2026-12-02T03:14:22]" vs texto limpo virava bug novo)
    t = re.sub(r"\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}:\d{2}", "<ts>", t)
    t = re.sub(r"\b\d{2}:\d{2}:\d{2}\b", "<hora>", t)
    # prefixo de log ("[2026-12-02T03:14:22]" / "[03:14:22]") não identifica o
    # defeito: some com os colchetes, senão a linha com timestamp e a sem viram
    # dois bugs. Medido 02/12/2026 no memorial de crons.
    t = re.sub(r"\[\s*<ts>\s*\]|\[\s*<hora>\s*\]", "", t)
    t = t.strip(" []")
    t = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:ms|s|segundos?)\b", "<tempo>", t)
    t = re.sub(r"\b\d+\s*(?:passed|failed|error|errors)\b", "<contagem>", t)
    t = re.sub(r"line\s+\d+", "line <n>", t)
    t = re.sub(r":\d+\b", ":<n>", t)
    t = re.sub(r"[0-9a-f]{8,}", "<hash>", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def assinatura(nome_check: str, evidencia: str) -> str:
    """SHA256 estável da falha: nome da checagem + motivo normalizado."""
    base = f"{nome_check.strip()}||{normaliza(evidencia)[:400]}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def rotulo(nome_check: str, evidencia: str) -> str:
    """Texto curto e legível do bug — o que aparece no relatório e no cartão."""
    ultima = ""
    for linha in (evidencia or "").strip().splitlines():
        if linha.strip():
            ultima = linha.strip()
    ultima = re.sub(r"\s+", " ", ultima)[:120]
    return f"{nome_check}: {ultima}" if ultima else nome_check


def carrega(caminho: str) -> dict:
    import json
    import os
    if not os.path.exists(caminho):
        return {"bugs": {}}
    try:
        with open(caminho, "r", encoding="utf-8") as fh:
            dados = json.load(fh)
    except (OSError, ValueError):
        return {"bugs": {}}
    dados.setdefault("bugs", {})
    return dados


def aplica(caminho: str, resultados: list[dict]) -> dict:
    """Atualiza o memorial com os resultados desta rodada e devolve o resumo.

    `resultados` é a lista de checks do runner (com `passed`, `name`,
    `evidence`). Devolve:

        {"novas": [labels], "recorrentes": [labels], "corrigidas": [labels],
         "persistente": [assinaturas que falham de novo],
         "total_open": int}

    Escreve o arquivo de volta. Falha de escrita NUNCA derruba a rodada: o
    memorial é acelerador de veredito, não condição para existir nota.
    """
    import json
    memoria = carrega(caminho)
    bugs = memoria["bugs"]
    agora = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")

    novas, recorrentes, corrigidas, persistente = [], [], [], []
    falhas_agora: dict[str, str] = {}

    for r in resultados:
        if r.get("passed"):
            continue
        sig = assinatura(r["name"], r.get("evidence", ""))
        lab = rotulo(r["name"], r.get("evidence", ""))
        falhas_agora[sig] = lab
        anterior = bugs.get(sig)
        if anterior is None:
            bugs[sig] = {"label": lab, "hits": 1, "first_seen": agora,
                         "last_seen": agora, "status": "open"}
            novas.append(lab)
        else:
            anterior["hits"] = int(anterior.get("hits", 0)) + 1
            anterior["last_seen"] = agora
            if anterior.get("status") != "open":
                # voltou depois de ter sido dada como corrigida: a pior das
                # hipóteses, porque o veredito anterior já tinha passado por ela.
                persistente.append(sig)
            else:
                persistente.append(sig)
            anterior["status"] = "open"
            recorrentes.append(lab)

    # O que estava aberto e agora passa: corrigido. Só conta quem já tinha
    # passado a existir no memorial — não infla o placar com check novo.
    for sig, info in bugs.items():
        if sig in falhas_agora:
            continue
        if info.get("status") == "open":
            info["status"] = "fixed"
            info["fixed_at"] = agora
            corrigidas.append(info.get("label", sig))

    memoria["updated_at"] = agora
    try:
        import os
        os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as fh:
            json.dump(memoria, fh, indent=2, ensure_ascii=False)
    except OSError:
        pass

    return {"novas": novas, "recorrentes": recorrentes, "corrigidas": corrigidas,
            "persistente": persistente,
            "total_open": sum(1 for b in bugs.values() if b.get("status") == "open")}


def gaps_de_regressao(resumo: dict) -> list[str]:
    """Gaps bloqueantes a partir do memorial: só o que falhou de novo."""
    return [f"regressão: {lab}" for lab in resumo.get("recorrentes", [])]