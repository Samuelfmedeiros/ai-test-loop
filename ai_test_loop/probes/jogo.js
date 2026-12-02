#!/usr/bin/env node
'use strict';
/**
 * Espelho Node de probes/jogo.py — stack de jogo como arquivo do registro.
 * Mesmos nomes, mesmos pesos, mesma ordem de decisão (marcador → conteúdo).
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const NOME = 'jogo';
const PRIORIDADE = 50;

const GUARD = path.join(__dirname, '..', 'scripts', 'game_guard.js');

const MARCADORES_CONTEUDO = ['using UnityEngine;', 'using Godot;', 'MonoBehaviour',
  'ProjectSettings/ProjectVersion.txt', 'project.godot'];

const SKIP = new Set(['Library', 'Temp', 'Logs', 'node_modules', '.git', '__pycache__',
  'dist', 'build']);

function temMarcadorConteudo(root) {
  function anda(dir) {
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return false; }
    for (const e of nomes) {
      const full = path.join(dir, e.name);
      if (e.isDirectory()) { if (!SKIP.has(e.name) && anda(full)) return true; continue; }
      if (!/\.(cs|gd|tscn)$/.test(e.name)) continue;
      try {
        const texto = fs.readFileSync(full, 'utf8').slice(0, 20000);
        if (MARCADORES_CONTEUDO.some((m) => texto.includes(m))) return true;
      } catch (_) { /* ilegível não Decide */ }
    }
    return false;
  }
  return anda(root);
}

function engine(root) {
  if (fs.existsSync(path.join(root, 'ProjectSettings'))) return 'unity';
  if (fs.existsSync(path.join(root, 'project.godot'))) return 'godot';
  try {
    if (fs.readdirSync(root).some((n) => n.endsWith('.uproject'))) return 'unreal';
  } catch (_) { /* raiz ilegível */ }
  return '';
}

function glob(root, ext) {
  const achados = [];
  function anda(dir, prof) {
    if (prof >= 2) return;
    let nomes;
    try { nomes = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const e of nomes) {
      if (e.isDirectory()) {
        if (SKIP.has(e.name)) continue;
        anda(path.join(dir, e.name), prof + 1);
      } else if (e.name.toLowerCase().endsWith(ext)) {
        achados.push(path.relative(root, path.join(dir, e.name)));
      }
    }
  }
  anda(root, 0);
  return achados;
}

function which(binario) {
  try { execFileSync('which', [binario], { stdio: 'ignore' }); return true; } catch (_) { return false; }
}

function temLog(root) {
  try {
    return fs.readdirSync(path.join(root, 'Logs'), { withFileTypes: true })
      .some((e) => e.isFile() && /\.(log|txt)$/i.test(e.name));
  } catch (_) { return false; }
}

function cmd(root, check) {
  const raiz = root.includes(' ') ? JSON.stringify(root) : root;
  return `node ${GUARD} --check ${check} --root ${raiz}`;
}

function detecta(root, ctx) {
  let eng = engine(root);
  if (!eng && temMarcadorConteudo(root)) eng = 'unity-parcial';
  if (!eng) return null;

  const checks = [];
  const faltando = [];
  const temSln = glob(root, '.sln').length > 0;

  if (['unity', 'godot', 'unity-parcial'].includes(eng) && temSln) {
    if (which('dotnet')) {
      checks.push({ name: 'compilação do jogo', cmd: 'dotnet build -nologo -v q', weight: 30, timeout_s: 900, cwd: root });
    } else {
      faltando.push({ nome: 'compilação do jogo',
        motivo: 'dotnet não instalado (Unity e Godot com C# compilam pelo .NET SDK)' });
    }
  }

  const guardas = [['unity-gitignore', 'caches fora do git', 10],
    ['elprint-guard', 'nenhum laço sem freio', 20]];
  if (eng.startsWith('unity')) guardas.push(['unity-project', 'projeto Unity completo', 10]);
  if (fs.existsSync(path.join(root, '.git'))) guardas.push(['unity-untracked', 'nada de cache versionado', 10]);
  if (temLog(root)) guardas.push(['log-limpo', 'log sem exceção ou crash', 15]);
  for (const [check, rotulo, peso] of guardas) {
    checks.push({ name: rotulo, cmd: cmd(root, check), weight: peso, timeout_s: 180, cwd: root });
  }

  return { engine: eng, checks, faltando, dicas: [`stack detectada por probe 'jogo' (${eng})`] };
}

module.exports = { NOME, PRIORIDADE, detecta };