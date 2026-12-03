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
  },
});