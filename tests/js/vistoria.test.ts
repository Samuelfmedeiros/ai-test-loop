import { describe, expect, it, vi } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
// eslint-disable-next-line @typescript-eslint/no-var-requires
const vistoria = require('../../scripts/vistoria.js') as {
  render: (nome: string, nota: number, corte: number, gate: string,
           itens: string[], regressoes: number, naoVerificado: string[],
           orcNaoRodados: number) => string;
  cartaoDeResultados: (cfg: { name?: string; threshold?: number },
                       results: Array<{ name: string; passed: boolean; weight?: number; required?: boolean; evidence?: string }>,
                       score: number, gate: string, faltando: Array<{ nome: string }>,
                       regressoes: number, orcNaoRodados: number) => string;
  MAX_LINHAS: number;
  MAX_ITENS: number;
  cliDemo: (argv: string[]) => void;
};

describe('constantes do cartao', () => {
  it('MAX_LINHAS e 10', () => {
    expect(vistoria.MAX_LINHAS).toBe(10);
  });

  it('MAX_ITENS e 3', () => {
    expect(vistoria.MAX_ITENS).toBe(3);
  });
});

describe('traduz (via render)', () => {
  it('troca o jargao tecnico por portugues no item do cartao', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed',
      ['exit code diferente do esperado'], 0, [], 0);
    expect(cartao).toContain('código de saída diferente do esperado');
    expect(cartao).not.toContain('exit code');
  });

  it('traduz fingerprint e blocking_gap', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed',
      ['fingerprint mudou e config_drift apareceu'], 0, [], 0);
    expect(cartao).toContain('impressão digital mudou');
    expect(cartao).toContain('mudança de régua apareceu');
  });
});

describe('encurta (via render)', () => {
  it('corta item longo com reticencias', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed',
      ['x'.repeat(200)], 0, [], 0);
    const linha = cartao.split('\n').find((l) => l.includes('1. xxx')) as string;
    expect(linha).toBeDefined();
    // "    1. " (7) + 77 chars + "…" = 85 caracteres na linha
    expect(linha.length).toBeLessThanOrEqual(7 + 78);
    expect(linha.endsWith('…')).toBe(true);
  });
});

describe('render', () => {
  it('mostra nota, corte e veredito REPROVADO', () => {
    const cartao = vistoria.render('Super Hero Royale', 62, 85, 'failed',
      ['caches fora do git'], 0, [], 0);
    expect(cartao).toContain('NOTA 62/100');
    expect(cartao).toContain('Precisa de 85');
    expect(cartao).toContain('REPROVADO');
  });

  it('gate passed vira APROVADO', () => {
    const cartao = vistoria.render('projeto', 100, 85, 'passed', [], 0, [], 0);
    expect(cartao).toContain('APROVADO');
    expect(cartao).toContain('Nenhum problema encontrado');
  });

  it('gate desconhecido vira SEM VEREDITO', () => {
    const cartao = vistoria.render('projeto', 50, 85, 'nao-rodou', [], 0, [], 0);
    expect(cartao).toContain('SEM VEREDITO');
  });

  it('lista no maximo 3 itens de conserto', () => {
    const itens = ['u', 'd', 't', 'q', 'c'];
    const cartao = vistoria.render('projeto', 60, 85, 'failed', itens, 0, [], 0);
    const linhas = cartao.split('\n').filter((l) => /^\s+\d+\.\s/.test(l));
    expect(linhas).toHaveLength(3);
  });

  it('regressao veta a entrega com aviso proprio', () => {
    const cartao = vistoria.render('projeto', 100, 85, 'passed',
      [], 2, [], 0);
    expect(cartao).toContain('2 problema(s) que VOLTOU(aram)');
    expect(cartao).toContain('Isso veta a entrega sozinho');
  });

  it('mostra o que nao deu para verificar (max 3 + reticencias)', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed', [],
      0, ['a', 'b', 'c', 'd', 'e'], 0);
    expect(cartao).toContain('Não deu para verificar (5)');
    expect(cartao).toContain('…');
  });

  it('mostra verificacoes que nao rodaram por falta de tempo', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed', [], 0, [], 4);
    expect(cartao).toContain('4 verificação(ões) não rodou(aram)');
  });

  it('nunca passa de 2 + MAX_LINHAS linhas', () => {
    const cartao = vistoria.render('projeto', 60, 85, 'failed',
      Array.from({ length: 40 }, (_, i) => `item ${i}`), 9,
      Array.from({ length: 40 }, (_, i) => `nao ${i}`), 9);
    expect(cartao.split('\n').length).toBeLessThanOrEqual(2 + vistoria.MAX_LINHAS);
  });

  it('borda tem pelo menos 44 colunas', () => {
    const cartao = vistoria.render('x', 60, 85, 'failed', [], 0, [], 0);
    const primeira = cartao.split('\n')[0];
    expect(primeira.startsWith('┌')).toBe(true);
    expect(primeira.endsWith('┐')).toBe(true);
    expect(primeira.length).toBeGreaterThanOrEqual(46);
  });
});

describe('cliDemo', () => {
  it('cliDemo roda demo quando arg --demo esta presente', () => {
    const logSpy = vi.spyOn(console, 'log').mockImplementation(() => {});
    vistoria.cliDemo(['node', 'vistoria.js', '--demo']);
    expect(logSpy).toHaveBeenCalled();
    logSpy.mockRestore();
  });
});

describe('cartaoDeResultados', () => {
  const falha = (name: string, weight: number, evidence = '') =>
    ({ name, passed: false, weight, evidence });

  it('ordena os itens por peso, maior primeiro', () => {
    const results = [falha('leve', 1, 'motivo leve'), falha('pesado', 10, 'motivo pesado')];
    const cartao = vistoria.cartaoDeResultados(
      { name: 'projeto', threshold: 85 }, results, 60, 'failed', [], 0, 0);
    expect(cartao.indexOf('pesado')).toBeLessThan(cartao.indexOf('leve'));
  });

  it('ignora check opcional que reprovou', () => {
    const results = [
      falha('obrigatorio', 10, 'motivo A'),
      { name: 'informativo', passed: false, required: false, weight: 99, evidence: 'motivo B' },
    ];
    const cartao = vistoria.cartaoDeResultados(
      { name: 'projeto', threshold: 85 }, results, 60, 'failed', [], 0, 0);
    expect(cartao).toContain('obrigatorio');
    expect(cartao).not.toContain('informativo');
  });

  it('usa a ultima linha da evidencia como motivo', () => {
    const results = [falha('lint', 5, 'primeira linha\n  falhou no gate  ')];
    const cartao = vistoria.cartaoDeResultados(
      { name: 'projeto', threshold: 85 }, results, 60, 'failed', [], 0, 0);
    expect(cartao).toContain('lint — falhou no gate');
  });

  it('check que passou nao entra na lista de conserto', () => {
    const results = [{ name: 'ok', passed: true, weight: 50, evidence: 'tudo certo' }];
    const cartao = vistoria.cartaoDeResultados(
      { name: 'projeto', threshold: 85 }, results, 100, 'passed', [], 0, 0);
    expect(cartao).toContain('Nenhum problema encontrado');
  });

  it('usa o threshold padrao 85 e dimensiona a borda pelo nome', () => {
    // Medido: render() calcula `VISTORIA — <nome>` so para medir a borda; o
    // titulo em si nao e impresso. O teste trava o que o codigo garante.
    const curto = vistoria.cartaoDeResultados({ name: 'x' }, [], 90, 'passed', [], 0, 0);
    const longo = vistoria.cartaoDeResultados(
      { name: 'Nome De Projeto Com Mais De Quarenta E Dois Caracteres Para Estourar O Minimo' },
      [], 90, 'passed', [], 0, 0);
    expect(curto).toContain('Precisa de 85');
    expect(curto.split('\n')[0].length).toBe(46);  // borda minima de 44 + 2 cantos
    expect(longo.split('\n')[0].length).toBeGreaterThan(46);
  });
});