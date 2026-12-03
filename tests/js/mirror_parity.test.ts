import { describe, expect, it } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

/**
 * Paridade do espelho — travado no vitest, nao so no pytest.
 *
 * Medido 03/12/2026 (rodada 3 do loop): o commit fc342c1 mudou
 * scripts/regression_ledger.js e scripts/vistoria.js (o corpo do CLI saiu do
 * bloco `require.main === module` para uma funcao exportada, cliShow/cliDemo,
 * para a cobertura do vitest) sem rodar sync_copies. As duas arvores
 * distribuidas — skills/ai-test-loop/scripts (skill) e ai_test_loop/scripts
 * (wheel) — ficaram com a versao anterior. Resultado: quem instalou o pacote
 * continua com o CLI inline e sem as funcoes exportadas.
 *
 * A suite python pega o drift (tests/test_sync_copies_unit.py), mas quem roda
 * soh `pnpm vitest` nao veria nada: os unitarios de JS importam a canonica.
 * Este arquivo fecha esse buraco comparando canonica x copias no proprio
 * vitest — bytes, contrato exportado e saida do CLI.
 */

const require = createRequire(import.meta.url);
const RAIZ = fileURLToPath(new URL('../..', import.meta.url));
const CANONICO = path.join(RAIZ, 'scripts');
const ALVOS = [
  path.join(RAIZ, 'skills', 'ai-test-loop', 'scripts'),
  path.join(RAIZ, 'ai_test_loop', 'scripts'),
];

// Nao espelhados por decisao (motivo em tests/test_sync_copies_unit.py):
// selftest.js e' o self-test do pacote npm, nao modulo de runtime.
const NAO_ESPELHADOS = new Set(['selftest.js']);
// Entradas de CLI: `process.exit(main())` no topo, sem guard de
// `require.main === module`. Importar mata o processo do vitest
// ("process.exit unexpectedly called") — a paridade desses dois e' medida por
// execucao, nao por require.
const SO_CLI = new Set(['game_guard.js', 'loop_runner.js']);

function modulosJsEspelhados(): string[] {
  return fs
    .readdirSync(CANONICO)
    .filter((n) => n.endsWith('.js') && !n.includes('.bak-') && !NAO_ESPELHADOS.has(n))
    .sort();
}

function importaveis(): string[] {
  return modulosJsEspelhados().filter((n) => !SO_CLI.has(n));
}

function probesEspelhadas(): string[] {
  return fs
    .readdirSync(path.join(RAIZ, 'probes'))
    .filter((n) => n.endsWith('.js') && !n.includes('.bak-'))
    .sort();
}

/**
 * Contrato exportado de um modulo, medido FORA do processo do vitest.
 *
 * Medido 03/12/2026 (rodada 4 do loop): a versao anterior fazia
 * `require(copia)` in-process para comparar as chaves exportadas. Cada modulo
 * espelhado entrava 3x no mapa de cobertura do v8 (canonica + 2 espelhos) e as
 * copias — soh require-das, nunca exercitadas — ficavam em ~8%, diluindo a
 * media geral do pacote para 15% e derrubando o gate de cobertura.
 *
 * `require` dentro do vitest tambem nao prova que a copia roda: um modulo que
 * quebra ao ser exigido (import inexistente) falharia igual nos dois lados e
 * passaria. Rodar em subprocesso prova as duas coisas — o que eh exportado e
 * que o arquivo carrega sem erro — sem sujar o denominador.
 */
const CONTRATO_PROBE = [
  'const m = require(process.argv[1]);',
  'process.stdout.write(JSON.stringify(',
  '  Object.fromEntries(Object.keys(m).sort().map((k) => [k, typeof m[k]]))));',
].join('\n');

function contratoExportado(arquivo: string): Record<string, string> {
  const r = spawnSync('node', ['-e', CONTRATO_PROBE, arquivo], { encoding: 'utf8' });
  expect(r.status, `nao deu para carregar ${arquivo}: ${r.stderr}`).toBe(0);
  return JSON.parse(r.stdout) as Record<string, string>;
}

describe('paridade de bytes — canonica x arvores distribuidas', () => {
  it('existe modulo js espelhado para comparar', () => {
    // Sem isso o teste passaria "verde" com lista vazia.
    expect(modulosJsEspelhados().length).toBeGreaterThan(0);
  });

  for (const nome of modulosJsEspelhados()) {
    it(`${nome} identico nas duas arvores`, () => {
      const canonico = fs.readFileSync(path.join(CANONICO, nome));
      for (const alvo of ALVOS) {
        const copia = path.join(alvo, nome);
        expect(fs.existsSync(copia), `${copia} ausente`).toBe(true);
        expect(fs.readFileSync(copia).equals(canonico), `${copia} defasado`).toBe(true);
      }
    });
  }
});

describe('paridade de contrato — export da copia', () => {
  for (const nome of importaveis()) {
    it(`${nome} exporta o mesmo contrato nas duas arvores`, () => {
      const canonico = contratoExportado(path.join(CANONICO, nome));
      expect(Object.keys(canonico).length, `${nome} nao exporta nada`).toBeGreaterThan(0);
      for (const alvo of ALVOS) {
        expect(contratoExportado(path.join(alvo, nome))).toEqual(canonico);
      }
    });
  }

  it('regression_ledger exporta cliShow (o que a rodada 3 perdeu)', () => {
    for (const alvo of ALVOS) {
      const copia = contratoExportado(path.join(alvo, 'regression_ledger.js'));
      expect(copia.cliShow).toBe('function');
    }
  });

  it('vistoria exporta cliDemo (o que a rodada 3 perdeu)', () => {
    for (const alvo of ALVOS) {
      const copia = contratoExportado(path.join(alvo, 'vistoria.js'));
      expect(copia.cliDemo).toBe('function');
    }
  });
});

describe('paridade de CLI — entrada que nao pode ser importada', () => {
  it('game_guard das tres arvores da o mesmo veredito', () => {
    // Cena read-only: o repo nao tem Logs/, o check nao escreve nada.
    const args = ['--check', 'log-limpo', '--root', RAIZ];
    const canonico = spawnSync('node', [path.join(CANONICO, 'game_guard.js'), ...args], {
      encoding: 'utf8',
    });
    for (const alvo of ALVOS) {
      const copia = spawnSync('node', [path.join(alvo, 'game_guard.js'), ...args], {
        encoding: 'utf8',
      });
      expect(copia.status).toBe(canonico.status);
      expect(copia.stdout).toBe(canonico.stdout);
    }
  });

  it('loop_runner das tres arvores recusa da mesma forma sem argumentos', () => {
    const canonico = spawnSync('node', [path.join(CANONICO, 'loop_runner.js')], {
      encoding: 'utf8',
    });
    for (const alvo of ALVOS) {
      const copia = spawnSync('node', [path.join(alvo, 'loop_runner.js')], { encoding: 'utf8' });
      expect(copia.status).toBe(canonico.status);
      expect(copia.stderr).toBe(canonico.stderr);
    }
  });
});

describe('paridade das probes espelhadas', () => {
  it('existe probe js para comparar', () => {
    expect(probesEspelhadas().length).toBeGreaterThan(0);
  });

  for (const nome of probesEspelhadas()) {
    it(`probes/${nome} identico nas duas arvores`, () => {
      const canonico = fs.readFileSync(path.join(RAIZ, 'probes', nome));
      for (const alvo of ALVOS) {
        const copia = path.join(path.dirname(alvo), 'probes', nome);
        expect(fs.existsSync(copia), `${copia} ausente`).toBe(true);
        expect(fs.readFileSync(copia).equals(canonico), `${copia} defasado`).toBe(true);
      }
    });
  }
});