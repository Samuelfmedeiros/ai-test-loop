# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Versionamento: [SemVer](https://semver.org/lang/pt-BR/).

## [1.5.3] — 2026-12-15

### Adicionado

- **Guarda de regressão do pin do runner** (`tests/test_runner_pin_integracao.py` e
  `tests/js/cobertura_requeremain.test.ts`): o hash js do runner e a exigência de
  cobertura vitest voltarem a ser medidos a cada rodada.

### Corrigido

- **Cobertura vitest volta a ser medida** (`vitest.config.mts`, carregamento ESM).
- **Falso-positivo de segredo no `hygiene_guard`** (campanha Roger 15/12):
  `senha='your-password'` em exemplo de README era marcado como segredo e
  derrubava a nota de repo limpo. Placeholder explícito agora é ignorado —
  scanner de verdade exige valor com cara de real.
- Gate do `publicar_npm.sh` escolhia `python3` do PATH (sem pytest no ambiente do
  gateway) e abortava com falso-vermelho; agora seleciona um interpretador que
  realmente tem pytest.

## [1.5.2] — 2026-12-15

### Corrigido

- **`probes/` dentro do tarball npm.** O campo `files` do package.json não incluía
  `probes/`: funcionava no repo local e quebrava em toda instalação nova
  (`require("../probes")` em `repo_probe.js`). Versões 1.4.0–1.5.1 publicadas
  estavam quebradas no caminho `--repo`; 11 erros e 0 notas desde o publish.
- **Convite do runner aponta para o pack pago.** O rodapé de `repo_probe.js`
  mandava para `/en/p/ai-test-loop` (página grátis); agora alinhado com o
  wrapper: `https://skills.seu.pet/p/pack-completo?utm_medium=rodape`.
- **Lixo fora do tarball.** `.npmignore` por diretório remove `__pycache__`,
  `*.pyc`, `*.bak-*`. Medido: 20 arquivos de lixo entravam no pacote; agora
  são 124,3 kB e 38 arquivos, todos de código.

## [1.5.1] — 2026-12-09

### Corrigido

- **Suíte estável após rodada com sessão concorrente.** O `--help` do CLI continua
  apontando para o passo pago do pack (contrato atual do teste), e a nota do
  projeto voltou a 100/100 no critic do Roger. Pacote preparado localmente para
  publicar; a publicação npm/PyPI segue bloqueada por OTP do dono.

## [1.5.0] — 2026-12-08

### Corrigido

- **Teto de evidencia por caractere, não só por linha.** A janela de saída era
  feita por LINHAS (`head` + `tail`): uma linha única gigante (stack minificado,
  dump de 20000+ caracteres) reconstituía o texto inteiro e o teto estourava —
  medido em 05/12/2026: 28103 caracteres contra `MAX_OUTPUT_CHARS=8000`. Agora o
  corte final é por caractere depois do slice por linha, então o teto vale em
  qualquer formato de saída, sem depender de quantas linhas ela tem.

### Adicionado

- **539 linhas de evidencia em 3 modulos unitarios** (`test_action_guard_units.py`,
  `test_bakeoff_units.py`, `test_loop_runner_units.py`): guarda de ação, bakeoff
  e o runner contra regressão. Suite completa: 388 passed.

## [1.4.0] — 2026-12-02

### Adicionado

- **Detecção automática em 3 camadas + registro de probes (`probes/`).** A
  reclamação medida: "para de me fazer configurar". Camadas: marcador de projeto
  → CONTEÚDO do código (projeto Unity versionado pela metade ainda é Unity) →
  comando que existe de verdade na máquina. Stack nova entra como ARQUIVO em
  `probes/`, não como edição do runner — `tests/test_probes.py` prova: arquivo
  novo aparece na varredura sozinho, projeto web não recebe guarda de jogo, e o
  espelho Node devolve a mesma lista de checks.
- **Pacote honesto (`probes/hygiene.py`).** Repo de stack desconhecida ganhava
  "nenhum teste automático encontrado" + exit 2. Agora recebe 6 checagens reais
  (README, licença, segredo versionado, `.env` versionado, caminho pessoal,
  `.gitignore`) e nota PARCIAL com o motivo — nunca verde falso, nunca "nada
  rodou". `hygiene_guard.{py,js}` recomputa em runtime: o probe decide o que
  emitir, a guarda dá o veredito.
- **Release critic (`scripts/release_critic.py`).** Prova ANTES de publicar o
  que já custou release: wheel com todos os `.py` (armadilha 14/11), instala e
  roda em venv limpo, npm sobrevive sem Python no PATH, `npm pack` com todos os
  `.js`, versão igual em npm e código, atribuição do README, cópias
  sincronizadas. Roda o `publica-py.sh --dry` canônico — buildar do repo
  publicaria o ESPELHO (armadilha nº1 da skill). 100/85 no estado atual.
- **Orçamento de build no `publica-py.sh`.** Medido: sem `uv` no host, o venv de
  build falhava CALADO e a publicação "passava" sem artefato. Agora cai para
  `python -m venv` e FALHA ALTO se nenhum dos dois existir.

### Corrigido

- **`GATE=inconclusive` com checks que rodaram e falharam.** O detector de "algo
  rodou" só olhava `N passed`; os guardas (`PASS x`/`FAIL x`, uma linha) rodavam,
  reprovavam, e o runner acusava ambiente. Corrigido nos dois runners.
- **Guarda de laço reprovava código correto** (`Time.frameCount` no nome do
  arquivo passava por freio) — correção da 1.3.0, agora coberta também no probe
  `jogo` e no aceite.
- **Paridade do rodapé**: probes, guardas e memorial espelhados em Node; teste
  de paridade cobra cada módulo novo.

### Proveno

- 236 asserts (`python3 tests/ -q`) + selftest Node + aceite do modo jogo com
  3 defeitos semeados e paridade Py/Node no SCORE.

## [1.3.0] — 2026-12-02

### Adicionado

- **Modo jogo (Unity/Godot-dotnet/C#).** Medido contra o Super Hero Royale do El Gato:
  um projeto Unity caia como "sem teste detectavel" e o modo rapido respondia *nada
  chegou a rodar* — o jogo, que e o caso onde a qualidade mais quebra, era o que o
  produto menos enxergava. `repo_probe` agora detecta a engine, emite `dotnet build`
  e testes EditMode quando existem, e guardas deterministicos que nao precisam do
  Editor instalado: `unity-project` (versao pinada), `unity-gitignore` (caches fora
  do git), `elprint-guard` (captura/log em `Update()` ou laco infinito sem freio — a
  assinatura do "El Print" que estourou o limite de tokens), `log-limpo` (excecao ou
  crash em `Logs/`) e `unity-untracked` (nada de cache versionado). Espelho Node com
  paridade cobrada por teste (`tests/test_game_project.py`).
- **Memorial de regressao (`--baseline`).** Falta que VOLTA vira gap bloqueante, nao
  desconto de ponto: "arrumei" do Claude e o braco bugado de novo no dia seguinte
  tinham o mesmo peso no relatorio. Saida `REGRESSOES: novas/recorrentes/corrigidas/
  em_aberto`; `--reset-baseline` zera o ciclo. Assinatura estavel (linha, tempo e
  contagem nao criam bug novo) — `tests/test_regression_paridade.py`.
- **Orcamento por rodada (`--budget-s`).** Teto de segundos; o que nao rodar no tempo
  entra em "nao deu para checar" e a nota sai parcial (`PARTIAL=`), nunca FAIL de
  ambiente. Paridade Py/Node.
- **Contrato de acao (`action_guard`, opt-in via `ATL_ACTION_LOG`).** Toda mudanca no
  repo tem de estar citada numa linha `ACAO:` do relato do worker — o caso "fechou o
  jogo sem falar". Falha lista o arquivo, nao aviso generico.
- **Cartao de vistoria (`--vistoria`).** Veredito em ate 10 linhas, pt-BR, sem
  jargao: nota, no maximo 3 itens de conserto por peso, regressao antes de tudo, e o
  que nao deu para verificar. `tests/test_vistoria_paridade.py`.
- **Bake-off (`scripts/bakeoff.py`, runner Python).** O mesmo teste, N construtores,
  placar por nota/gaps/tempo, com restauracao do repo entre eles — a disputa
  "Claude ou Grok" com regua em vez de torcida. Exige arvore limpa (recusa antes de
  apagar trabalho nao commitado; `--allow-dirty` e opt-in consciente). O runner Node
  AVISA que nao tem, em vez de fingir paridade.

### Corrigido

- **Cartao aprovava reprovado.** `"passed" if gate else ...` tratava a string
  `"failed"` como verdadeira: o cartao dizia APROVADO com nota 40. Cartao que aprova
  reprovado e pior que nao ter cartao — coberto por teste agora.
- **Guarda de laco reprovava codigo correto.** A evidencia de throttle era procurada
  na linha inteira da chamada; `CaptureScreenshot("shot-" + Time.frameCount + ".png")`
  menciona `Time.frameCount` no nome do arquivo e passava por ter freio. Agora o freio
  vale so fora da chamada — e o caso inverso (throttle a esquerda, na mesma linha)
  nao e mais escondido.
- **bake-off descartaria trabalho nao commitado** (`stash push` + `stash drop`).
  Restauracao passou a ser `checkout` + `clean`, com recusa explicita de arvore suja.

## [1.2.7] — 2026-11-17

### Corrigido

- **README em uma língua só.** O arquivo tinha a documentação em inglês e, depois de
  `## License`, uma segunda documentação em português no mesmo arquivo — quem lia em
  inglês caía em seções em português no meio da referência técnica. Agora `README.md`
  é inglês, `README.pt-BR.md` é português, com link entre os dois no topo.
- O exemplo de saída no README em inglês ganhou a nota de que o CLI imprime em pt-BR
  (é saída real, não tradução).

## [1.2.6] — 2026-11-17

### Corrigido

- **Sem argumento agora roda no projeto, em vez de imprimir a ajuda.** Medido no
  `orders.db` de produção: 48 instalações, 33 pediram `--help` e pararam, 26 delas com
  um único evento — viram a ajuda uma vez e nunca voltaram. Se o diretório atual tem
  marcador de projeto (`package.json`, `pyproject.toml`, `go.mod`, …), o CLI roda direto
  nele; senão mostra a ajuda como antes.
- **Convite do rodapé apontava para o produto grátis.** Ele mandava para
  `/p/ai-test-loop`, a mesma página que o usuário acabou de rodar, onde a oferta é
  "baixar grátis" — o que já estava no disco. Agora aponta para o pack completo, que é
  o próximo degrau real de quem rodou o motor.

## [1.2.3] — 2026-11-14

### Adicionado

- **Uma linha no fim do relatório apontando o pack.** Medido: 1284 downloads npm por
  semana e 28 cliques na loja em 30 dias, ou seja 2,2% dos que instalam visitam o site.
  Quem roda `npx` não abre README, então nunca descobre a versão paga. O convite imprime
  uma linha depois da nota, com UTM `cli/rodape`.

### Corrigido

- **Relatório legível morria com `KeyError: 'segredos'` no modo `--config`.** Nesse
  caminho o runner passa `achados={}` e as chaves da varredura de segurança não existem.
  Rodava todos os checks, calculava a nota e estourava antes de imprimir qualquer coisa.
  Agora usa `.get` e o relatório sai completo.

### Silêncio garantido

O convite não aparece em `CI`, `CONTINUOUS_INTEGRATION`, `BUILD_NUMBER`,
`GITHUB_ACTIONS`, `GITLAB_CI`, `JENKINS_URL`, `NO_COLOR` ou `ATL_NO_CTA=1`. Propaganda em
log de pipeline quebra contrato. Testado nas duas linguagens (Python e Node).

## [1.2.1] — 2026-11-13

### Corrigido

- **Chave de configuração com valor `null` aprovava tudo no runner JS.**
  `setdefault("threshold", 85)` (Python) e `if (cfg.threshold === undefined)` (JS)
  só cobrem chave **ausente**, não chave presente com valor nulo.
  - Python: `float(None)` → `TypeError` com traceback, exit 1, sem dizer qual chave.
  - JS: `Number(null) === 0`, então `score >= 0` era sempre verdadeiro e **o gate
    aprovava qualquer pontuação, inclusive zero**.

  Agora `threshold` e `max_rounds` nulos normalizam para o default nos dois runners.

### Adicionado

- `tests/test_config_null.py`: 3 contratos × 2 runners = 6 testes (sem estouro,
  check falhando reprova, `max_rounds` nulo usa default).

## [1.2.0] — 2026-10-16

### Adicionado

- `severity: "block"` por check: check bloqueante que falha → `GATE=blocked` e
  **exit 3**, distinto de `failed` (exit 1). `required: true` sem `severity` é
  recusado na carga da config.
- `config_fingerprint()`: SHA-256 de `threshold`, `max_rounds` e dos campos de
  cada check. Drift entre rodadas → `GATE=blocked`; `--approve <id>
  --approve-by Roger` re-baseia com snapshot.
- `runner_fingerprint()` (`{version, py_sha256, js_sha256}`) + `roger-runner-pin.py`
  para detectar runner alterado entre rodadas.
- Orçamento de rodadas monotônico: `round_no = max(prev+1, args.round)` — `--round 1`
  repetido não estende mais o limite.
- Anti-cheat: `strict_tests`, `allow_skipped`, `min_passed`, `junit_xml`
  autoritativo, `blocking_gaps`. Skip/xfail não conta como aprovado.
- Parser com fallback por caractere de progresso (`. s x X F E`) para o caso em
  que `pytest -q` não imprime sumário.
- Mutation testing do gate.

## [1.0.3]

### Corrigido

- Falso limpo em falha de scanner.

### Publicacao PyPI (14/11/2026)

- `scripts/publica-py.sh`: builda e publica o pacote CANONICO `ai-test-loop`.
  Antes nao existia script nem pyproject canonico commitado (a 1.1.3 foi publicada
  com o pyproject trocado na mao e restaurado depois), entao o repo nao
  reproduzia o que estava no PyPI.
- O script sincroniza os runners embutidos em `ai_test_loop/scripts/` e verifica
  a versao antes de subir.
- Corrigido no caminho: `gate_core.py` faltava no pacote e o comando instalado
  morria com `ModuleNotFoundError: No module named 'gate_core'` — bug que so
  apareceria para quem instalasse do PyPI.
