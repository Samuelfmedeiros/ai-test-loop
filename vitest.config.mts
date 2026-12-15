import { defineConfig } from 'vitest/config';

/**
 * Config do vitest — medido 03/12/2026 (rodada 3 do loop).
 *
 * ANTES: `vitest run` pegava o spec do Playwright (tests/smoke.spec.ts) no
 * include padrão e morria com
 *     Error: Playwright Test did not expect test.describe() to be called here.
 * rc=1 => COBERTURA NAO MEDIDA (10pts nao concedidos, 2 rodadas seguidas).
 *
 * AGORA: os unitários de JS vivem em tests/js (um .test.ts por módulo) e o
 * include é explícito — o spec do Playwright continua sendo do
 * playwright.config.ts (testMatch de arquivos .spec.ts), que é o dono dele.
 * Coverage mede os módulos que o npm publica (scripts e bin), que sao o que
 * quem instalou o pacote realmente executa.
 *
 * Nota de manutencao: nao escrever glob com barra-estrela dentro de
 * comentário de bloco — a sequencia barra-estrela fecha o comentário e o
 * bundler do config falha com "Build failed with 1 error".
 */
export default defineConfig({
  test: {
    include: ['tests/js/**/*.test.ts'],
    environment: 'node',
    globals: false,
  },
  coverage: {
    provider: 'v8',
    include: ['scripts/*.js', 'bin/*.js'],
    reporter: ['text', 'json-summary'],
    reportsDirectory: './coverage',
    // Trava de regressão (piso medido em 03/12/2026, rodada 2 do loop):
    // COBERTURA caiu sem ninguém ver porque nada impedia — os módulos
    // espelhados só eram exercitados por subprocesso, que não entra no
    // mapa do v8. Piso com folga sobre o medido (97.25/84/96.77/99.35):
    // statements 95, branches 80, functions 90, lines 95.
    thresholds: {
      statements: 95,
      branches: 80,
      functions: 90,
      lines: 95,
    },
  },
});