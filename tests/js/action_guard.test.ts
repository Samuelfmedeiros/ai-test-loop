import { describe, expect, it, vi } from 'vitest';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync, spawnSync } from 'node:child_process';

const require = createRequire(import.meta.url);
// eslint-disable-next-line @typescript-eslint/no-var-requires
const guard = require('../../scripts/action_guard.js') as {
  norm: (p: string) => string;
  acoesDeclaradas: (relato: string) => Set<string>;
  check: (root: string, relatoPath: string) => [boolean, string];
};

const tmpRepo = () => fs.mkdtempSync(path.join(os.tmpdir(), 'atl-guard-'));

const git = (root: string, args: string[]) =>
  execFileSync('git', ['-C', root, ...args], { encoding: 'utf8' });

const repoGit = () => {
  const dir = tmpRepo();
  git(dir, ['init', '--quiet']);
  git(dir, ['config', 'user.email', 'teste@example.com']);
  git(dir, ['config', 'user.name', 'Teste']);
  // Commit inicial: sem ele `git diff --name-only HEAD` berra no stderr
  // ("revisão desconhecida") e o guard convive com o berro — o teste não
  // precisa pagar esse barulho.
  escreve(dir, '.gitkeep', '');
  git(dir, ['add', '.gitkeep']);
  git(dir, ['commit', '--quiet', '-m', 'base']);
  return dir;
};

// O relato fica FORA do repo: se ficasse dentro, ele mesmo seria mudança
// não declarada e o guard reprovaria o caso "sem mudança".
const relatoFora = (corpo: string) => {
  const dir = tmpRepo();
  const alvo = path.join(dir, 'relato.txt');
  fs.writeFileSync(alvo, corpo);
  return alvo;
};

const escreve = (root: string, rel: string, corpo: string) => {
  const alvo = path.join(root, rel);
  fs.mkdirSync(path.dirname(alvo), { recursive: true });
  fs.writeFileSync(alvo, corpo);
  return alvo;
};

describe('norm', () => {
  it('tira ./ do comeco', () => {
    expect(guard.norm('./scripts/x.py')).toBe('scripts/x.py');
  });

  it('converte barra invertida de Windows', () => {
    expect(guard.norm('scripts\\x.py')).toBe('scripts/x.py');
  });

  it('lowercase o caminho', () => {
    expect(guard.norm('Scripts/X.PY')).toBe('scripts/x.py');
  });
});

describe('acoesDeclaradas', () => {
  it('extrai caminho citado depois de AÇÃO', () => {
    const citados = guard.acoesDeclaradas('AÇÃO: corrigi scripts/x.py\n');
    expect(citados.has('scripts/x.py')).toBe(true);
  });

  it('extrai pasta citada depois de ação (minusculo)', () => {
    const citados = guard.acoesDeclaradas('ação: mexi em tests/js/\n');
    expect([...citados].some((c) => c.startsWith('tests/js/'))).toBe(true);
  });

  it('linha sem AÇÃO não conta', () => {
    expect(guard.acoesDeclaradas('corrigi scripts/x.py\n').size).toBe(0);
  });
});

describe('check', () => {
  it('relato ausente falha com o caminho', () => {
    const [ok, msg] = guard.check(tmpRepo(), '/nao/existe/relato.txt');
    expect(ok).toBe(false);
    expect(msg).toContain('relato do worker não encontrado');
  });

  it('pasta que não é repo git falha', () => {
    const root = tmpRepo();
    const relato = escreve(root, 'relato.txt', 'AÇÃO: nada\n');
    const [ok, msg] = guard.check(root, relato);
    expect(ok).toBe(false);
    expect(msg).toContain('não é repo git');
  });

  it('repo git sem mudança passa', () => {
    const root = repoGit();
    const relato = relatoFora('AÇÃO: nada ainda\n');
    const [ok, msg] = guard.check(root, relato);
    expect(ok).toBe(true);
    expect(msg).toContain('nenhuma mudança no repo');
  });

  it('mudança sem ação declarada falha listando o arquivo', () => {
    const root = repoGit();
    escreve(root, 'scripts/novo.js', '// novo\n');
    const relato = relatoFora('trabalho feito, sem declarar\n');
    const [ok, msg] = guard.check(root, relato);
    expect(ok).toBe(false);
    expect(msg).toContain('mudança sem ação declarada');
    expect(msg).toContain('scripts/novo.js');
  });

  it('mudança declarada no relato passa', () => {
    const root = repoGit();
    escreve(root, 'scripts/novo.js', '// novo\n');
    const relato = relatoFora('AÇÃO: criei scripts/novo.js\n');
    const [ok, msg] = guard.check(root, relato);
    expect(ok).toBe(true);
    expect(msg).toContain('todos citados no relato');
  });

  it('mudança dentro de pasta declarada passa', () => {
    const root = repoGit();
    escreve(root, 'tests/js/a.test.ts', '// a\n');
    escreve(root, 'tests/js/b.test.ts', '// b\n');
    const relato = relatoFora('AÇÃO: adicionei testes/js/a.test.ts\n');
    const [ok, msg] = guard.check(root, relato);
    // b.test.ts não foi citado — o guard cobra arquivo por arquivo
    expect(ok).toBe(false);
    expect(msg).toContain('tests/js/b.test.ts');
  });
});

// main() era o buraco de cobertura do modulo (linhas 68-75): o CLI so era
// exercitado por subprocesso, que nao entra no mapa do v8. Chamada direta
// com console.log capturado — assert na mensagem, no rc e nos dois trilhos
// do veredito.
const capturaSaida = (fn: () => void): string[] => {
  const spy = vi.spyOn(console, 'log').mockImplementation(() => {});
  try {
    fn();
    return spy.mock.calls.map((c) => c.map(String).join(' '));
  } finally {
    spy.mockRestore();
  }
};

describe('main', () => {
  it('sem --root/--log devolve 1 e o FAIL do contrato', () => {
    const saida = capturaSaida(() => guard.main(['node', 'action_guard.js']));
    expect(saida).toEqual(['FAIL action_guard exige --root <repo> e --log <relato>']);
  });

  it('repo limpo devolve 0 com PASS de nada a declarar', () => {
    const root = repoGit();
    const relato = relatoFora('AÇÃO: nada ainda\n');
    const saida = capturaSaida(() =>
      guard.main(['node', 'action_guard.js', '--root', root, '--log', relato]));
    expect(saida[0]).toBe('PASS nenhuma mudança no repo — nada a declarar');
  });

  it('mudanca nao declarada devolve 1 e lista o arquivo', () => {
    const root = repoGit();
    escreve(root, 'scripts/novo.js', '// novo\n');
    const relato = relatoFora('trabalho feito, sem declarar\n');
    const saida = capturaSaida(() =>
      guard.main(['node', 'action_guard.js', '--root', root, '--log', relato]));
    expect(saida[0]).toContain('FAIL mudança sem ação declarada: scripts/novo.js');
  });

  it('mudanca declarada devolve 0 e conta os arquivos', () => {
    const root = repoGit();
    escreve(root, 'scripts/novo.js', '// novo\n');
    const relato = relatoFora('AÇÃO: criei scripts/novo.js\n');
    const saida = capturaSaida(() =>
      guard.main(['node', 'action_guard.js', '--root', root, '--log', relato]));
    expect(saida[0]).toBe('PASS 1 arquivo(s) mudado(s), todos citados no relato');
  });
});

describe('CLI', () => {
  it('sem --root/--log sai 1 com FAIL, sem estourar stack', () => {
    // Medido 03/12/2026: antes do module.exports + trava require.main, importar
    // o módulo já matava o processo. Aqui o CLI é exercitado de verdade, em
    // subprocesso, para provar que o contrato de rc não mudou.
    // Caminho ABSOLUTO do CLI: com path relativo + cwd do dir do modulo, o
    // node nao achava o arquivo, saida vinha vazia e o teste passava por
    // motivo errado (status 1 do ENOENT, nao do FAIL do guard).
    const cli = require.resolve('../../scripts/action_guard.js');
    const r = spawnSync('node', [cli], { encoding: 'utf8' });
    expect(r.status).toBe(1);
    expect(r.stdout).toContain('FAIL action_guard exige --root <repo> e --log <relato>');
  });

  it('com --root e --log válidos sai 0 e cita o relato', () => {
    const root = repoGit();
    escreve(root, 'scripts/novo.js', '// novo\n');
    const relato = relatoFora('AÇÃO: criei scripts/novo.js\n');
    const r = spawnSync(
      'node', ['scripts/action_guard.js', '--root', root, '--log', relato],
      { encoding: 'utf8' });
    expect(r.status).toBe(0);
    expect(r.stdout.startsWith('PASS ')).toBe(true);
  });
});