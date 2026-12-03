import { describe, expect, it, vi } from 'vitest';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

/**
 * CLI extraido — cobertura do corpo que saido do bloco require.main.
 *
 * Medido 03/12/2026 (rodada 2 do loop): regression_ledger.js e vistoria.js
 * guardavam o corpo do CLI dentro de `if (require.main === module)`. Quem
 * rodava `vitest --coverage` media 0% nessas linhas — o CLI so era
 * exercitado por subprocesso, e subprocesso nao entra no mapa do v8.
 *
 * O corpo virou funcao exportada (cliShow/cliDemo) e este arquivo exercita
 * as duas chamadas de verdade: com e sem a flag, com fixture valida e com
 * caminho inexistente. Assert sobre a saida capturada, nao sobre "nao
 * quebrou".
 */

const require = createRequire(import.meta.url);
const ledger = require('../../scripts/regression_ledger.js') as {
  cliShow: (argv: string[]) => void;
};
const vistoria = require('../../scripts/vistoria.js') as {
  cliDemo: (argv: string[]) => void;
};

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'atl-cli-'));

// Captura o console.log durante a chamada e devolve as linhas impressas.
const capturaSaida = (fn: () => void): string[] => {
  const spy = vi.spyOn(console, 'log').mockImplementation(() => {});
  try {
    fn();
    return spy.mock.calls.map((c) => c.map(String).join(' '));
  } finally {
    spy.mockRestore();
  }
};

describe('regression_ledger.cliShow', () => {
  it('imprime uma linha por bug do memorial', () => {
    const dir = tmp();
    const memorial = path.join(dir, 'memorial.json');
    fs.writeFileSync(memorial, JSON.stringify({
      bugs: {
        a1b2c3d4: { label: 'cobertura: arquivo x', status: 'open', hits: 3 },
        e5f6g7h8: { label: 'lint: linha y', status: 'fixed', hits: 1 },
      },
    }));

    const linhas = capturaSaida(() => ledger.cliShow(['node', 'r.js', '--show', memorial]));

    expect(linhas).toHaveLength(2);
    expect(linhas).toContain('a1b2c3d4 open hits=3 cobertura: arquivo x');
    expect(linhas).toContain('e5f6g7h8 fixed hits=1 lint: linha y');
  });

  it('sem --show nao imprime nada', () => {
    expect(capturaSaida(() => ledger.cliShow(['node', 'r.js']))).toEqual([]);
  });

  it('caminho inexistente nao estoura: memorial vazio, saida vazia', () => {
    const linhas = capturaSaida(() =>
      ledger.cliShow(['node', 'r.js', '--show', path.join(tmp(), 'nao-existe.json')]));
    expect(linhas).toEqual([]);
  });
});

describe('vistoria.cliDemo', () => {
  it('--demo imprime o cartao de exemplo com nota, veredito e itens', () => {
    const linhas = capturaSaida(() => vistoria.cliDemo(['node', 'v.js', '--demo']));
    expect(linhas).toHaveLength(1); // o cartao inteiro sai em um console.log
    const cartao = linhas[0];
    expect(cartao.split('\n').length).toBeGreaterThan(5);
    expect(cartao).toContain('NOTA 62/100');
    expect(cartao).toContain('REPROVADO');
    expect(cartao).toContain('Precisa de 85');
    expect(cartao).toContain('Library, Logs');
    expect(cartao).toContain('compilação do jogo');
    expect(cartao).toContain('compilação do jogo');
  });

  it('sem --demo nao imprime nada', () => {
    expect(capturaSaida(() => vistoria.cliDemo(['node', 'v.js']))).toEqual([]);
  });
});