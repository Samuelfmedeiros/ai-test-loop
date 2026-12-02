"use strict";
/**
 * Modo rápido do runner em Node: cole a pasta (ou a URL) do projeto e o teste se
 * monta sozinho. Espelho do `repo_probe.py` — mesma lógica e mesmas regras, porque
 * `npx ai-test-loop` é o caminho de quem NÃO tem Python instalado (medido 11/11/2026:
 * a versão anterior morria com `spawnSync python3 ENOENT`).
 *
 * Duas regras que valem mais que a conveniência:
 *  1. Nunca inventar teste. Só entra checagem cuja ferramenta existe de fato; ferramenta
 *     ausente NÃO vira FAIL (o projeto não falhou, a máquina é que não tem).
 *  2. Nunca escrever dentro do projeto do usuário. Config, estado e relatório vão para
 *     ~/.cache/ai-test-loop/<hash>/.
 */
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const crypto = require("node:crypto");
const { spawnSync } = require("node:child_process");

const SENSITIVE = [".env", ".env.local", ".env.production", "id_rsa", "credentials.json",
  "secrets.yml", "secrets.yaml"];

// Conservadores de propósito: falso positivo aqui assusta sem motivo.
const SECRET_PATTERNS = [
  ["chave da OpenAI/Anthropic", /\b(?:sk-[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9\-_]{20,})/],
  ["chave da AWS", /\bAKIA[0-9A-Z]{16}\b/],
  ["token do GitHub", /\bgh[pousr]_[A-Za-z0-9]{20,}/],
  ["chave privada", /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/],
  ["senha escrita na mão", /\b(?:password|passwd|senha)\s*[:=]\s*["'][^"'\s]{8,}["']/i],
];

const SKIP_DIRS = new Set([".git", "node_modules", "venv", ".venv", "__pycache__", "dist",
  "build", ".next", "target", ".mypy_cache", ".pytest_cache", "coverage", ".tox",
  "site-packages", ".ruff_cache", "vendor"]);

const CODE_EXT = new Set([".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".rb", ".php",
  ".java", ".cs", ".sh", ".yml", ".yaml", ".json", ".toml", ".env", ".md", ".cfg", ".ini"]);

function cacheDir(seed) {
  const h = crypto.createHash("sha256").update(seed).digest("hex").slice(0, 12);
  const base = process.env.AI_TEST_LOOP_CACHE || path.join(os.homedir(), ".cache", "ai-test-loop", h);
  fs.mkdirSync(base, { recursive: true });
  return base;
}

function walk(root, limitBytes = 400000) {
  const out = [];
  const stack = [root];
  while (stack.length) {
    const dir = stack.pop();
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch (_) {
      continue;
    }
    for (const ent of entries) {
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) {
        if (!SKIP_DIRS.has(ent.name) && !ent.name.startsWith(".venv")) stack.push(full);
        continue;
      }
      const ext = path.extname(ent.name).toLowerCase();
      if (ext && !CODE_EXT.has(ext)) continue;
      try {
        if (fs.statSync(full).size > limitBytes) continue;
        out.push([path.relative(root, full), fs.readFileSync(full, "utf8")]);
      } catch (_) {
        /* arquivo ilegível não interrompe a varredura */
      }
    }
  }
  return out;
}

function has(root, ...names) {
  return names.some((n) => fs.existsSync(path.join(root, n)));
}

function gitTracked(root) {
  if (!fs.existsSync(path.join(root, ".git"))) return null;
  const r = spawnSync("git", ["-C", root, "ls-files"], { encoding: "utf8", timeout: 20000 });
  if (r.status !== 0) return null;
  return new Set(r.stdout.split("\n").map((s) => s.trim()).filter(Boolean));
}

function which(bin) {
  const r = spawnSync(process.platform === "win32" ? "where" : "which", [bin],
    { encoding: "utf8" });
  return r.status === 0;
}

// Qual comando roda pytest NESTA maquina? Medido 24/11/2026: o CLI chamava
// `python3 -m pytest` e, num ambiente onde o python3 do PATH nao tem pytest mas o
// binario `pytest` do PATH tem, saia com "nao deu para julgar" (RC 2) mesmo com
// testes prontos para rodar. Nao inventa checagem: so acha quem consegue executar.
function pytestCmd() {
  const base = "python3 -m pytest -q";
  const probe = spawnSync("python3", ["-c", "import pytest"], { encoding: "utf8" });
  if (probe.status === 0) return base;
  if (which("pytest")) return "pytest -q";
  return base;
}

function detect(root) {
  const info = { langs: [], pkg: null, scripts: {}, testDir: false };
  if (has(root, "package.json")) {
    info.langs.push("node");
    info.pkg = "npm";
    try {
      const pj = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
      info.scripts = pj.scripts || {};
    } catch (_) { /* package.json inválido não derruba a detecção */ }
    if (has(root, "pnpm-lock.yaml")) info.pkg = "pnpm";
    else if (has(root, "yarn.lock")) info.pkg = "yarn";
  }
  if (has(root, "pyproject.toml", "setup.py", "requirements.txt", "setup.cfg")) info.langs.push("python");
  // Fallback medido 24/11/2026: projeto Python SEM manifest (script solto, kata, aula)
  // com test_*.py recebia "Nenhum teste automático encontrado" e saía com 2 — o usuário
  // roda 5 vezes, vê zero valor e não volta. Arquivo de teste é o próprio manifest.
  if (!info.langs.includes("python") && temTestePy(root)) info.langs.push("python");
  if (has(root, "go.mod")) info.langs.push("go");
  if (has(root, "Cargo.toml")) info.langs.push("rust");
  // Projeto de JOGO (espelho de detecta_jogo no .py): antes um Unity caía como
  // "sem teste detectável" e o usuário tomava "nada chegou a rodar".
  const jogo = detectaJogo(root);
  if (jogo.engine) {
    info.game = jogo;
    info.projectType = `jogo-${jogo.engine}`;
    if (jogo.engine !== "unity") info.langs.push(jogo.engine);
    if (jogo.temSln || jogo.temCsproj) info.langs.push("dotnet");
  }
  info.testDir = ["tests", "test", "__tests__", "spec"].some((d) => fs.existsSync(path.join(root, d)));
  return info;
}

function temTestePy(root) {
  for (const [rel] of walk(root)) {
    const b = path.basename(rel);
    if (b.startsWith("test_") || b.endsWith("_test.py") || b === "conftest.py") return true;
  }
  return false;
}

// Node moderno testa com o runner embutido (`node --test`) e arquivos *.test.js,
// sem nenhuma dependência e sem `scripts.test` no package.json. Medido 17/11/2026:
// um projeto assim recebia "Nenhum teste automático encontrado" e saía com 2 —
// falso negativo que afasta justamente quem já segue o padrão do Node.
// Só js/mjs/cjs: `.ts` exige loader extra e inventar checagem que não roda é pior
// que não detectar (o contrato do probe é nunca inventar teste).
const NODE_TEST_FILE = /(?:^|[\\/])[^\\/]+\.(?:test|spec)\.(?:js|mjs|cjs)$/;

function temTesteNode(root) {
  for (const [rel] of walk(root)) {
    if (NODE_TEST_FILE.test(rel)) return true;
  }
  return false;
}

function checks(root, info) {
  const list = [];
  const faltando = [];
  const langs = new Set(info.langs);
  checksJogo(root, info, list, faltando);
  checkAcao(root, list);

  if (langs.has("python") && temTestePy(root)) {
    list.push({ name: "testes automáticos (Python)", cmd: pytestCmd(),
      weight: 40, timeout_s: 600, cwd: root });
  }
  if (langs.has("node") && info.scripts.test) {
    const pm = info.pkg || "npm";
    list.push({ name: `testes automáticos (${pm})`,
      cmd: pm === "npm" ? "npm test --silent" : `${pm} test`,
      weight: 40, timeout_s: 600, cwd: root });
  } else if (langs.has("node") && temTesteNode(root)) {
    // Sem `scripts.test` mas com *.test.js: o runner embutido do Node resolve, sem
    // precisar instalar nada. É o caminho de quem usa node:test (zero dependências).
    list.push({ name: "testes automáticos (node --test)", cmd: "node --test",
      weight: 40, timeout_s: 600, cwd: root });
  }
  if (langs.has("go") && which("go")) {
    list.push({ name: "testes automáticos (Go)", cmd: "go test ./...",
      weight: 40, timeout_s: 600, cwd: root });
  }
  if (langs.has("rust") && which("cargo")) {
    list.push({ name: "testes automáticos (Rust)", cmd: "cargo test --quiet",
      weight: 40, timeout_s: 900, cwd: root });
  }

  if (langs.has("node") && info.scripts.build) {
    const pm = info.pkg || "npm";
    list.push({ name: "montagem do projeto", cmd: `${pm} run build`,
      weight: 25, timeout_s: 900, cwd: root });
  }

  if (langs.has("python")) {
    if (which("ruff")) {
      list.push({ name: "padrão do código", cmd: "ruff check .",
        weight: 10, timeout_s: 180, cwd: root, required: false });
    } else {
      faltando.push({ nome: "padrão do código", motivo: "ruff não está instalado (pip install ruff)" });
    }
  }
  if (langs.has("node") && info.scripts.lint) {
    const pm = info.pkg || "npm";
    list.push({ name: "padrão do código", cmd: `${pm} run lint`,
      weight: 10, timeout_s: 300, cwd: root, required: false });
  }
  return [list, faltando];
}

// ---------------------------------------------------------------- projeto de jogo
// Espelho fiel de `detecta_jogo` / `_checks_jogo` do repo_probe.py. Os dois têm de
// devolver a MESMA lista de checks para o mesmo projeto: veredito diferente entre
// npm e pip seria o pior defeito do modo rápido. Paridade cobrada em
// tests/test_game_paridade.py, que roda os dois no mesmo fixture.
const CACHE_DIRS_JS = ["Library", "Temp", "Logs", "Obj", "obj", "Build", "Builds"];

function globNivel(root, ext, limite = 2) {
  const achados = [];
  function andar(dir, prof) {
    if (prof >= limite) return;
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const e of nomes) {
      if (e.isDirectory()) {
        if (e.name.startsWith(".") || e.name === "node_modules") continue;
        andar(path.join(dir, e.name), prof + 1);
      } else if (e.name.toLowerCase().endsWith(ext)) {
        achados.push(path.relative(root, path.join(dir, e.name)));
      }
    }
  }
  andar(root, 0);
  return achados;
}

function detectaJogo(root) {
  const info = { engine: "", temSln: false, temCsproj: false, temCs: false };
  const sln = globNivel(root, ".sln");
  const csproj = globNivel(root, ".csproj");
  info.temSln = sln.length > 0;
  info.temCsproj = csproj.length > 0;

  const assets = fs.existsSync(path.join(root, "Assets"));
  const projectSettings = fs.existsSync(path.join(root, "ProjectSettings"));
  const packages = fs.existsSync(path.join(root, "Packages", "manifest.json"));

  if ((projectSettings && assets) || packages
      || fs.existsSync(path.join(root, "ProjectSettings", "ProjectVersion.txt"))) {
    info.engine = "unity";
  } else if (fs.existsSync(path.join(root, "project.godot"))) {
    info.engine = "godot";
  } else if (globNivel(root, ".uproject").length) {
    info.engine = "unreal";
  } else if (info.temSln || info.temCsproj) {
    info.engine = "dotnet";
  }

  if (["unity", "godot", "dotnet"].includes(info.engine) || assets) {
    const skip = new Set([".git", "node_modules", "__pycache__", ...CACHE_DIRS_JS]);
    let achou = false;
    function andaCs(dir, prof) {
      if (achou || prof > 5) return;
      let nomes;
      try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
      for (const e of nomes) {
        if (e.isDirectory()) { if (!skip.has(e.name)) andaCs(path.join(dir, e.name), prof + 1); }
        else if (e.name.endsWith(".cs")) { achou = true; return; }
      }
    }
    andaCs(root, 0);
    info.temCs = achou;
  }
  return info;
}

function guardCmd(root, check) {
  const guard = path.join(__dirname, "game_guard.js");
  const raiz = root.includes(" ") ? JSON.stringify(root) : root;
  return `node ${guard} --check ${check} --root ${raiz}`;
}

function projetoTeste(root) {
  for (const rel of globNivel(root, ".csproj", 3)) {
    if (/test/i.test(path.basename(rel))) return rel;
  }
  for (const alvo of ["Assets/Tests/EditMode", "Tests", "tests"]) {
    const achados = globNivel(path.join(root, alvo), ".csproj", 1);
    if (achados.length) return path.relative(root, path.join(root, alvo, achados[0]));
  }
  return null;
}

// Contrato de ação (opt-in via ATL_ACTION_LOG), espelho de _check_acao no .py.
function checkAcao(root, list) {
  if (!process.env.ATL_ACTION_LOG) return;
  if (!fs.existsSync(path.join(root, ".git"))) return;
  const guard = path.join(__dirname, "action_guard.js");
  const log = path.resolve(process.env.ATL_ACTION_LOG);
  list.push({ name: "toda mudança declarada",
    cmd: `node ${guard} --root ${root} --log ${log}`, weight: 15, timeout_s: 120, cwd: root });
}

function temLog(root) {
  try { return fs.readdirSync(path.join(root, 'Logs'), { withFileTypes: true })
    .some((e) => e.isFile() && /\.(log|txt)$/i.test(e.name)); } catch (_) { return false; }
}

function checksJogo(root, info, list, faltando) {
  const jogo = info.game || {};
  const engine = jogo.engine || "";
  if (!["unity", "godot", "dotnet"].includes(engine)) {
    if (engine === "unreal") {
      faltando.push({ nome: "compilação do jogo",
        motivo: "projeto Unreal precisa do Unreal Build Tool (não detectado nesta máquina)" });
    }
    return;
  }
  if (!which("dotnet")) {
    faltando.push({ nome: "compilação do jogo",
      motivo: "dotnet não está instalado (Unity e Godot com C# compilam pelo .NET SDK: dotnet build)" });
  } else if (jogo.temSln) {
    list.push({ name: "compilação do jogo", cmd: "dotnet build -nologo -v q",
      weight: 30, timeout_s: 900, cwd: root });
  } else {
    const primeiro = globNivel(root, ".csproj")[0];
    if (primeiro) {
      list.push({ name: "compilação do jogo",
        cmd: `dotnet build ${primeiro} -nologo -v q`, weight: 30, timeout_s: 900, cwd: root });
    } else {
      faltando.push({ nome: "compilação do jogo",
        motivo: "nenhum .sln ou .csproj para compilar nesta pasta" });
    }
  }

  if (which("dotnet")) {
    const proj = projetoTeste(root);
    if (proj) {
      list.push({ name: "testes de unidade (EditMode)",
        cmd: `dotnet test ${proj} --nologo -v q`, weight: 20, timeout_s: 900, cwd: root });
    } else {
      faltando.push({ nome: "testes de unidade (EditMode)",
        motivo: "o projeto não declara um projeto de teste (Unity Test Framework / Assembly-CSharp-Editor-Tests)" });
    }
  }

  if (engine === "unity") {
    list.push({ name: "projeto Unity completo", cmd: guardCmd(root, "unity-project"),
      weight: 10, timeout_s: 120, cwd: root });
  }
  // Só com log em Logs/: sem log não há o que julgar (espelho do .py).
  if (temLog(root)) {
    list.push({ name: "log sem exceção ou crash", cmd: guardCmd(root, "log-limpo"),
      weight: 15, timeout_s: 120, cwd: root });
  }
  const guardas = [["unity-gitignore", "caches fora do git", 10],
    ["elprint-guard", "nenhum laço sem freio", 20]];
  if (fs.existsSync(path.join(root, ".git"))) {
    guardas.push(["unity-untracked", "nada de cache versionado", 10]);
  }
  for (const [check, rotulo, peso] of guardas) {
    list.push({ name: rotulo, cmd: guardCmd(root, check), weight: peso, timeout_s: 180, cwd: root });
  }
}

function inspect(root) {
  const achados = { segredos: [], caminhos: [], envVersionado: [], readme: false,
    licenca: false, gitignoreEnv: false, arquivos: 0 };

  for (const [rel, texto] of walk(root)) {
    achados.arquivos += 1;
    for (const [rotulo, pat] of SECRET_PATTERNS) {
      const m = texto.match(pat);
      if (m) {
        achados.segredos.push({ arquivo: rel, tipo: rotulo, trecho: m[0].slice(0, 40) });
        break;
      }
    }
    const m2 = texto.match(/(?:\/home\/[a-z0-9_.-]+\/|\/Users\/[A-Za-z0-9_.-]+\/|[A-Z]:\\\\Users\\\\[^\\\\]+)/);
    if (m2) achados.caminhos.push({ arquivo: rel, trecho: m2[0].slice(0, 40) });
  }

  let nomes = [];
  try { nomes = fs.readdirSync(root).map((n) => n.toLowerCase()); } catch (_) { /* raiz ilegível */ }
  achados.readme = nomes.some((n) => n.startsWith("readme"));
  achados.licenca = nomes.some((n) => n.startsWith("license") || n.startsWith("licence") || n.startsWith("copying"));

  const gi = path.join(root, ".gitignore");
  if (fs.existsSync(gi)) {
    try {
      achados.gitignoreEnv = /^\s*(?:\.env|\*\.env|\.env\*)/m.test(fs.readFileSync(gi, "utf8"));
    } catch (_) { /* .gitignore ilegível */ }
  }

  const tracked = gitTracked(root);
  if (tracked) achados.envVersionado = [...tracked].filter((t) => SENSITIVE.includes(path.basename(t))).sort();
  return achados;
}

function nomeProjeto(root, alvo) {
  const pj = path.join(root, "package.json");
  if (fs.existsSync(pj)) {
    try {
      const n = JSON.parse(fs.readFileSync(pj, "utf8")).name;
      if (n) return String(n);
    } catch (_) { /* segue para a próxima fonte */ }
  }
  const pp = path.join(root, "pyproject.toml");
  if (fs.existsSync(pp)) {
    const m = fs.readFileSync(pp, "utf8").match(/^\s*name\s*=\s*["']([^"']+)/m);
    if (m) return m[1];
  }
  if (alvo && /^(?:https?:\/\/|git@)/.test(alvo)) {
    const ultimo = alvo.replace(/\/$/, "").split("/").pop().replace(/\.git$/, "");
    if (ultimo && ultimo !== "repo") return ultimo;
  }
  return path.basename(root.replace(/\/$/, "")) || "projeto";
}

function buildConfig(root, alvo) {
  const info = detect(root);
  const [list, faltando] = checks(root, info);
  const achados = inspect(root);

  // Registro de probes (probes/): espelho do hook no .py. Roda DEPOIS dos checks
  // nativos e NUNCA sobrescreve — hygiene garante piso de nota para stack
  // desconhecida, jogo cobre o que o core não via.
  let probesUsados = [];
  try {
    const probes = require("../probes");
    const cons = probes.rodar(root, { langs: info.langs, achados });
    for (const c of cons.checks) {
      if (!list.some((x) => x.name === c.name)) list.push(c);
    }
    for (const f of cons.faltando) {
      if (!faltando.some((x) => x.nome === f.nome)) faltando.push(f);
    }
    probesUsados = cons.probes;
  } catch (e) {
    process.stderr.write(`[aviso] probes indisponíveis: ${e.name}: ${e.message}\n`);
  }

  // project_type/engine viajam na config: o relatório e o cartão de vistoria usam
  // para dizer "projeto de jogo (Unity)" em vez de fingir que é um app web.
  return [{ name: nomeProjeto(root, alvo), threshold: 85, max_rounds: 1, checks: list,
    modo_rapido: true, project_type: info.projectType || "",
    engine: (info.game || {}).engine || "", probes: probesUsados }, faltando, achados];
}

const DEP_ERROR = /No module named ['"]?(?:\.?)([\w.]+)/;

function reclassify(results) {
  const mantidos = [];
  const faltando = [];
  for (const r of results) {
    if (!r.passed) {
      if (r.exit_code === 126 || r.exit_code === 127) {
        const linha = (r.evidence || "").trim().split("\n")[0] || r.name;
        faltando.push({ nome: r.name,
          motivo: `o comando necessário não está instalado nesta máquina (${linha.slice(0, 70)})` });
        continue;
      }
      const m = (r.evidence || "").match(DEP_ERROR);
      if (m) {
        const mod = m[1].split(".")[0];
        faltando.push({ nome: r.name,
          motivo: `o projeto precisa de '${mod}', que não está instalado neste ambiente (pip install ${mod})` });
        continue;
      }
    }
    mantidos.push(r);
  }
  return [mantidos, faltando];
}

// Espelho do .py: `^PASS ` / `^FAIL ` também prova que rodou (guarda de uma linha).
const RODOU = /\b(\d+)\s+passed\b|\b\d+\s+tests?\s+passed\b|^(?:PASS|FAIL)\s/m;
// `node --test` não diz "N passed": imprime `ℹ pass 3` / `ℹ fail 1` (spec) ou
// `# pass 3` (TAP). Sem esta segunda forma, um projeto com node:test rodava e o
// relatório dizia "nada chegou a rodar". `fail > 0` também prova que rodou — ler
// só `pass` esconderia falha real atrás de "inconclusivo".
const RODOU_NODE = /^\s*(?:ℹ|#)\s*(?:pass|fail)\s+(\d+)\s*$/gm;

function rodouDeVerdade(results) {
  return results.some((r) => {
    const ev = r.evidence || "";
    const m = ev.match(RODOU);
    if (m) {
      // protocolo de uma linha (`PASS x`/`FAIL x`) não tem contagem; o casamento
      // já prova que rodou — espelho do .py, medido 02/12/2026.
      if (/^\s*(PASS|FAIL)\s/.test(m[0])) return true;
      if (Number.parseInt(m[1], 10) > 0) return true;
    }
    for (const mm of ev.matchAll(RODOU_NODE)) {
      if (Number.parseInt(mm[1], 10) > 0) return true;
    }
    return false;
  });
}

function inconclusive(results) {
  if (results.some((r) => r.passed && r.required !== false)) return false;
  return !rodouDeVerdade(results);
}

function humanReport(cfg, faltando, achados, score, gate, results) {
  const L = [];
  const nome = cfg.name;
  L.push("");
  L.push(`  Resultado de ${nome}`);
  L.push("  " + "-".repeat(Math.max(28, nome.length + 14)));

  const ruins = results.filter((r) => !r.passed && r.required !== false);
  const macios = results.filter((r) => !r.passed && r.required === false);
  const substancial = results.some((r) => r.passed && r.required !== false);

  if (!substancial && faltando.length && !ruins.length) {
    L.push("  Não deu para julgar o projeto: nada chegou a rodar.");
    L.push("");
    L.push("  O que falta instalar:");
    for (const f of faltando) L.push(`    - ${f.nome}: ${f.motivo}`);
    L.push("");
    L.push("  Instale o que falta e rode de novo. Isto NÃO é uma nota baixa.");
    L.push("");
    return L.join("\n");
  }

  if (ruins.length) {
    L.push(`  ${ruins.length} coisa(s) para consertar:`);
    for (const r of ruins) {
      const linhas = (r.evidence || "").trim().split("\n");
      const ultimo = linhas.length ? linhas[linhas.length - 1].slice(0, 110) : "";
      L.push(`    - ${r.name}: ${ultimo}`);
    }
  } else if (macios.length) {
    L.push("  Nenhuma falha grave, mas a nota ficou abaixo do corte por causa dos avisos.");
  } else {
    L.push(faltando.length ? "  Nenhuma falha grave, mas nem tudo pôde ser verificado."
      : "  Nenhum problema encontrado.");
  }

  if (macios.length) {
    L.push("");
    L.push("  Avisos (contam menos, mas derrubam a nota):");
    for (const r of macios) {
      const ev = (r.evidence || "").trim().split("\n");
      L.push(`    - ${r.name}` + (ev.length ? `: ${ev[ev.length - 1].slice(0, 90)}` : ""));
    }
  }

  L.push("");
  const parcial = faltando.length ? " (parcial)" : "";
  const veredito = gate
    ? (faltando.length ? "— passou no que deu para checar." : "— passou.")
    : `— precisa de ${cfg.threshold} para passar.`;
  L.push(`  Nota${parcial}: ${Math.round(score)} de 100 ${veredito}`);

  const alertas = [];
  if (achados.segredos && achados.segredos.length) {
    alertas.push(`tem senha escrita à mão em ${[...new Set(achados.segredos.map((a) => a.arquivo))].slice(0, 3).join(", ")}`);
  }
  if (achados.envVersionado && achados.envVersionado.length) {
    alertas.push(`arquivo de senhas pode ser publicado: ${achados.envVersionado.slice(0, 2).join(", ")}`);
  }
  if (alertas.length) L.push(`  Atenção: ${alertas.join("; ")}.`);

  if (faltando.length) {
    L.push("");
    L.push("  Não deu para checar (e por isso não conta como falha):");
    for (const f of faltando) L.push(`    - ${f.nome}: ${f.motivo}`);
  }
  L.push("");
  return L.join("\n");
}

function prepareRepo(target) {
  if (!/^(?:https?:\/\/|git@)/.test(target)) {
    const p = path.resolve(target.replace(/^~/, os.homedir()));
    if (!fs.existsSync(p) || !fs.statSync(p).isDirectory()) {
      process.stderr.write(`ai-test-loop: não achei a pasta ${p}\n`);
      process.exit(2);
    }
    return p;
  }
  if (!which("git")) {
    process.stderr.write("ai-test-loop: para usar URL eu preciso do git instalado\n");
    process.exit(2);
  }
  const dest = path.join(cacheDir(target), "repo");
  fs.rmSync(dest, { recursive: true, force: true });
  process.stderr.write(`baixando ${target} ...\n`);
  const r = spawnSync("git", ["clone", "--depth", "1", "--quiet", target, dest], { encoding: "utf8" });
  if (r.status !== 0) {
    process.stderr.write(`ai-test-loop: não consegui baixar: ${(r.stderr || "").trim().slice(0, 200)}\n`);
    process.exit(2);
  }
  return dest;
}

// Convite discreto ao fim do relatório. Espelha `convite()` do repo_probe.py: o pacote
// tem ~1284 downloads/semana via npm e 28 cliques na loja em 30 dias — quem roda `npx`
// nunca abre o README e por isso nunca descobre a versão paga.
//
// Silêncio obrigatório em CI e quando a pessoa pediu saída limpa (NO_COLOR). Propaganda
// em log de pipeline quebra contrato; uma linha no terminal de quem rodou é aceitável.
const LOJA_URL =
  "https://skills.seu.pet/en/p/ai-test-loop" +
  "?utm_source=cli&utm_medium=rodape&utm_campaign=ai-test-loop";

function convite() {
  for (const v of [
    "ATL_NO_CTA", "NO_COLOR", "CI", "CONTINUOUS_INTEGRATION",
    "BUILD_NUMBER", "GITHUB_ACTIONS", "GITLAB_CI", "JENKINS_URL",
  ]) {
    if (process.env[v]) return "";
  }
  return (
    "  Gostou do que viu? O pack com o gate, o diff visual e o guard de " +
    `treino sai junto: ${LOJA_URL}`
  );
}

module.exports = { buildConfig, cacheDir, prepareRepo, reclassify, inconclusive, humanReport, convite };
