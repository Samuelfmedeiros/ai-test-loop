#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de vistoria.py — MESMO cartão, mesmas regras, mesmos 10 limites.
 *
 * O cartão é a saída para quem não é programador: nota, o que consertar (no
 * máximo 3), o que não deu para verificar. Paridade cobrada em
 * tests/test_vistoria_paridade.py, que renderiza o MESMO resumo nos dois e
 * compara linha por linha — inclusive as bordas.
 */
const MAX_LINHAS = 10;
const MAX_ITENS = 3;

const TRADUCAO = [
  ['exit code', 'código de saída'],
  ['fingerprint', 'impressão digital'],
  ['config_drift', 'mudança de régua'],
  ['blocking_gap', 'item que veta a entrega'],
];

function traduz(t) {
  let out = String(t || '');
  for (const [de, para] of TRADUCAO) out = out.split(de).join(para);
  return out;
}

function encurta(texto, n = 78) {
  const t = String(texto || '').split(/\s+/).join(' ');
  return t.length <= n ? t : `${t.slice(0, n - 1).replace(/\s+$/, '')}…`;
}

function render(nome, nota, corte, gate, itens, regressoes, naoVerificado, orcNaoRodados) {
  const itensOk = (itens || []).slice(0, MAX_ITENS);
  const nao = naoVerificado || [];
  const titulo = `VISTORIA — ${nome}`;
  const borda = '─'.repeat(Math.max(44, titulo.length + 2));
  const linhas = [`┌${borda}┐`];

  const ok = gate === 'passed';
  const veredito = ok ? 'APROVADO' : (['failed', 'blocked'].includes(gate) ? 'REPROVADO' : 'SEM VEREDITO');
  linhas.push(`  NOTA ${Number(nota).toFixed(0)}/100   ( Precisa de ${Number(corte).toFixed(0)} )   →  ${veredito}`);
  linhas.push('');

  if (regressoes) {
    linhas.push(`  ⚠ ${regressoes} problema(s) que VOLTOU(aram) — a rodada anterior já tinha liberado.`);
    linhas.push('    Isso veta a entrega sozinho: corrija antes de qualquer coisa.');
  }

  if (itensOk.length) {
    linhas.push('  O que consertar (na ordem):');
    itensOk.forEach((item, i) => linhas.push(`    ${i + 1}. ${encurta(traduz(item))}`));
  } else {
    linhas.push(ok
      ? '  Nenhum problema encontrado no que deu para verificar.'
      : '  Nada lista de conserto — veja o relatório completo.');
  }
  linhas.push('');

  if (nao.length) {
    linhas.push(`  Não deu para verificar (${nao.length}): `
      + nao.slice(0, MAX_ITENS).map((x) => encurta(x, 34)).join('; ')
      + (nao.length > MAX_ITENS ? ' …' : ''));
  }
  if (orcNaoRodados) {
    linhas.push(`  ${orcNaoRodados} verificação(ões) não rodou(aram) por falta de tempo.`);
  }
  linhas.push(`└${borda}┘`);

  return linhas.slice(0, 2 + MAX_LINHAS).join('\n');
}

function cartaoDeResultados(cfg, results, score, gate, faltando, regressoes, orcNaoRodados) {
  const ruins = results
    .filter((r) => !r.passed && (r.required === undefined || r.required === true))
    .sort((a, b) => (b.weight || 0) - (a.weight || 0));  // maior peso primeiro, como o .py
  const itens = ruins.slice(0, 12).map((r) => {
    const ev = String(r.evidence || '').split('\n').filter((l) => l.trim());
    const motivo = ev.length ? ev[ev.length - 1].slice(0, 80) : '';
    return `${r.name}${motivo ? ` — ${motivo}` : ''}`;
  });
  const nao = (faltando || []).map((f) => f.nome || '?');
  return render(cfg.name || 'projeto', score, Number(cfg.threshold || 85), gate,
    itens, regressoes || 0, nao, orcNaoRodados || 0);
}

// uso: node vistoria.js --demo  (cartão de exemplo, para conferir o formato)
// Corpo extraido do bloco require.main para funcao exportada: o vitest
// exercita o CLI por require (cobertura), nao so por subprocesso.
function cliDemo(argv) {
  if (argv.includes('--demo')) {
    console.log(render('Super Hero Royale', 62, 85, 'failed', [
      'caches fora do git — .gitignore não ignora: Library, Logs',
      'nenhum laço sem freio — Print.cs:4 captura em Update',
      'nada de cache versionado — 1 arquivo em Library/',
    ], 1, ['compilação do jogo'], 0));
  }
}

module.exports = { render, cartaoDeResultados, MAX_LINHAS, MAX_ITENS, cliDemo };

if (require.main === module) cliDemo(process.argv);