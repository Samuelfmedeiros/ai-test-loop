import { afterAll, describe, expect, it } from 'vitest';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

// Módulos do repo são CommonJS; createRequire evita depender do interop do vite.
const require = createRequire(import.meta.url);
// eslint-disable-next-line @typescript-eslint/no-var-requires
const ledger = require('../../scripts/regression_ledger.js') as {
  normaliza: (t: string) => string;
  assinatura: (nome: string, ev: string) => string;
  rotulo: (nome: string, ev: string) => string;
  carrega: (p: string) => { bugs: Record<string, unknown> };
  aplica: (p: string, resultados: Array<{ name: string; passed: boolean; evidence?: string }>) => {
    novas: string[]; recorrentes: string[]; corrigidas: string[]; persistente: string[]; total_open: number;
  };
  gapsDeRegressao: (resumo: { recorrentes?: string[] }) => string[];
};

describe('normaliza', () => {
  it('some timestamp ISO', () => {
    expect(ledger.normaliza('falhou em 2026-12-03T11:49:07 agora'))
      .toBe('falhou em <ts> agora');
  });

  it('some hora solta', () => {
    expect(ledger.normaliza('12:30:45 ready')).toBe('<hora> ready');
  });

  it('some duracao em ms e segundos', () => {
    expect(ledger.normaliza('rodou em 123 ms')).toBe('rodou em <tempo>');
    expect(ledger.normaliza('rodou em 2.5 segundos')).toBe('rodou em <tempo>');
  });

  it('some contagem de testes', () => {
    expect(ledger.normaliza('3 passed, 1 failed')).toBe('<contagem>, <contagem>');
  });

  it('some numero de linha', () => {
    expect(ledger.normaliza('erro em line 42')).toBe('erro em line <n>');
  });

  it('some hash hexadecimal', () => {
    expect(ledger.normaliza('py e81a9506abdaa1ae != 74bead94fa21ebd3'))
      .toBe('py <hash> != <hash>');
  });

  it('some acento e caixa', () => {
    expect(ledger.normaliza('Café NÃO')).toBe('cafe nao');
  });

  it('string vazia continua vazia', () => {
    expect(ledger.normaliza('')).toBe('');
    expect(ledger.normaliza(undefined as unknown as string)).toBe('');
  });
});

describe('assinatura', () => {
  it('mesmo defeito com linha diferente tem a MESMA assinatura', () => {
    const a = ledger.assinatura('lint', 'erro em tests/x.py line 10');
    const b = ledger.assinatura('lint', 'erro em tests/x.py line 20');
    expect(a).toBe(b);
  });

  it('defeito com mensagem diferente tem assinatura NOVA', () => {
    const a = ledger.assinatura('lint', 'erro de sintaxe');
    const b = ledger.assinatura('lint', 'erro de import');
    expect(a).not.toBe(b);
  });

  it('check diferente = assinatura diferente', () => {
    const a = ledger.assinatura('lint', 'mesma evidencia');
    const b = ledger.assinatura('testes', 'mesma evidencia');
    expect(a).not.toBe(b);
  });

  it('tem 16 caracteres hex', () => {
    expect(ledger.assinatura('check', 'evidencia')).toMatch(/^[0-9a-f]{16}$/);
  });

  it('nome com espaco extra nao muda a assinatura', () => {
    expect(ledger.assinatura(' lint ', 'ev')).toBe(ledger.assinatura('lint', 'ev'));
  });
});

describe('rotulo', () => {
  it('usa a ultima linha nao vazia', () => {
    expect(ledger.rotulo('lint', 'primeira\n\n  falhou no gate  '))
      .toBe('lint: falhou no gate');
  });

  it('evidencia vazia devolve so o nome', () => {
    expect(ledger.rotulo('lint', '   \n  ')).toBe('lint');
  });

  it('corta em 120 caracteres', () => {
    const lab = ledger.rotulo('lint', 'x'.repeat(300));
    expect(`lint: ${'x'.repeat(120)}`).toBe(lab);
  });
});

describe('aplica', () => {
  const tmp = () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'atl-ledger-'));
    criados.push(dir);
    return dir;
  };
  const criados: string[] = [];
  afterAll(() => {
    for (const d of criados) fs.rmSync(d, { recursive: true, force: true });
  });

  it('falha nova abre bug, repeticao conta recorrencia, passa marca corrigida', () => {
    const arq = path.join(tmp(), 'bugs.json');
    const falha = { name: 'lint', passed: false, evidence: 'erro em line 10' };

    const r1 = ledger.aplica(arq, [falha]);
    expect(r1.novas).toHaveLength(1);
    expect(r1.recorrentes).toHaveLength(0);
    expect(r1.total_open).toBe(1);

    const r2 = ledger.aplica(arq, [falha]);
    expect(r2.recorrentes).toHaveLength(1);
    expect(r2.novas).toHaveLength(0);
    expect(r2.total_open).toBe(1);
    expect(ledger.carrega(arq).bugs[ledger.assinatura('lint', 'erro em line 10')] as { hits: number })
      .toMatchObject({ hits: 2, status: 'open' });

    const r3 = ledger.aplica(arq, [{ name: 'lint', passed: true, evidence: '' }]);
    expect(r3.corrigidas).toHaveLength(1);
    expect(r3.total_open).toBe(0);
  });

  it('check que passa nao entra no memorial', () => {
    const arq = path.join(tmp(), 'bugs.json');
    const r = ledger.aplica(arq, [{ name: 'lint', passed: true, evidence: 'ok' }]);
    expect(r.total_open).toBe(0);
    expect(r.novas).toHaveLength(0);
    expect(Object.keys(ledger.carrega(arq).bugs)).toHaveLength(0);
  });

  it('persistencia: memorial gravado em disco e relido', () => {
    const arq = path.join(tmp(), 'bugs.json');
    ledger.aplica(arq, [{ name: 'lint', passed: false, evidence: 'quebrou' }]);
    expect(fs.existsSync(arq)).toBe(true);
    const bugs = ledger.carrega(arq).bugs;
    expect(Object.keys(bugs)).toHaveLength(1);
  });

  it('corrigido que volta a falhar reabre como recorrencia', () => {
    const arq = path.join(tmp(), 'bugs.json');
    const falha = { name: 'lint', passed: false, evidence: 'quebrou' };
    ledger.aplica(arq, [falha]);
    ledger.aplica(arq, [{ name: 'lint', passed: true, evidence: '' }]);
    const r = ledger.aplica(arq, [falha]);
    expect(r.recorrentes).toHaveLength(1);
    expect(r.total_open).toBe(1);
  });
});

describe('gapsDeRegressao', () => {
  it('transforma cada recorrencia em gap', () => {
    expect(ledger.gapsDeRegressao({ recorrentes: ['lint: quebrou'] }))
      .toEqual(['regressão: lint: quebrou']);
  });

  it('sem recorrencia nao gera gap', () => {
    expect(ledger.gapsDeRegressao({})).toEqual([]);
  });
});