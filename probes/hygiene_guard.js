#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de hygiene_guard.py — MESMOS checks, mesma saída, mesmo veredito.
 *
 * Existe porque o pacote npm não pode depender de Python: quem instala por `npx`
 * roda os guardas em Node. Veredito diferente entre os dois seria o pior defeito
 * do pacote honesto — o piso de nota viria moeda de cara-ou-coroa.
 *
 * Saída: `PASS <detalhe>` (exit 0) ou `FAIL <detalhe>` (exit 1).
 * Uso: node probes/hygiene_guard.js --check <nome> --root <pasta>
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const SENSITIVE = ['.env', '.env.local', '.env.production', 'id_rsa', 'credentials.json',
  'secrets.yml', 'secrets.yaml'];

const SECRET_PATTERNS = [
  ['chave OpenAI/Anthropic', /\b(?:sk-[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9\-_]{20,})/],
  ['chave AWS', /\bAKIA[0-9A-Z]{16}\b/],
  ['token GitHub', /\bgh[pousr]_[A-Za-z0-9]{20,}/],
  ['chave privada', /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/],
  // JS não aceita flag inline `(?i)`: o `i` vai na fronteira do literal.
  // Medido 02/12/2026: com `(?i)` o guarda morria com SyntaxError e o runner
  // mostrava "Node.js v26" como evidência — falha barulhenta, não verde falso.
  ['senha escrita à mão', /\b(?:password|passwd|senha)\s*[:=]\s*["'][^"'\s]{8,}["']/i],
];

const CODE_EXT = new Set(['.py', '.js', '.jsx', '.ts', '.tsx', '.go', '.rs', '.rb', '.php',
  '.java', '.cs', '.sh', '.yml', '.yaml', '.json', '.toml', '.env', '.md', '.cfg', '.ini']);

const SKIP_DIRS = new Set(['.git', 'node_modules', 'venv', '.venv', '__pycache__', 'dist',
  'build', '.next', 'target', '.mypy_cache', '.pytest_cache', 'coverage', '.tox',
  'site-packages', '.ruff_cache', 'vendor', 'Library', 'Temp', 'Logs']);

const GITIGNORE_MINIMO = ['.env', '__pycache__', 'node_modules', 'dist', 'build', '.venv'];

function* walk(root) {
  function* anda(dir) {
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const e of nomes) {
      if (e.isDirectory()) { if (!SKIP_DIRS.has(e.name)) yield* anda(path.join(dir, e.name)); continue; }
      const ext = path.extname(e.name).toLowerCase();
      if (ext && !CODE_EXT.has(ext)) continue;
      const full = path.join(dir, e.name);
      try {
        if (fs.statSync(full).size > 400000) continue;
        yield [path.relative(root, full), fs.readFileSync(full, 'utf8')];
      } catch (_) { /* ilegível não derruba a varredura */ }
    }
  }
  yield* anda(root);
}

function gitTracked(root) {
  if (!fs.existsSync(path.join(root, '.git'))) return null;
  try {
    return new Set(execFileSync('git', ['-C', root, 'ls-files'], { encoding: 'utf8', timeout: 60000 })
      .split('\n').filter((l) => l.trim()));
  } catch (_) { return null; }
}

function checkReadme(root) {
  const nomes = (() => { try { return fs.readdirSync(root); } catch (_) { return []; } })();
  return nomes.some((n) => n.toLowerCase().startsWith('readme'))
    ? [true, 'README encontrado'] : [false, 'sem README — ninguém sabe o que rodar aqui'];
}

function checkLicenca(root) {
  const nomes = (() => { try { return fs.readdirSync(root); } catch (_) { return []; } })();
  return nomes.some((n) => /^(license|licence|copying)/i.test(n))
    ? [true, 'licença declarada'] : [false, 'sem licença — uso externo fica indefinido'];
}

// 11/12/2026 (medido no skills-shop): o copy do produto citava
// `senha='your-password'` num cmd de exemplo e o guard marcava como segredo.
// Scanners de segredo de verdade tratam placeholder como não-segredo — o
// valor precisa parecer REAL para valer achado. Lista curta e explícita:
// falso-negativo desses termos é aceitável; falso-positivo pune repo limpo.
const PLACEHOLDER_VALOR = /(?:your|sua|my|minha)[- _]?(?:password|passwd|senha)|changeme|change-me|example[- _]?(?:password|token)|placeholder|xxxxx|<senha>|<token>/i;

function checkSegredo(root) {
  const achados = [];
  for (const [rel, texto] of walk(root)) {
    for (const [rotulo, re] of SECRET_PATTERNS) {
      const m = texto.match(re);
      if (!m) continue;
      const valor = m[0].slice(m[0].search(/["']/) + 1).replace(/["']$/, '');
      if (PLACEHOLDER_VALOR.test(valor)) continue; // exemplo, não segredo
      achados.push(`${rel} (${rotulo})`);
      break;
    }
  }
  return achados.length
    ? [false, 'segredo versionado: ' + achados.slice(0, 3).join('; ')]
    : [true, 'nenhum segredo óbvio versionado'];
}

function checkEnvVersionado(root) {
  const tracked = gitTracked(root);
  if (tracked === null) return [false, 'não é repo git'];
  const sujos = [...tracked].filter((t) => SENSITIVE.includes(path.basename(t)));
  return sujos.length
    ? [false, 'arquivo de segredo versionado: ' + sujos.slice(0, 3).join(', ')]
    : [true, 'nenhum arquivo de segredo versionado'];
}

function checkCaminho(root) {
  const pat = /(?:\/home\/[a-z0-9_.-]+\/|\/Users\/[A-Za-z0-9_.-]+\/|[A-Z]:\\Users\\[^\\]+)/;
  const achados = [];
  const tracked = gitTracked(root);
  // 09/12/2026: varreria o DISCO (walk) e acusava arquivo de RUNTIME
  // (.loop-ai-test-loop.state.json / .loop-handoff.json) que nunca vai para o
  // repo — falso positivo que derrubava o probe de higiene. O que importa é o
  // que é versionado: mesma autoridade do checkEnvVersionado.
  const alvos = tracked === null ? walk(root) : tracked;
  for (const [rel, texto] of alvos) if (pat.test(texto)) achados.push(rel);
  return achados.length
    ? [false, 'caminho pessoal vazado em: ' + achados.slice(0, 3).join(', ')]
    : [true, 'nenhum caminho pessoal vazado'];
}

function checkGitignore(root) {
  const arq = path.join(root, '.gitignore');
  if (!fs.existsSync(arq)) return [false, 'sem .gitignore'];
  const corpo = fs.readFileSync(arq, 'utf8');
  const ignora = (nome) => corpo.split('\n').some((l) => {
    const c = l.trim();
    if (!c || c.startsWith('#')) return false;
    const s = c.replace(/\/$/, '');
    return s === nome || c === `${nome}/` || s === `/${nome}`;
  });
  const faltando = GITIGNORE_MINIMO.filter((d) => !ignora(d));
  return faltando.length
    ? [false, '.gitignore não cobre: ' + faltando.join(', ')]
    : [true, '.gitignore cobre o básico'];
}

const CHECKS = {
  'readme': checkReadme,
  'licenca': checkLicenca,
  'segredo': checkSegredo,
  'env-versionado': checkEnvVersionado,
  'caminho-pessoal': checkCaminho,
  'gitignore': checkGitignore,
};

const args = process.argv.slice(2);
const val = (flag) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : null; };
if (require.main === module) {
  const nome = val('--check');
  const root = val('--root');
  if (!nome || !root) { console.log('FAIL hygiene_guard exige --check <nome> e --root <pasta>'); process.exit(1); }
  const fn = CHECKS[nome];
  if (!fn) { console.log(`FAIL check desconhecido: ${nome}`); process.exit(1); }
  const [ok, detalhe] = fn(path.resolve(root));
  console.log((ok ? 'PASS ' : 'FAIL ') + detalhe);
  process.exit(ok ? 0 : 1);
}

module.exports = CHECKS;