# AGENTS.md — ai-test-loop

> Mesclar, nunca substituir. Projeto do ecossistema Samuel (runner/gate determinístico 0-100 para agentes).

## Papel
- `ai-test-loop` é o **runner/gate** (Node/Python): executa checks reais, pontua 0-100, bloqueia entrega abaixo do threshold (fail-closed).
- Roger (`loop_orchestrator_unified.py`) orquestra campanhas; config por slug em `~/.hermes/config/test-loop/<slug>.json`.

## Fluxo urdume (PADRÃO para este projeto)
Este projeto segue spec-driven (urdume) como camada de INÍCIO antes do Roger/gate:
1. Brief/entrevista: `~/projetos/ferramentas/urdume/scaffold/corredor/brief_entrevista.py`
2. Validar (fail-closed): `brief_validar.py` — o brief é inválido até passar.
3. Gerar/mesclar config+claims: `config_gerar.py` (ADITIVO, nunca substitui; `.bak` datado; idempotente). Grava também `<slug>.claims.json` (formato do orquestrador vivo).
4. Intake/lançamento (quando autorizado): `intake.py` (host gate + approvals).
5. Gate/atestado: Roger + `loop_runner.py` (prova real: comando, exit, saída).

Artefatos deste projeto:
- Brief: `~/projetos/ferramentas/urdume/scaffold/corredor/briefs/ai-test-loop/ai-test-loop-20261220.json`
- Config: `~/.hermes/config/test-loop/ai-test-loop.json` (bloco `brief`, origem `urdume-corredor v1`)
- Claims: `~/.hermes/config/test-loop/ai-test-loop.claims.json`

## Regras
- Mesclar, nunca substituir; backup datado antes de alterar config.
- Não mudar lógica do runner (`scripts/loop_runner.*`, `repo_probe.*`) sem necessidade; mudança cirúrgica + testes.
- Nenhuma ação externa (push/deploy/npm/PyPI) sem confirmação explícita do dono.
- Fatos/provas no fechamento (comando, rc, path). Sem hardcode de segredo/token.

## Estado
- Fase atual: spec+config alinhados (urdume) — 20/12/2026.
- Verificação: `brief_validar.py` PASS; claims/config presentes (ver provas no turno).
