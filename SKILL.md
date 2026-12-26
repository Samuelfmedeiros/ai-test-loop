---
name: ai-test-loop
description: "Use before declaring any work done or shipped, when the agent must verify its own output, when a deliverable needs a score before release, when the builder keeps approving its own work, or when repeated review rounds never converge. Runs an independent critic that scores the artifact 0-100 with real checks, loops until the threshold, and blocks delivery on a fail-closed security gate."
---

# AI Test Loop — never ship unverified work

The builder is not allowed to grade its own homework. This skill turns "looks done" into
"verified, scored, and independently reviewed" — the loop either reaches the threshold with
evidence, or it reports exactly which gaps remain.

Use it whenever an agent produced something a human will rely on: code, UI, a pipeline, a
document, a data migration. Not for throwaway exploration.

## The four roles (never merge them)

| Role | Who | Job |
|---|---|---|
| Orchestrator | the agent running the task | picks checks, runs rounds, fixes infrastructure, owns the report |
| Builder | the agent/model that wrote the artifact | fixes gaps, one class of gap per pass |
| Critic | a **script you write** (`loop_runner.py` + your checks) | runs real commands, returns a 0-100 score and a gap list |
| Reviewer | a **separate** agent/model context | audits critic + builder, votes, can reopen the loop |

Rule zero: builder ≠ critic ≠ reviewer. If the same context does all three, the loop is theatre.
Run steps 1-3 below in the working session, then drive the script for the machine part.

## The loop

0. **Spec first (urdume — optional, private companion).** When using the separate urdume tool, capture a validated brief (objective/problem/result/scope/acceptance criteria), then generate/merge config+claims additively (`brief_validar.py` → `config_gerar.py`, dated `.bak`, idempotent). ai-test-loop itself works standalone from `loop.json`; human criteria stay as human verdicts (never faked as claims).
1. **Declare the checks before writing code.** For each check: name, command, weight, and what
   "pass" means. Weights must sum to 100.
2. **Run the critic** — `python "${CLAUDE_SKILL_DIR}/scripts/loop_runner.py" --config loop.json --round N`.
   `${CLAUDE_SKILL_DIR}` is the directory holding this `SKILL.md`, so the path works from the
   project root, a subdirectory, or anywhere else the session happens to be. A bare
   `python scripts/loop_runner.py` only resolves when the shell is inside the skill folder —
   it fails with `No such file or directory` from the project, which is the normal cwd.
   Outside Claude Code, substitute the skill's absolute path or use `npx ai-test-loop`.
   It executes
   every command for real, records raw output as evidence, and prints `SCORE=<0-100>` and
   `GAPS=[...]`. It never asks a model whether the work is good; it measures.
3. **Score, compare, decide.** `SCORE >= threshold` → go to the reviewer. Otherwise pick the
   **single largest** gap, fix it, and re-run. Cap the rounds (8 is plenty); if it never
   converges, the check set is wrong, not the code.
4. **Independent review** before delivery — same artifact, fresh context, no justification from
   the builder: `references/reviewer-prompt.md`. The reviewer returns strict JSON.
5. **Security gate, fail-closed.** Any secret in the diff/history, any high-severity SAST finding,
   any auth/path-traversal/injection issue found by review blocks delivery even with perfect
   tests. Treat an inconclusive answer as blocked, never as pass.
6. **Report** with the score, the evidence, the reviewer verdict, and what was *not* verifiable.

## Scoring

Weights are yours to set; start from `references/scoring-rubric.md`. Non-negotiables:

- Every point must be earned by a command that actually ran. No points for "read the code".
- Evidence is captured, not summarised: keep the raw output next to the score.
- If a check cannot run (no environment, no device, dependency missing), it scores 0 and the
  report says `NOT VERIFIABLE: <reason>` — never silently skipped, never counted as passing.

## Reviewer panel (for anything that will be used by others)

Ask 2-3 specialists instead of one generalist, each returning strict JSON:
`{"parecer":"CONCORDO|DISCORDO","nota":0-100,"gaps":["..."],"texto":"one paragraph with evidence"}`.

- Profiles by nature of the work: quality (always), security (always), performance (only if the
  artifact has a build or a runtime cost), UX (only if there is a user-facing surface).
- **Consensus** → deliver. **Majority disagree** → reopen the loop with the combined gaps.
  **Security disagrees or is inconclusive** → block. **Tie 1-1** → a third specialist decides.
- Do not send an empty `gaps` array as a formality: a reviewer that finds nothing must still cite
  the evidence it inspected.

## Pitfalls (each one measured in production)

- **Template echo.** A model asked to answer with an enum often echoes the enum back
  (`"CONCORDO|DISCORDO"`). Reject any value that matches the literal template, treat it as
  inconclusive, retry once, then fail closed. A parser that accepts the echo reopens the loop
  forever with a false gap.
- **Piping hides the exit code.** `pytest | tail` returns the exit code of `tail` (0) — the critic
  scores 100 with a failing test hidden in the output. Use `set -o pipefail` (or read exit codes
  without a pipe) inside every check.
- **A timeout shorter than the check is a silent zero.** When the critic is killed by its own
  timeout, the orchestrator sees a score of 0 with an empty gap list and loops with nothing to fix.
  Set the timeout above the real duration and always keep the critic's raw log.
- **A short-circuiting "pass" is not a pass.** A server that responds 200 may be the wrong
  server: on a port collision the check tests a different app and "fails" for the wrong reason.
  Assert identity, not reachability (title, version, a known payload).
- **Stale baselines.** A visual or snapshot baseline regenerated "to make it green" erases the
  regression. Regenerating is allowed only when the change was intended — and it must be stated
  in the report, with the diff before and after.
- **Cold start.** First call to a cold service can take seconds; re-test before declaring a
  timeout, and record that you retested.
- **Fixing many gap classes at once.** One worker per gap class keeps the next verdict readable.
  Batch everything and you cannot tell which change moved the score.

## Output format

```
ROUND: <n>   SCORE: <0-100>   THRESHOLD: <t>   GATE: <fail-closed | passed>
CHECKS: <name> PASS|FAIL <weight> — <one line of real evidence>
GAPS: <sorted by weight, biggest first>
REVIEWER: <CONCORDO|DISCORDO> <nota> — <evidence cited> | panel: q=… s=… p=… u=…
SECURITY: <clean | BLOCKED: <finding>> | INCONCLUSIVE → blocked
NOT VERIFIABLE: <check — reason>
NEXT: <single next action>
```

## Scope and network access

Runs only the commands you put in the config, on your machine. No network calls of its own, no
telemetry, no uploads; the security step greps the repo locally. It never deploys and never
merges: delivery decisions stay with the human owner.


## Automatic again — no config, and it says so when it can't (02/12/2026)

The measured complaint: "stop making me configure". Three layers replace the
hand-written `loop.json`:

1. **Markers** — `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`,
   `Assets/`+`ProjectSettings`, `project.godot`, `*.uproject`, `*.sln`.
2. **Content** — when the marker is missing, the CODE still names the stack
   (`using UnityEngine;`, `MonoBehaviour`, `project.godot`, `def test_`,
   `describe(`, `func Test`). A half-versioned Unity project is still Unity.
3. **A command that actually works** — a candidate check only enters when the
   tool exists on the machine AND the project has the file. Missing tool is
   "could not check", never FAIL.

Future stacks enter as a FILE in `probes/`, not as an edit to the runner:

```
probes/
  jogo.py / jogo.js        Unity/Godot/Unreal, mirrored in Node
  hygiene.py / hygiene.js  the honest floor for ANY stack
```

`hygiene` is the one that runs everywhere: a repo of an unknown engine used to
get "no automatic test found" + exit 2. It now gets six real checks (README,
license, no committed secret, no `.env`, no personal path, `.gitignore`) and a
partial score with the reason — never a fake green, never "nothing ran".

When configuration really IS needed, ai-test-loop never blocks waiting for it: it runs
with what it has, reports partial, and tells you the exact command — on the
vistoria card, as a ready template in `~/.cache/ai-test-loop/<projeto>/loop.json`
(never inside your repo), and as a ledger entry the autonomous engine picks up.
The one exception is the RULER (`threshold`, `blocking_gaps`, `strict_tests`,
weights): lowering it silently would be the fake green this tool exists to hunt,
so it proposes with `--approve` and states the measured reason.

Acceptance proof of this section: `python3 tests/test_probes.py` — a new probe
file appears in the scan by itself, a web project gets no game guard, and the
Node mirror returns the same check list as the Python one.

## Files

- `scripts/loop_runner.py` — the critic: runs weighed checks, scores 0-100, prints gaps, keeps state.
- `probes/` — stack registry (`jogo`, `hygiene`), mirrored in Node; a new stack is a new file.
- `templates/loop.example.json` — a ready-to-edit config; copy it next to the project and adjust.
- `references/scoring-rubric.md` — starting weights per artifact type.
- `references/reviewer-prompt.md` — the strict-JSON reviewer prompt plus the anti-echo parser rules.

## Game projects (Unity/C#) — the case quick mode used to miss (02/12/2026)

Measured against the Super Hero Royale streams: a Unity repo has no
`package.json` and no `pyproject.toml`, so quick mode answered "nothing ran" — the
artifact where quality breaks the most was the one the tool could not see.

Now, from the repo root, with no config:

```bash
npx ai-test-loop --repo . --vistoria
```

Checks that do NOT need the engine installed (all deterministic, mirrored in Node
with a parity test):

- `dotnet build` on the solution — the remendo that does not compile;
- EditMode tests when the project declares one (`dotnet test`);
- `unity-project` — `ProjectVersion.txt` exists and pins the editor;
- `unity-gitignore` — `Library/`, `Temp/`, `Logs/`, `obj/` covered;
- `unity-untracked` — no cache file committed;
- `elprint-guard` — `CaptureScreenshot`/`Debug.Log` inside `Update()` or
  `while (true)` without throttle. This is the guard for the tool that printed
  screenshots in a loop and burned a monthly token budget live;
- `log-limpo` — no exception/crash recorded in `Logs/`.

Unjudgeable (PlayMode, scene screenshot, in-engine profiling) is reported as "não
deu para checar" with the reason — never failure, never pass. Missing `dotnet`
moves the compile check to that list too; the score comes out partial.

## Regression ledger — the bug that comes back (`--baseline`)

The failure measured on those streams: "fixed it" on day 1, same defect on day 2,
and both runs weighed the same. `--baseline` gives each failure a stable signature
(line number, timing and counts do NOT create a new one) and a failure that RETURNS
becomes a **blocking gap** — a veto, not a deduction.

```
REGRESSOES: novas=0 recorrentes=1 corrigidas=0 em_aberto=1
GATE=blocked — regressão: <check>: <why>
```

`--reset-baseline` starts a new cycle. A failure that disappears is recorded as
corrected and the gate is released.

## Budget and the action contract

- `--budget-s N`: the round that runs out of time reports the unrun checks as
  "não deu para checar" and prints `PARTIAL=n`. A timeout never becomes a project
  failure — and never spends the night silently.
- `ATL_ACTION_LOG=<file>`: every changed file must be cited in an `AÇÃO:` line of
  the worker report ("closed the game without saying a word" is now a FAIL that
  names the file).
- `--vistoria`: the verdict in ≤10 lines, pt-BR, no jargon — the card is what a
  non-programmer reads.
- `python3 scripts/bakeoff.py --repo . --builder "<cmd>" ...` (pip): N builders,
  same checks, comparative scoreboard. Requires a clean tree (restores between
  builders); Node prints the honest "not available here" instead of faking it.

Acceptance proof of this whole section, runnable: `python3 tests/test_aceite_jogo.py`
seeds 3 defects in a Unity fixture and demands a score < 100, all 3 gaps named,
the gate blocked, the card free of jargon, and both runners printing the same number.

## Optional external evidence adapter

The core runner stays dumb and dependency-free. When a project needs a check backed
by an external artifact analyzer or surface auditor, add the opt-in adapter as a
normal weighted check (see `templates/loop-external-adapter.json`):

```
AI_TEST_LOOP_ADAPTER="<argv of a JSON producer>" AI_TEST_LOOP_ADAPTER_TOOL=<analyzer> \
  python3 scripts/artifact_adapter.py --json
```

`evidence_id` is a compound hash over `(tool, sha256, params_norm)`, so two
different analyzers over the same artifact never share an identity. The provider
runs without a shell, under a hard timeout, with a filtered environment, and is
never allowed to execute the inspected artifact. Missing configuration, missing
provider, timeout, invalid JSON, or `"ok": false` are **fail-closed**: exit 2,
`ok: false`, and NO `evidence_id`.

Proof: `python3 -m pytest tests/test_artifact_adapter.py -q`.
