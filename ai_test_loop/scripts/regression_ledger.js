#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de regression_ledger.py — MESMAS assinaturas, MESMO resumo.
 *
 * Por que espelhar: o memorial só vale se o veredito for o mesmo nos dois
 * registries. Assinatura diferente = "nova" num e "recorrente" no outro, e o
 * gate viraria moeda de cara-ou-coroa. O teste test_regression_paridade.py roda
 * o MESMO fixture nos dois e exige o mesmo placar e as mesmas assinaturas.
 *
 * Contrato: `normaliza()` tira o que muda sem o defeito mudar (número de linha,
 * contagem, hash, tempo). Um bug que muda de mensagem vira assinatura NOVA —
 * dito como nova, nunca escondido como recorrente.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

function normaliza(texto) {
  if (!texto) return '';
  let t = String(texto)
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
  t = t.replace(/\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}:\d{2}/g, '<ts>');
  t = t.replace(/\b\d{2}:\d{2}:\d{2}\b/g, '<hora>');
  t = t.replace(/\[\s*<ts>\s*\]|\[\s*<hora>\s*\]/g, '');
  t = t.replace(/^[\[\]\s]+/, '').replace(/[\[\]\s]+$/, '');
  t = t.replace(/\b\d+(?:[.,]\d+)?\s*(?:ms|s|segundos?)\b/g, '<tempo>');
  t = t.replace(/\b\d+\s*(?:passed|failed|error|errors)\b/g, '<contagem>');
  t = t.replace(/line\s+\d+/g, 'line <n>');
  t = t.replace(/:\d+\b/g, ':<n>');
  t = t.replace(/[0-9a-f]{8,}/g, '<hash>');
  return t.replace(/\s+/g, ' ').trim();
}

function assinatura(nomeCheck, evidencia) {
  const base = `${String(nomeCheck || '').trim()}||${normaliza(evidencia).slice(0, 400)}`;
  return crypto.createHash('sha256').update(base, 'utf8').digest('hex').slice(0, 16);
}

function rotulo(nomeCheck, evidencia) {
  const linhas = String(evidencia || '').split('\n').filter((l) => l.trim());
  const ultima = linhas.length ? linhas[linhas.length - 1].trim() : '';
  const limpa = ultima.replace(/\s+/g, ' ').slice(0, 120);
  return limpa ? `${nomeCheck}: ${limpa}` : nomeCheck;
}

function carrega(caminho) {
  try {
    const dados = JSON.parse(fs.readFileSync(caminho, 'utf8'));
    if (!dados.bugs) dados.bugs = {};
    return dados;
  } catch (_) { return { bugs: {} }; }
}

function aplica(caminho, resultados) {
  const memoria = carrega(caminho);
  const bugs = memoria.bugs;
  const agora = new Date().toISOString();
  const novas = [], recorrentes = [], corrigidas = [], persistente = [];
  const falhasAgora = {};

  for (const r of resultados) {
    if (r.passed) continue;
    const sig = assinatura(r.name, r.evidence || '');
    const lab = rotulo(r.name, r.evidence || '');
    falhasAgora[sig] = lab;
    const anterior = bugs[sig];
    if (!anterior) {
      bugs[sig] = { label: lab, hits: 1, first_seen: agora, last_seen: agora, status: 'open' };
      novas.push(lab);
    } else {
      anterior.hits = (parseInt(anterior.hits, 10) || 0) + 1;
      anterior.last_seen = agora;
      anterior.status = 'open';
      persistente.push(sig);
      recorrentes.push(lab);
    }
  }

  for (const sig of Object.keys(bugs)) {
    if (falhasAgora[sig]) continue;
    if (bugs[sig].status === 'open') {
      bugs[sig].status = 'fixed';
      bugs[sig].fixed_at = agora;
      corrigidas.push(bugs[sig].label || sig);
    }
  }

  memoria.updated_at = agora;
  try {
    fs.mkdirSync(path.dirname(caminho), { recursive: true });
    fs.writeFileSync(caminho, JSON.stringify(memoria, null, 2));
  } catch (_) { /* memorial nunca derruba a rodada */ }

  const totalOpen = Object.values(bugs).filter((b) => b.status === 'open').length;
  return { novas, recorrentes, corrigidas, persistente, total_open: totalOpen };
}

function gapsDeRegressao(resumo) {
  return (resumo.recorrentes || []).map((lab) => `regressão: ${lab}`);
}

// CLI de manutenção: `node regression_ledger.js --show <arquivo>`
// Corpo extraido do bloco require.main para funcao exportada: o vitest
// exercita o CLI por require (cobertura), nao so por subprocesso.
function cliShow(argv) {
  const idx = argv.indexOf('--show');
  if (idx >= 0) {
    const m = carrega(argv[idx + 1]);
    for (const [sig, b] of Object.entries(m.bugs)) {
      console.log(`${sig} ${b.status} hits=${b.hits} ${b.label}`);
    }
  }
}

module.exports = { normaliza, assinatura, rotulo, carrega, aplica, gapsDeRegressao, cliShow };

if (require.main === module) cliShow(process.argv);