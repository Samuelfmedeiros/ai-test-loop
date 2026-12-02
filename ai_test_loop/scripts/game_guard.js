#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de game_guard.py — MESMOS checks, MESMA saída, mesmos vereditos.
 *
 * Por que existe: o pacote é distribuído nos dois registries e cada runner chama
 * o guarda no seu próprio idioma. Verdict diferente entre os dois é o pior
 * defeito possível aqui: o usuário veria PASS no npm e FAIL no pip para o mesmo
 * projeto. O teste `tests/test_game_paridade.py` roda o mesmo fixture nos dois
 * e exige igualdade — inclusive na linha de detalhe.
 *
 * Contrato de saída: `PASS <detalhe>` (exit 0) ou `FAIL <detalhe>` (exit 1).
 * Sem exit 2: quem não pode julgar não é chamado.
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const CACHE_DIRS = ['Library', 'Temp', 'Logs', 'Obj', 'obj', 'Build', 'Builds'];

const CAPTURE_CALLS = [
  /Application\s*\.\s*CaptureScreenshot/,
  /ScreenCapture\s*\.\s*CaptureScreenshot/,
  /System\s*\.\s*IO\s*\.\s*File\s*\.\s*Copy\s*\(\s*["']?[^"']*\.png/,
];

const LOOP_SEMPRE = [
  /while\s*\(\s*(?:true|1|!0)\s*\)/,
  /for\s*\(\s*;\s*;\s*\)/,
  /for\s*\(\s*;;\s*\)/,
];

const TEM_FREIO = [
  /%\s*\d+/,
  /Time\s*\.\s*time/,
  /Time\s*\.\s*deltaTime/,
  /Time\s*\.\s*frameCount/,
  /InvokeRepeating/,
  /\.Invoke\s*\(/,
  /new\s+System\s*\.\s*Threading\s*\.\s*Timer/,
  /Timer/,
  /async\s+Task/,
  /await\s+Task/,
  /yield\s+return/,
  /coroutine/,
  /WaitForSeconds/,
];

const SKIP = new Set(['Library', 'Temp', 'Logs', 'obj', 'Obj', 'Build', 'Builds',
  '.git', 'node_modules', '__pycache__']);

function argValido(args, flag) {
  const i = args.indexOf(flag);
  return i >= 0 && i + 1 < args.length ? args[i + 1] : null;
}

function arquivosCs(root) {
  const out = [];
  function andar(dir) {
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const e of nomes) {
      if (e.isDirectory()) { if (!SKIP.has(e.name)) andar(path.join(dir, e.name)); continue; }
      if (!e.name.endsWith('.cs')) continue;
      const full = path.join(dir, e.name);
      try {
        if (fs.statSync(full).size > 300000) continue;
        out.push([path.relative(root, full), fs.readFileSync(full, 'utf8')]);
      } catch (_) { /* ilegível não derruba a varredura */ }
    }
  }
  andar(root);
  return out;
}

function linhasPor(texto, re) {
  const achados = [];
  texto.split('\n').forEach((l, i) => { if (re.test(l)) achados.push(i + 1); });
  return achados;
}

function checkUnityProject(root) {
  const arq = path.join(root, 'ProjectSettings', 'ProjectVersion.txt');
  if (!fs.existsSync(arq)) {
    return [false, 'ProjectSettings/ProjectVersion.txt não existe — a pasta não é um projeto Unity versionado'];
  }
  let corpo;
  try { corpo = fs.readFileSync(arq, 'utf8'); } catch (e) {
    return [false, `ProjectVersion.txt ilegível (${e.name})`];
  }
  const m = corpo.match(/m_EditorVersion:\s*([0-9][\w.\-]*)/);
  if (!m) return [false, 'ProjectVersion.txt sem m_EditorVersion — versão do editor não está pinada'];
  return [true, `editor pinado em ${m[1]}`];
}

function checkGitignore(root) {
  const arq = path.join(root, '.gitignore');
  if (!fs.existsSync(arq)) {
    return [false, 'sem .gitignore — Library/, Temp/ e Logs/ podem ser versionados'];
  }
  const corpo = fs.readFileSync(arq, 'utf8');
  const ignora = (nome) => corpo.split('\n').some((l) => {
    const c = l.trim();
    if (!c || c.startsWith('#')) return false;
    const s = c.replace(/\/$/, '');
    return s === nome || c === `${nome}/` || s === `/${nome}`;
  });
  const faltando = ['Library', 'Temp', 'Logs', 'obj'].filter((d) => !ignora(d));
  if (faltando.length) return [false, '.gitignore não ignora: ' + faltando.join(', ')];
  return [true, 'caches do cofre fora do git'];
}

function checkUntracked(root) {
  if (!fs.existsSync(path.join(root, '.git'))) return [false, 'não é repo git'];
  let saida;
  try {
    saida = execFileSync('git', ['-C', root, 'ls-files'], { encoding: 'utf8', timeout: 60000 });
  } catch (e) {
    return [false, `git ls-files falhou (${e.name})`];
  }
  const sujos = saida.split('\n').filter((f) => f && CACHE_DIRS.includes(f.split('/')[0]));
  if (sujos.length) {
    const amostra = sujos.slice(0, 3).join(', ');
    const extra = sujos.length > 3 ? ` (+${sujos.length - 3})` : '';
    return [false, `${sujos.length} arquivo(s) de cache versionado(s): ${amostra}${extra}`];
  }
  return [true, 'nenhum arquivo de cache no git'];
}

// Métodos do Unity que rodam a cada quadro: freio obrigatório (espelho do .py).
const POR_QUADRO = ['Update', 'FixedUpdate', 'LateUpdate', 'OnGUI', 'OnRenderObject'];
const JANELA = 30;

function lacoNoLinhaAnterior(linhas, n) {
  const nAntes = n >= 1 ? linhas[n - 1] : '';
  const m = nAntes.match(/\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:\{|$)/);
  if (m && POR_QUADRO.includes(m[1])) return [true, m[1], n];
  if (LOOP_SEMPRE.some((re) => re.test(nAntes))) return [true, 'laço infinito', n];
  for (let i = n - 2; i > Math.max(-1, n - 2 - JANELA); i--) {
    const linha = linhas[i];
    const mm = linha.match(/\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{?\s*$/);
    if (mm && POR_QUADRO.includes(mm[1])) return [true, mm[1], i + 1];
    if (LOOP_SEMPRE.some((re) => re.test(linha))) return [true, 'laço infinito', i + 1];
  }
  return null;
}

function semAChamada(linha, padroes) {
  for (const p of padroes) {
    const m = linha.match(p);
    if (m) return linha.slice(0, m.index);
  }
  return linha;
}

function checkElprint(root) {
  const achados = [];
  for (const [rel, texto] of arquivosCs(root)) {
    const linhas = texto.split('\n');
    const capturas = CAPTURE_CALLS.flatMap((re) => linhasPor(texto, re));
    const logs = linhasPor(texto, /Debug\s*\.\s*Log/);
    const alvos = capturas.length ? [...new Set(capturas)].sort((a, b) => a - b)
      : [...new Set(logs)].sort((a, b) => a - b);
    if (!alvos.length) continue;
    const tipo = capturas.length ? 'captura de tela' : 'Debug.Log';
    const padroes = capturas.length ? CAPTURE_CALLS : [/Debug\s*\.\s*Log/];
    const chamadasSet = new Set(alvos);
    let encontrou = null;
    for (const n of alvos) {
      const alvo = lacoNoLinhaAnterior(linhas, n);
      if (!alvo) continue;
      const ini = alvo[2];
      const regiao = [];
      for (let i = ini; i <= n; i++) {
        regiao.push(chamadasSet.has(i) ? semAChamada(linhas[i - 1], padroes) : linhas[i - 1]);
      }
      const temFreio = TEM_FREIO.some((re) => re.test(regiao.join('\n')));
      if (!temFreio) { encontrou = n; break; }
    }
    if (encontrou) achados.push(`${rel}:${encontrou} (${tipo})`);
  }
  if (achados.length) {
    const amostra = achados.slice(0, 3).join('; ');
    const extra = achados.length > 3 ? ` (+${achados.length - 3} arquivos)` : '';
    return [false, `laço sem freio: ${amostra}${extra}`];
  }
  return [true, 'nenhum laço de captura/log sem throttle'];
}

// Assinaturas de que o jogo (ou o Editor) morreu — espelho de LOG_FATAL no .py.
const LOG_FATAL = [
  /\bUnityException\b/,
  /\bSystem\.[A-Za-z.]*Exception\b/,
  /\bNullReferenceException\b/,
  /\bIndexOutOfRangeException\b/,
  /\bFatal Error\b/,
  /\bSegmentation fault\b/,
  /\bCrash\b/,
  /^\s*Aborted\b/,
];

function logs(root) {
  const achados = [];
  function andar(dir) {
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const e of nomes) {
      const full = path.join(dir, e.name);
      if (e.isDirectory()) andar(full);
      else if (/\.(log|txt)$/i.test(e.name)) achados.push(path.relative(root, full));
    }
  }
  andar(path.join(root, 'Logs'));
  return achados.sort();
}

function checkLogLimpo(root) {
  const rels = logs(root);
  if (!rels.length) return [false, 'nenhum log em Logs/ para julgar'];
  const mortes = [];
  for (const rel of rels) {
    const full = path.join(root, rel);
    let linhas;
    try { linhas = fs.readFileSync(full, 'utf8').split('\n'); } catch (_) { continue; }
    if (linhas.some((l) => LOG_FATAL.some((re) => re.test(l)))) {
      const n = linhas.findIndex((l) => LOG_FATAL.some((re) => re.test(l))) + 1;
      mortes.push(`${rel}:${n}`);
    }
  }
  if (mortes.length) {
    const amostra = mortes.slice(0, 2).join('; ');
    const extra = mortes.length > 2 ? ` (+${mortes.length - 2})` : '';
    return [false, `log com exceção/crash: ${amostra}${extra}`];
  }
  return [true, `${rels.length} log(s) sem exceção ou crash`];
}

const CHECKS = {
  'unity-project': checkUnityProject,
  'unity-gitignore': checkGitignore,
  'unity-untracked': checkUntracked,
  'elprint-guard': checkElprint,
  'log-limpo': checkLogLimpo,
};

function main() {
  const args = process.argv.slice(2);
  const nome = argValido(args, '--check');
  const root = argValido(args, '--root');
  if (!nome || !root) { console.log('FAIL game_guard exige --check <nome> e --root <pasta>'); return 1; }
  const fn = CHECKS[nome];
  if (!fn) { console.log(`FAIL check desconhecido: ${nome}`); return 1; }
  const [ok, detalhe] = fn(path.resolve(root));
  console.log((ok ? 'PASS ' : 'FAIL ') + detalhe);
  return ok ? 0 : 1;
}

process.exit(main());