#!/usr/bin/env bash
# publicar_npm.sh — fluxo CORRETO de publicação npm para ESTA conta (safm).
#
# ERRO QUE ISTO PREVINE (13/12/2026, medido): `npm publish` direto morre com
# E_STAGE_REQUIRED ("This token can only publish to a staging area"). A conta
# usa PUBLICAÇÃO EM 2 TEMPOS do npm: a versão vai para um STAGING e só vira
# pública com a APROVAÇÃO do dono (2FA). Ninguém aprova porque o stage nunca
# foi publicado — e o dono não vê NADA para liberar no site.
#
# Uso:
#   scripts/publicar_npm.sh            # gate + stage + instruções de aprovação
#   scripts/publicar_npm.sh --dry-run  # gate + tarball sem tocar no registry
#
# A aprovação final é SEMPRE do dono (2FA), de uma destas formas:
#   a) npm stage approve <stage-id> --otp <código-do-autenticador>
#   b) npmjs.com -> avatar -> Packages -> <pacote> -> versão staged -> approve
set -euo pipefail
cd "$(dirname "$0")/.."

VERSAO=$(node -p "require('./package.json').version")
NOME=$(node -p "require('./package.json').name")
echo "== ${NOME}@${VERSAO} — publicação npm em 2 tempos (stage -> aprovação) =="

# 1) GATE: a suíte completa tem de estar verde ANTES de publicar (regra do dono).
# MEDIDO 15/12/2026: este script chamava `python3` do PATH, que no ambiente do
# gateway NAO tem pytest — o gate abortava com "No module named pytest" sendo
# que a suíte passa 391/391 num venv do host. Falso-vermelho trava publicação.
# Cura: escolher o primeiro interpretador que REALMENTE tem pytest.
PY_GATE=""
for cand in "$(command -v python3)" \
            /home/samuel/.hermes/installs/*/environments/*/venv/bin/python \
            .venv/bin/python venv/bin/python; do
  [ -x "$cand" ] || continue
  if "$cand" -c "import pytest" >/dev/null 2>&1; then PY_GATE="$cand"; break; fi
done
[ -n "$PY_GATE" ] || { echo "🔴 nenhum interpretador com pytest encontrado — publicação abortada"; exit 1; }
echo "[1/4] suíte pytest (${PY_GATE})..."
"$PY_GATE" -m pytest tests/ -q -p no:cacheprovider \
  || { echo "🔴 suíte vermelha — publicação abortada"; exit 1; }

# 2) Tarball validado (sem surpresa de arquivos).
echo "[2/4] tarball (dry-run)..."
npm publish --dry-run > /tmp/atl-dryrun.log 2>&1 \
  || { echo "🔴 dry-run falhou — ver /tmp/atl-dryrun.log"; exit 1; }
grep -E "package size|total files" /tmp/atl-dryrun.log || true

# 3) STAGE (nunca `npm publish` direto — E_STAGE_REQUIRED é o erro a evitar).
if [ "${1:-}" = "--dry-run" ]; then
  echo "[3/4] --dry-run: stage NÃO executado. Fluxo real: npm stage publish"
  exit 0
fi
echo "[3/4] npm stage publish..."
STAGE_OUT=$(npm stage publish 2>&1)
echo "$STAGE_OUT" | tail -3
STAGE_ID=$(echo "$STAGE_OUT" | grep -oE 'staged with id [0-9a-f-]+' | grep -oE '[0-9a-f-]{36}')
[ -n "$STAGE_ID" ] || { echo "🔴 stage id não capturado — ver a saída acima"; exit 1; }

# 4) Aprovação do DONO (nunca automatizada — 2FA é do dono).
cat <<FIM

✅ ${NOME}@${VERSAO} EM STAGING (id: ${STAGE_ID})

APROVAÇÃO (só o dono, com o 2FA):
  npm stage approve ${STAGE_ID} --otp <código-do-autenticador>
  ...ou: npmjs.com -> avatar -> Packages -> ${NOME} -> versão staged -> approve

Confirmação depois de aprovar:
  npm view ${NOME} version     # deve mostrar ${VERSAO}
FIM
