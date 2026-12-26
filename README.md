# ai-test-loop

*[Português](README.pt-BR.md)*

**Your agent grades its own homework.** This makes that impossible: a critic script runs real checks,
scores the artifact 0–100, and a fail-closed gate blocks delivery below the threshold.

```bash
npx ai-test-loop --config loop.json     # zero install, no Python needed
```

**Using Claude Code?** Install it as a plugin — the skill loads automatically
when the agent is about to declare work done:

```
/plugin install ai-test-loop --marketplace Samuelfmedeiros/ai-test-loop
```

**Any of the other agents?** One command installs it across 79 of them
(Codex, Cursor, Copilot, Gemini CLI, Zed, Cline, Amp, Goose, OpenCode and more),
verified 2026-12-16 with `npx skills add`:

```bash
npx skills add Samuelfmedeiros/ai-test-loop
```

**Just want a score for your project?** Paste the path or the GitHub URL — no config file:

```bash
npx ai-test-loop --repo https://github.com/you/your-project
```

**Don't want to install anything?** Paste your repo link (or drop a private repo's `.zip`) and read
the score, gaps and evidence in your browser, in seconds:
**https://skills.seu.pet/avaliar?utm_source=github&utm_medium=readme&utm_campaign=web-evaluator**

Real output from a project that had no config at all (the CLI prints in Portuguese, pt-BR, today — an English output mode is not shipped yet):

```
  PASS  testes automáticos (npm)     w=40.0     3.93s  8 passed
  FAIL  padrão do código             w=10.0     0.07s  7 fixable with --fix

  Resultado de ai-test-loop
  ----------------------------
  Nenhuma falha grave, mas a nota ficou abaixo do corte por causa dos avisos.

  Nota (parcial): 80 de 100 — precisa de 85 para passar.

  Não deu para checar (e por isso não conta como falha):
    - testes automáticos (Python): o projeto precisa de 'pytest' (pip install pytest)

SCORE=80.0
GATE=failed (round 1/1)
```

Quick mode obeys three rules, and they are why its score can be trusted:

- **It never invents a check.** A missing tool is reported as "could not check" — it never becomes
  a failure, and never becomes a pass either.
- **It never writes inside your project.** All state lives in `~/.cache/ai-test-loop/<hash>/`.
- **Nothing ran means no verdict.** If the environment is incomplete, you get exit code **2**
  ("could not judge") instead of a fake green. Exit codes: `0` passed, `1` failed, `2` inconclusive.

Real output, not a mockup:

```
  PASS  unit tests                   w=40     12.4s  41 passed in 12.31s
  FAIL  build                        w=20      3.1s  error TS2307: Cannot find module './api'
  PASS  no secrets                   w=15      0.8s  no leaks found
SCORE=75.0
GATE=failed (round 1/8)
GAPS=["build: exit code 2, expected 0"]
```

> **Want this wired into your repo, with the visual-diff gate and the delivery report?**
> The ready-made packs are at **https://skills.seu.pet/en/p/pack-completo?utm_source=npm&utm_medium=readme&utm_campaign=ai-test-loop**
> — or grab the free runner first and see if the loop earns its place.

No API keys, no dependencies, no model calls. The runner is deliberately dumb: exit codes and
optional output patterns decide pass/fail. The model never gets to *say* the work is good — it has
to *show* it.

---

## Install

Same package name everywhere. Both registries, same name:

```bash
npx ai-test-loop --help          # Node 18+ — nothing to install
pip install ai-test-loop         # Python 3.9+ — same engine (PyPI)
```

`npx` is the fastest path: it downloads and runs in about five seconds, no virtualenv, no Python.
The npm package carries a Node port of the runner; the PyPI package carries the Python one. Both
print the same `SCORE=` / `GAPS=` / `EVIDENCE=` contract, so the gate you run locally is the gate CI
runs.

Verify with a dry run — it lists the checks and weights without executing anything:

```bash
npx ai-test-loop --config templates/loop.example.json --dry-run
```

> Older docs and articles mention `pip install agent-test-loop`. That is the previous PyPI name and
> still works — it is the same engine, kept as a mirror so existing installs do not break. New code
> should use `ai-test-loop`.

## Spec-first (urdume)

The recommended path in this ecosystem is **spec before checks** (urdume corridor). Urdume is a
separate, private companion tool — not part of ai-test-loop, and not required to use it:

1. Capture the objective as a brief (problem, result, scope, acceptance criteria).
2. Validate fail-closed (`brief_validar.py`).
3. Generate/merge config + claims additively (`config_gerar.py`) — dated `.bak`, idempotent, never replaces existing config.
4. Prove with the deterministic gate — `ai-test-loop` runs real checks and reports command, exit, output.

This keeps acceptance criteria traceable to a human brief. ai-test-loop stays the deterministic
gate; urdume is an optional spec layer. ai-test-loop works standalone with just a `loop.json`.

## The problem

Ask an agent "is this done?" and it answers about its own reasoning. The same context that produced
the artifact also decides it is correct, so real defects survive to delivery:

- a handler that is never called (tests pass, feature dead)
- a test that passes because it asserts nothing
- a page that breaks only at mobile width
- a migration that works on the author's data and nowhere else
- a "fix" that reverted a config someone changed on purpose

Running "one more review pass" does not help, because the reviewer and the builder are the same
process. Separating them is the whole trick.

## Quickstart

```bash
npx ai-test-loop --config loop.json
```

Describe your checks once — name, command, weight:

```json
{
  "name": "my-project",
  "threshold": 85,
  "max_rounds": 8,
  "checks": [
    {"name": "unit tests", "cmd": "pytest -q", "weight": 35, "timeout_s": 900},
    {"name": "type check", "cmd": "mypy src", "weight": 10},
    {"name": "build",      "cmd": "npm run build", "weight": 20},
    {"name": "api up",     "cmd": "curl -sS 127.0.0.1:8000/health", "weight": 15,
     "must_match": "\"status\"\\s*:\\s*\"ok\""},
    {"name": "no secrets", "cmd": "gitleaks detect --no-banner", "weight": 20,
     "fail_if_output_matches": "leaks found: [1-9]", "severity": "block"}
  ]
}
```

A check that sets `required: true` without `severity` is **rejected at load**:
`required` alone never blocked anything (it only removed the check from the
"non-blocking" list), so the config author believed to have a wall and had a
discount. Declare `"block"` or `"score"` — the ambiguity is a config error.

`severity` decides what a failing check does:

- `"score"` (default) — the check costs its weight; the gate is the number.
- `"block"` — the check vetoes the run regardless of the total. A failing
  `block` check prints `GATE=blocked` and exits **3** (distinct from 1, "score
  too low"), so CI can tell "quality is short" from "wall". Use it for the
  checks where a high score must never buy a pass: secrets, SAST, auth.
  An absent `severity` keeps the previous behaviour, so existing configs are
  unaffected.

Output is machine-readable, so the *agent* can act on it and a CI job can gate on it:

```
SCORE=75.0
THRESHOLD=85
GATE=failed (round 1/8)
GAPS=["build: exit code 2, expected 0"]
EVIDENCE=loop-report-r1.json
```

Exit code is `0` when the gate passes and `1` when it fails — so `npx ai-test-loop --config
loop.json` is a valid CI step on its own, with no parsing.

Fix the **single largest** gap, run `--round 2`, repeat. Cap the rounds (8 is plenty): if the score
never converges, the check set is wrong, not the code.

`--round` cannot be used to buy extra attempts. The round number always advances
from the state file: `--round 1` on a run that already did three rounds becomes
round 4 and aborts with `exceeded max_rounds`. The flag can move the counter
forward, never back — an abort only happens once per run either way.

The first round fingerprints the config (`config_sha256`) and every later round
compares. Rewriting the config between rounds — deleting the check that failed,
lowering a weight, dropping the threshold — sets `config_drift: true` in the
report with `expected`/`actual` **and invalidates the gate** (`GATE=blocked`,
exit `3`). Detection alone was not enough: the config is written by the same
agent being graded, so recording the attack while keeping the verdict is
accepting the attack. Re-run with `--approve <approval_id>` to re-baseline; the
id and timestamp land in the state file as `approval_id`/`approval_ts`.
Changing only `name` is not drift; the fingerprint covers `threshold`,
`max_rounds`, `strict_tests` and the per-check `cmd`, `weight`, `severity`,
`required`, `expect_exit`, `must_match`, `fail_if_output_matches`, `timeout_s`,
`min_passed` and `allow_skipped`.

Freezing the config is not enough when the graded agent also owns the code that
reads it: `score()` rewritten to `return 100.0` passes any config hash. So the
report publishes `runner: {version, py_sha256, js_sha256}` and the orchestrator
— outside the repo — pins that hash and injects `ROGER_RUNNER_PY_SHA256`. A
divergent hash means `GATE=blocked`, exit `3`, `motivo=runner_drift`; the
legitimate case needs `--approve-runner --approve-runner-reason "<why>"`, because
approving without a reason is not approving. Every legitimate change to the
runner costs a re-pin, so the justification (new hash, reason, commit, proof) is
versioned in
[`references/runner-pin-justificativas.md`](references/runner-pin-justificativas.md),
and the contract itself is locked inside the repo by
`tests/test_runner_pin_ledger.py`.

## Config reference

| Key | Meaning |
|---|---|
| `cmd` | (required) shell command, run with `bash -o pipefail -c` |
| `weight` | (required) points; weights are normalised, they need not sum to 100 |
| `timeout_s` | default 900 — a timeout is a **FAIL**, never a skip |
| `min_passed` | minimum tests reported as passed; an unrecognised summary is **NOT VERIFIABLE**, never a pass |
| `allow_skipped` | `false` fails the check on any skipped/xfail/todo count; omit to stay unpoliced |
| `strict_tests` | (top level) `true` sets `allow_skipped: false` on every check |
| `expect_exit` | default 0 |
| `must_match` | regex that must appear in the combined stdout+stderr |
| `fail_if_output_matches` | regex that fails the check when it appears |
| `required` | default `true`; `false` scores 0 but reports as a non-blocking gap |
| `cwd` | working directory for that check |

`bash -o pipefail` is not decoration: without it `pytest | tail` returns tail's exit code (0), so a
failing suite scores as passing. That is the most common false green in runners like this one.

## The four roles (never merge them)

| Role | Who | Job |
|---|---|---|
| Orchestrator | the agent running the task | picks checks, runs rounds, owns the report |
| Builder | the agent/model that wrote the artifact | fixes one class of gap per pass |
| Critic | this script + your checks | runs real commands, returns score + gaps |
| Reviewer | a **separate** context/model | audits critic and builder, can reopen the loop |

Rule zero: builder ≠ critic ≠ reviewer. If one context does all three, the loop is theatre.

## Three rules that make it honest

1. **Every point is earned by a command that actually ran.** No points for "read the code". The
   report stores the raw output next to each score.
2. **A skipped test is not a passing test.** `strict_tests: true` (or
   `allow_skipped: false` per check) rejects any `skipped`/`xfailed`/`todo`
   count and requires a recognisable test count; a summary the runner cannot
   parse becomes `NOT VERIFIABLE`, never a pass. Note that `pytest -q` with
   warnings enabled prints only `.s [100%]` and no summary line — the runner
   falls back to counting the progress characters.
3. **`NOT VERIFIABLE` is not a pass.** If a check cannot run (missing device, no network, jail), it
   scores 0 and the report says why. Silent skips are how a green board lies.
4. **The security gate is fail-closed.** A secret in the diff or history, a high-severity SAST
   finding, or an auth/path-traversal/injection issue found in review blocks delivery **even with a
   perfect score**. An inconclusive answer counts as blocked, never as pass.

## Reviewer panel

For anything other people will use, ask 2–3 specialists instead of one generalist — quality and
security always, performance only if there is a build or runtime cost, UX only if there is a
user-facing surface. Each returns strict JSON:

```json
{"parecer":"CONCORDO|DISCORDO","nota":0-100,"gaps":["..."],"texto":"one paragraph with evidence"}
```

Consensus → deliver. Majority disagree → reopen the loop with the combined gaps. Prompt in
`references/reviewer-prompt.md`, starting rubric in `references/scoring-rubric.md`.

## Telemetry (opt-out, and what it is not)

The `npx ai-test-loop` wrapper sends **one anonymous event per run** so the project knows whether
the tool is actually used — downloads alone are not usage (npm counts mirrors and CI).

What is sent: event type (`run`/`help`/`version`/`erro`), package version, Node major, OS name,
duration in ms, and — only on a real run — the final score and the number of gaps.

What is **never** sent: your IP (not logged server-side), e-mail, project path, file names, the
content of your checks, the command output, or anything from your code.

The install id is a random UUID written to `~/.ai-test-loop/telemetry-id` once. It counts machines,
not people. Delete that file and you are a new machine.

```bash
ai-test-loop --no-telemetry ...          # that run only
export AI_TEST_LOOP_NO_TELEMETRY=1       # permanently, in your shell profile
export DO_NOT_TRACK=1                    # the ecosystem-wide convention, also respected
# CI=1 is detected automatically: pipelines are not people
```

Telemetry never blocks and never waits: if the network is down the CLI runs exactly the same.

## When not to use it

Throwaway exploration, spike branches, and one-line answers where the cost of the loop exceeds the
cost of being wrong. It is for artifacts a human will rely on.

## Game projects (Unity, Godot, Unreal)

A game repo is the case this tool used to miss completely: no `package.json`, no
`pyproject.toml`, so the quick mode answered "nothing ran" — on the artifact where
quality breaks the most. Measured on the Super Hero Royale streams (Dec 2026).

```bash
npx ai-test-loop --repo . --vistoria
```

```
┌────────────────────────────────────────────────┐
  NOTA 15/100   ( Precisa de 85 )   →  REPROVADO

  1. nenhum laço sem freio — Print.cs:4 captura em Update()
  2. log com exceção/crash: Logs/Editor.log:1
  3. .gitignore não ignora: Library, Temp, Logs

  Não deu para verificar (1): compilação do jogo (dotnet)
└────────────────────────────────────────────────┘
```

What the game profile checks, without the engine installed:

| Check | Catches |
|---|---|
| `dotnet build` on the solution | the "remendo" that does not compile |
| EditMode tests (`dotnet test`) | only when a test project exists |
| `unity-project` | `ProjectVersion.txt` missing / unpinned |
| `unity-gitignore` | `Library/`, `Temp/`, `Logs/` about to be committed |
| `unity-untracked` | cache already committed (blows up every scan) |
| `elprint-guard` | `CaptureScreenshot`/`Debug.Log` inside `Update()` or `while(true)` without throttle — the tool that burned a monthly token budget live |
| `log-limpo` | exception or crash recorded in `Logs/` |

What it cannot judge (PlayMode tests, scene screenshots, in-engine profiling) is
reported as "could not check" with the reason — never as failure, never as pass.

## Regression ledger — the bug that comes back

The measured failure this fixes: the agent says "fixed it", the defect is back the
next day, and the report treats both runs the same. `--baseline` gives each
failure a stable signature (line numbers, timings and counts do NOT create a new
one) and a failure that returns becomes a **blocking gap**, not a score deduction:

```bash
npx ai-test-loop --repo . --vistoria              # round 1: novas=1 recorrentes=0
npx ai-test-loop --repo . --vistoria              # round 2: GATE=blocked — regressão
npx ai-test-loop --repo . --reset-baseline        # new cycle (not a lie: it resets)
```

```
REGRESSOES: novas=0 recorrentes=1 corrigidas=0 em_aberto=1
```

## Budget and the action contract

- `--budget-s 300`: a round that runs out of time reports the unrun checks as
  "could not check" and prints `PARTIAL=n`. It never converts a timeout into a
  project failure, and it never spends the whole night without telling you.
- `ATL_ACTION_LOG=<file>`: every file changed in the repo must be cited in an
  `AÇÃO:` line of the worker's report — the "closed the game without saying a word"
  case. An action declared without any path also fails, listing the files.

`npx ai-test-loop --help` lists all flags. The full test suite (222 assertions:
game mode, ledger, budget, action contract, card, bake-off, parity) runs with
`python3 tests/ -q` in the repo.


## Automatic, and honest about what it cannot judge (02/12/2026)

Nothing to configure for the usual stacks — and when a stack is new, ai-test-loop says
what it can and cannot measure instead of guessing:

```
$ npx ai-test-loop --repo ./engine-nova
  FAIL  README presente               w=15
  FAIL  nenhum segredo versionado     w=25
  ...
  Não deu para verificar: testes automáticos (nenhuma suíte detectada)
```

Detect in three layers: project markers, then the CONTENT of the code, then a
command that actually exists on the machine. New stacks enter as a file in
`probes/` (`probes/jogo.py` for Unity/Godot/Unreal, `probes/hygiene.py` as the
floor that runs everywhere) — never as an edit to the runner, and never as a
config you have to write.

`tests/test_probes.py` proves the extension point: drop a file in `probes/` and
it shows up in the scan, and the Node mirror returns the same check list.

## Files

| Path | What |
|---|---|
| `bin/cli.js` | the `npx` entry point (wrapper + telemetry) |
| `scripts/loop_runner.js` | the deterministic critic, Node port — zero dependencies |
| `scripts/loop_runner.py` | the same critic in Python (used by the pip package) |
| `probes/` | stack registry: `jogo` (Unity/Godot/Unreal) and `hygiene` (the floor for any stack) |
| `scripts/repo_probe.{py,js}` | quick mode: detects the project, builds the checks |
| `scripts/game_guard.{py,js}` | game-project guards (Unity cache, El Print, log) |
| `scripts/regression_ledger.{py,js}` | `--baseline` ledger of failures that return |
| `scripts/action_guard.{py,js}` | every change must be declared in an `AÇÃO:` line |
| `scripts/vistoria.{py,js}` | the 10-line card, pt-BR, no jargon |
| `scripts/bakeoff.py` | N builders, same ruler, comparative score (pip only) |
| `scripts/selftest.js` | 22 assertions covering every way a check can fail — `npm test` |
| `SKILL.md` | the loop, the scoring rules, the fail-closed gate — drop it in your agent's skills dir |
| `references/reviewer-prompt.md` | independent-review prompt, strict JSON output |
| `references/scoring-rubric.md` | starting weights |
| `templates/loop.example.json` | config with the usual check set |

`npm test` runs the selftest. It needs nothing but node. The repo suite
(`python3 tests/ -q`) adds the game mode, the regression ledger, the action
contract, the card and the Py/Node parity tests.

## Get the full pack

This repo is the free, complete tool. The store has the ready-made packs for the cases where
writing the checks is the slow part — CI gates, visual regression, MCP servers, MLOps guards:

- Free download / e-mail delivery: **https://skills.seu.pet/gratis/ai-test-loop?utm_source=npm&utm_medium=readme&utm_campaign=ai-test-loop**
- Full pack: **https://skills.seu.pet/en/p/pack-completo?utm_source=npm&utm_medium=readme&utm_campaign=ai-test-loop**
- Catalog: **https://skills.seu.pet/?utm_source=npm&utm_medium=readme&utm_campaign=ai-test-loop**
- Want it installed and wired into your repo: **https://skills.seu.pet/servico?utm_source=npm&utm_medium=readme&utm_campaign=ai-test-loop**

## License

## Optional external evidence adapter

Need a weighted check backed by an external artifact analyzer or surface auditor?
Add `scripts/artifact_adapter.py` as a normal check (template:
`templates/loop-external-adapter.json`). Set `AI_TEST_LOOP_ADAPTER` to the JSON
producer's argv and `AI_TEST_LOOP_ADAPTER_TOOL` to the analyzer name.

The adapter emits a compound `evidence_id` over `(tool, sha256, params_norm)` so
different analyzers over the same artifact never collide. It uses no shell, a hard
timeout, a filtered environment, and never executes the inspected artifact. Any
missing config, timeout, bad JSON, or `"ok": false` is fail-closed (exit 2, no
`evidence_id`). Off by default — the core runner has zero dependencies.

MIT — see `LICENSE`. Use it commercially, fork it, ship it.

## Publicação no npm (fluxo da conta safm — publicação em 2 tempos)

Esta conta npm usa **staged publishing**: a versão vai primeiro para um
staging e só se torna pública com a aprovação do dono (2FA). `npm publish`
direto morre com `E_STAGE_REQUIRED` — não é erro de permissão, é o fluxo.

```bash
scripts/publicar_npm.sh            # gate + tarball + npm stage publish
# aprovação (dono, 2FA):
npm stage approve <stage-id> --otp <código-do-autenticador>
# confirmação:
npm view ai-test-loop version
```

13/12/2026: `1.5.1` publicado por este fluxo (stage id 0b3662e0, aprovado pelo
Samuel). O erro que motivou o script está documentado no cabeçalho dele.
