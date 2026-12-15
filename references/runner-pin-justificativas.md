# Pin do runner — justificativas de re-pin

O pin vive **fora** do repo (`~/.hermes/state/roger-runner-pin.json`, gravado por
`$HERMES_SCRIPTS/roger-runner-pin.py`). Ele congela o hash do crítico para que
o réu não possa reescrever o código que aprova a entrega. Hash divergente →
`GATE=blocked ... motivo=runner_drift`, exit 3.

Como o pin não versiona junto com o código, **toda mudança legítima no runner
precisa de uma linha aqui**: o hash novo, o motivo, o commit que o introduziu e
quem repinou. Sem isso o drift fica sem explicação e o próximo avaliador não
sabe distinguir correção de adulteração.

```bash
# estado atual (rc=3 se divergir)
$HERMES_PY $HERMES_SCRIPTS/roger-runner-pin.py check
# repinar DEPOIS de commitar a mudanca e com os testes verdes
$HERMES_PY $HERMES_SCRIPTS/roger-runner-pin.py pin --by "<quem/rodada/round>"
# conferir que o gate passa com o pin novo
ROGER_RUNNER_PY_SHA256=$($HERMES_PY $HERMES_SCRIPTS/roger-runner-pin.py env --key py) \
  ./scripts/loop_runner.py --config loop.json
```

## Registro

### 2026-12-15 — js=`1af7d7815f161797`

- **Motivo:** correção medida, não adulteração. O commit `8e2cea7` (release 1.5.1) adicionou o bloco `module.exports` e o guard `isMainModule` a `scripts/loop_runner.js` para que o runner possa ser importado como módulo em testes in-process sem executar `main()` — paridade com o contrato do pin (testabilidade do critic). Isso alterou o hash JS de `6d5550e5694629d1` para `1af7d7815f161797`, gerando o `runner_drift` do gap da rodada 2. As 3 cópias do runner (canônica + 2 espelhos) foram re-sincronizadas e estão idênticas.
- **Commits:** `8e2cea7` (release: 1.5.1 — versão canônica e cópias alinhadas; adicionou module.exports a loop_runner.js).
- **Prova antes de repinar:** `python3 scripts/sync_copies.py --check` → todas as cópias idênticas à canônica; `pytest tests/test_runner_pin_ledger.py tests/test_fingerprint_schema.py tests/test_sync_copies_unit.py` → 35 passed; `node scripts/selftest.js` → TUDO OK.
- **Quem:** worker `general`, rodada 2 do loop — gap `runner_drift` (`js 1af7d7815f161797 != 6d5550e5694629d1`). Re-pin pendente do orquestrador via `roger-runner-pin.py pin --by general/round-2`.

### 2026-12-03 — py=`064aab146fd694aa` js=`6d5550e5694629d1`

- **Motivo:** correção medida, não adulteração. O ramo `except ImportError` de
  `scripts/loop_runner.py` (execução direta, `python scripts/loop_runner.py`)
  não re-exportava `CHECK_KEYS`, `TOP_LEVEL_KEYS`, `FINGERPRINT_EXCLUDE`,
  `RUNNER_VERSION`, `_sha256_file` e `parse_junit_xml` — só o ramo
  `from scripts.gate_core` trazia. Resultado medido: carregado pelo caminho
  direto, `mod.CHECK_KEYS` explodia com `AttributeError` e
  `tests/test_fingerprint_schema.py` ficava vermelho (313 passed, 1 failed).
- **Commits:** `90c6053` (fix) e `a95e008` (`tests/test_runner_pin_ledger.py`,
  13 testes que travam o contrato do pin de dentro do repo).
- **Prova antes de repinar:** `python3 scripts/sync_copies.py --check` → todas as
  cópias idênticas à canônica; `pytest tests/test_runner_pin_ledger.py
  tests/test_fingerprint_schema.py tests/test_sync_copies_unit.py` → 35 passed;
  `node scripts/selftest.js` → TUDO OK; runner com o pin novo → `GATE=passed`,
  exit 0.
- **Quem:** worker `general`, rodada 2 do loop — gap `runner_drift`
  (`py e81a9506abdaa1ae != None`).

### 2026-12-03 — pin de origem da campanha (antes da rodada 2)

- py=`e81a9506abdaa1ae`, js=`6d5550e5694629d1` — base
  `59203a9` (congelamento do worktree antes da campanha).