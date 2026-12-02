#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de probes/hygiene.py — o piso de nota para qualquer stack.
 * Mesmos nomes de check, mesmos pesos, mesma decisão de emitir.
 */
const path = require('path');

const NOME = 'hygiene';
const PRIORIDADE = -100;

const PESOS = {
  'readme': 15,
  'licenca': 10,
  'segredo': 25,
  'env-versionado': 20,
  'caminho-pessoal': 15,
  'gitignore': 15,
};

const GUARD = path.join(__dirname, 'hygiene_guard.js');

function cmd(root, check) {
  const raiz = root.includes(' ') ? JSON.stringify(root) : root;
  return `node ${GUARD} --check ${check} --root ${raiz}`;
}

function detecta(root, ctx) {
  ctx = ctx || {};
  const achados = ctx.achados || {};
  // Sem varredura (--config) não emite nada: check cego seria veredito inventado.
  if (!achados || Object.keys(achados).length === 0) {
    return { engine: '', checks: [], faltando: [] };
  }
  const checks = [];
  if (!achados.readme) {
    checks.push({ name: 'README presente', cmd: cmd(root, 'readme'), weight: PESOS.readme, timeout_s: 60, cwd: root });
  }
  if (!achados.licenca) {
    checks.push({ name: 'licença declarada', cmd: cmd(root, 'licenca'), weight: PESOS.licenca, timeout_s: 60, cwd: root });
  }
  if (achados.segredos && achados.segredos.length) {
    checks.push({ name: 'nenhum segredo versionado', cmd: cmd(root, 'segredo'), weight: PESOS.segredo, timeout_s: 60, cwd: root });
  }
  if (achados.envVersionado && achados.envVersionado.length) {
    checks.push({ name: 'nenhum .env versionado', cmd: cmd(root, 'env-versionado'), weight: PESOS['env-versionado'], timeout_s: 60, cwd: root });
  }
  if (achados.caminhos && achados.caminhos.length) {
    checks.push({ name: 'nenhum caminho pessoal vazado', cmd: cmd(root, 'caminho-pessoal'), weight: PESOS['caminho-pessoal'], timeout_s: 60, cwd: root });
  }
  checks.push({ name: '.gitignore cobre o básico', cmd: cmd(root, 'gitignore'), weight: PESOS.gitignore, timeout_s: 60, cwd: root });
  return { engine: '', checks, faltando: [] };
}

module.exports = { NOME, PRIORIDADE, detecta };