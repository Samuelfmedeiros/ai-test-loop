#!/usr/bin/env node
'use strict';
/**
 * Registro de probes em Node — espelho de probes/__init__.py.
 *
 * Stack nova entra como arquivo em `probes/`. Aqui a descoberta é explícita
 * (lista de módulos) em vez de `iter_modules`: o pacote npm não pode varrer
 * diretório em runtime sem custo, e a lista é conferida por teste contra a do
 * Python — divergência de registro é divergência de veredito.
 */
const HYGIENE = require('./hygiene');
const JOGO = require('./jogo');

const PROBES = [
  { mod: HYGIENE, nome: HYGIENE.NOME, prioridade: HYGIENE.PRIORIDADE, detecta: HYGIENE.detecta },
  { mod: JOGO, nome: JOGO.NOME, prioridade: JOGO.PRIORIDADE, detecta: JOGO.detecta },
];

function rodar(root, ctx) {
  ctx = ctx || {};
  // hygiene por último (é o piso), demais por prioridade decrescente e nome —
  // mesma ordenação do Python, para o placar não depender do disco.
  const ordenados = [...PROBES].sort((a, b) =>
    (b.prioridade - a.prioridade) || a.nome.localeCompare(b.nome));
  const checks = [];
  const faltando = [];
  const engines = [];
  const usados = [];

  for (const p of ordenados) {
    let saida;
    try {
      saida = p.detecta(root, ctx);
    } catch (_) {
      continue;  // probe quebrado é achado de manutenção, não parada do loop
    }
    if (!saida) continue;
    usados.push(p.nome);
    if (saida.engine) engines.push(saida.engine);
    (saida.checks || []).forEach((c) => {
      if (!checks.some((x) => x.name === c.name)) checks.push(c);
    });
    (saida.faltando || []).forEach((f) => {
      if (!faltando.some((x) => x.nome === f.nome)) faltando.push(f);
    });
  }
  return { engines, checks, faltando, probes: usados };
}

module.exports = { rodar, PROBES };