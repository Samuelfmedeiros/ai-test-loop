#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de action_guard.py — contrato de ação do worker.
 *
 * Mesmo contrato, mesma saída. Paridade cobrada em tests/test_action_guard.py.
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

function gitMudados(root) {
  if (!fs.existsSync(path.join(root, '.git'))) return null;
  const saidas = [];
  for (const args of [['diff', '--name-only', 'HEAD'], ['diff', '--name-only'],
    ['ls-files', '--others', '--exclude-standard']]) {
    try {
      saidas.push(...execFileSync('git', ['-C', root, ...args], { encoding: 'utf8', timeout: 60000 })
        .split('\n').filter((l) => l.trim()));
    } catch (e) { /* comando sem saída útil não derruba: outro pode achar */ }
  }
  return [...new Set(saidas)].sort();
}

function norm(caminho) {
  return path.normalize(String(caminho).trim().replace(/^\.\//, '')).replace(/\\/g, '/').toLowerCase();
}

function acoesDeclaradas(relato) {
  const citados = new Set();
  for (const linha of String(relato || '').split('\n')) {
    if (!linha.trim().toLowerCase().startsWith('ação')) continue;
    for (const m of linha.matchAll(/[A-Za-z0-9_./\\-]+\.[A-Za-z0-9_]{1,12}/g)) citados.add(norm(m[0]));
    for (const m of linha.matchAll(/[\w./\\-]+\/[\w./\\-]+/g)) citados.add(norm(m[0]));
  }
  return citados;
}

function check(root, relatoPath) {
  // relato antes do git — mesma ordem do .py.
  if (!fs.existsSync(relatoPath)) return [false, `relato do worker não encontrado: ${relatoPath}`];
  const mudados = gitMudados(root);
  if (mudados === null) return [false, 'não é repo git'];
  const relato = fs.readFileSync(relatoPath, 'utf8');
  if (!mudados.length) return [true, 'nenhuma mudança no repo — nada a declarar'];

  const declarados = acoesDeclaradas(relato);
  // Relato que declara ações mas não cita caminho: lista os arquivos, não aviso
  // genérico (espelho do .py, medido 02/12/2026).
  let semAcao;
  if (declarados.size === 0) {
    semAcao = [...mudados];
  } else {
    semAcao = mudados.filter((f) => {
      const n = norm(f);
      return ![...declarados].some((d) => n === d || n.startsWith(`${d}/`) || d.endsWith(n));
    });
  }
  if (semAcao.length) {
    const amostra = semAcao.slice(0, 3).join(', ');
    const extra = semAcao.length > 3 ? ` (+${semAcao.length - 3})` : '';
    return [false, `mudança sem ação declarada: ${amostra}${extra}`];
  }
  return [true, `${mudados.length} arquivo(s) mudado(s), todos citados no relato`];
}

// main(argv) com argv opcional: chamada de dentro do processo (teste) passa
// o array; execucao direta segue usando process.argv. Mesmo contrato CLI.
function main(argv) {
  const args = (argv || process.argv).slice(2);
  const val = (flag) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : null; };
  const root = val('--root');
  const relato = val('--log');
  if (!root || !relato) { console.log('FAIL action_guard exige --root <repo> e --log <relato>'); return 1; }
  const [ok, detalhe] = check(path.resolve(root), path.resolve(relato));
  console.log((ok ? 'PASS ' : 'FAIL ') + detalhe);
  return ok ? 0 : 1;
}

// 03/12/2026 — MEDIDO: `process.exit(main())` solto no import matava o
// processo de teste (vitest: "process.exit unexpectedly called with 1") e
// tornava o módulo não-testável. O espelho pythoniano e o
// regression_ledger.js já usavam a trava `require.main === module`; o
// contrato CLI é o mesmo (exit com o rc de main quando executado direto).
// 03/12/2026 — MEDIDO: action_guard.js nao exportava nada (unico espelho sem
// module.exports, ao contrario de regression_ledger.js / vistoria.js /
// repo_probe.js). Sem export o módulo nao e testavel: o teste unitario em
// tests/js/action_guard.test.ts exigia as funcoes. Mesmo contrato do .py, que
// os testes pythonos importam direto.
module.exports = { gitMudados, norm, acoesDeclaradas, check, main };

if (require.main === module) {
  process.exit(main());
}