import { afterAll, describe, expect, it } from 'vitest';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const require = createRequire(import.meta.url);

/**
 * Cobertura dos blocos `if (require.main === module)` dos três modulos que
 * expõem funcoes CLI para o vitest mas so executam o entry point quando rodados
 * como script principal.
 *
 * O vitest importa os modulos via require, entao `require.main` nunca e o
 * proprio modulo — essas linhas so sao exercitadas por subprocesso (`node script.js`).
 * Medido: sem esses testes, action_guard.js:93, regression_ledger.js:120 e
 * vistoria.js:101 ficam a 0% e arrastam statements/lines abaixo do piso.
 */

const TMP = () => fs.mkdtempSync(path.join(os.tmpdir(), 'atl-cover-'));
const limpa = (d: string) => fs.rmSync(d, { recursive: true, force: true });

describe('action_guard require.main via subprocesso', () => {
  it('com --root/--log validos executa main() e sai 0 (cobre require.main)', () => {
    const root = TMP();
    const relatoDir = TMP();
    try {
      fs.writeFileSync(path.join(root, '.gitkeep'), '');
      // inicializa git
      spawnSync('git', ['init', '--quiet'], { cwd: root, stdio: 'ignore' });
      spawnSync('git', ['-C', root, 'config', 'user.email', 't@t.com'], { stdio: 'ignore' });
      spawnSync('git', ['-C', root, 'config', 'user.name', 'T'], { stdio: 'ignore' });
      spawnSync('git', ['-C', root, 'add', '.gitkeep'], { stdio: 'ignore' });
      spawnSync('git', ['-C', root, 'commit', '--quiet', '-m', 'base'], { stdio: 'ignore' });

      const relato = path.join(relatoDir, 'relato.txt');
      fs.writeFileSync(relato, 'AÇÃO: nada ainda\n');

      const cli = require.resolve('../../scripts/action_guard.js');
      const r = spawnSync('node', [cli, '--root', root, '--log', relato], {
        encoding: 'utf8',
      });
      expect(r.status).toBe(0);
      expect(r.stdout).toContain('PASS');
    } finally {
      limpa(root);
      limpa(relatoDir);
    }
  });
});

describe('regression_ledger require.main via subprocesso', () => {
  it('--show imprime bugs e sai 0 (cobre require.main + cliShow)', () => {
    const dir = TMP();
    try {
      const memorial = path.join(dir, 'bugs.json');
      fs.writeFileSync(memorial, JSON.stringify({
        bugs: {
          a1b2c3d4: { label: 'cobertura: arquivo x', status: 'open', hits: 3 },
        },
      }));

      const cli = require.resolve('../../scripts/regression_ledger.js');
      const r = spawnSync('node', [cli, '--show', memorial], { encoding: 'utf8' });
      expect(r.status).toBe(0);
      expect(r.stdout).toContain('a1b2c3d4 open hits=3 cobertura: arquivo x');
    } finally {
      limpa(dir);
    }
  });
});

describe('vistoria require.main via subprocesso', () => {
  it('--demo imprime o cartao e sai 0 (cobre require.main + cliDemo)', () => {
    const cli = require.resolve('../../scripts/vistoria.js');
    const r = spawnSync('node', [cli, '--demo'], { encoding: 'utf8' });
    expect(r.status).toBe(0);
    expect(r.stdout).toContain('NOTA 62/100');
    expect(r.stdout).toContain('REPROVADO');
  });
});

describe('regression_ledger.aplica — caminhos de ramificacao', () => {
  const tmp = () => {
    const d = TMP();
    criados.push(d);
    return d;
  };
  const criados: string[] = [];
  afterAll(() => { for (const d of criados) limpa(d); });

  it('bug ja existente recebe hits++ (caminho de recorrencia, linha 74)', () => {
    const ledger = require('../../scripts/regression_ledger.js') as {
      aplica: (p: string, resultados: Array<{ name: string; passed: boolean; evidence?: string }>) => { novas: string[]; recorrentes: string[]; corrigidas: string[]; total_open: number };
    };
    const arq = path.join(tmp(), 'bugs.json');
    const falha = { name: 'lint', passed: false, evidence: 'erro em line 10' };
    ledger.aplica(arq, [falha]);
    const r2 = ledger.aplica(arq, [falha]);
    expect(r2.recorrentes).toHaveLength(1);
    expect(r2.total_open).toBe(1);
  });

  it('bug open que passou vira fixed (caminho de correcao, linhas 84-87)', () => {
    const ledger = require('../../scripts/regression_ledger.js') as {
      aplica: (p: string, resultados: Array<{ name: string; passed: boolean; evidence?: string }>) => { novas: string[]; recorrentes: string[]; corrigidas: string[]; total_open: number };
      carrega: (p: string) => { bugs: Record<string, unknown> };
      assinatura: (nome: string, ev: string) => string;
    };
    const arq = path.join(tmp(), 'bugs.json');
    const falha = { name: 'lint', passed: false, evidence: 'quebrou' };
    ledger.aplica(arq, [falha]); // abre bug open
    ledger.aplica(arq, [{ name: 'lint', passed: true, evidence: '' }]); // corrige
    const sig = ledger.assinatura('lint', 'quebrou');
    const b = ledger.carrega(arq).bugs[sig] as { status: string };
    expect(b.status).toBe('fixed');
  });
});
