# AGENTS.md — ai-test-loop

> Mesclar, nunca substituir. Projeto público: runner/gate determinístico 0-100 para agentes.

## Papel
- `ai-test-loop` é o produto público (GitHub/npm): runner/gate determinístico (Node/Python) que executa checks reais, pontua 0-100 e bloqueia entrega abaixo do threshold (fail-closed).
- Funciona de forma autônoma a partir de um `loop.json`; não depende de nenhuma ferramenta local do dono.

## Spec-first (urdume)
- O urdume é uma ferramenta complementar, privada e separada — não faz parte deste produto e não é pré-requisito.
- Quando usado, o fluxo é: brief/entrevista → validar (fail-closed) → gerar/mesclar config+claims de forma aditiva → gate determinístico.
- Neste produto, o gate é sempre `scripts/loop_runner.*`; urdume é, no máximo, uma camada de spec opcional.

## Identidade — um único Roger neste produto
- **Roger público = ai-test-loop** (este repo). É o único Roger desta entrega pública.
- Ferramentas privadas do dono (orquestrador local, urdume) são externas e não fazem parte do produto.
- Nenhuma doc pública deste repo deve citar paths/configs locais do dono nem apresentar ferramentas privadas como parte do produto.

## Regras
- Mesclar, nunca substituir; backup datado antes de alterar config.
- Não mudar lógica do runner (`scripts/loop_runner.*`, `repo_probe.*`) sem necessidade; mudança cirúrgica + testes.
- Nenhuma ação externa (push/deploy/npm/PyPI) sem confirmação explícita do dono.
- Fatos/provas no fechamento (comando, rc, path). Sem hardcode de segredo/token.

## Estado
- Verificação de referência: `node scripts/selftest.js` + `python3 -m pytest -q` (392 testes).
