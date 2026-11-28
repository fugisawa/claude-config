#!/usr/bin/env bash
# O remoto `gdrive:` do rclone com o identificador de cliente PRÓPRIO, nas duas máquinas.
#
# Por que existe (28/11/2026). O rclone avisava a cada comando que o identificador de cliente
# compartilhado do Google Drive será desligado em 2026, e o Daniel criou o seu (projeto
# `rclone-daniel` no Google Cloud, cliente OAuth do tipo Desktop app). Ficaram dois trabalhos
# que ninguém lembraria sozinho, e o pedido foi "deixa programado":
#
#   1. TROCAR o identificador na outra máquina, porque o rclone.conf não passa pelo git;
#   2. RENOVAR a autorização a cada 7 dias, porque o app estava em modo de teste, e o Google
#      derruba o token de app em teste depois de uma semana.
#
# O app foi PUBLICADO ("In production") em 28/11/2026, às 19h54, com a página inicial e a de
# privacidade em fugisawa.github.io, que o Google passou a exigir para publicar. Daí em diante o
# token não vence mais; mas o token emitido ANTES da publicação continua com o prazo de 7 dias, e
# só uma nova autorização o troca. Por isso a conferência compara a data da última autorização
# com PUBLICADO_EM: autorização posterior é silêncio, anterior pede uma reautorização (uma vez).
#
# Autorizar exige o navegador e um clique do Daniel; isso nenhum script faz por ele. O que se
# programa é o resto: lembrar na hora certa (o gancho `hooks/rclone-gdrive-check.sh`, no início
# de cada sessão) e reduzir o trabalho a um comando.
#
# O ID e a chave NUNCA vão para o git. Moram no `~/.ai_env` (fora de qualquer repositório,
# permissão 600), como RCLONE_GDRIVE_CLIENT_ID e RCLONE_GDRIVE_CLIENT_SECRET, e o
# `scripts/empacotar_para_outra_maquina.sh` já leva esse arquivo. A data da última autorização
# fica em ~/.config/rclone/gdrive-autorizado-em, uma por máquina.
#
# Uso:
#   rclone_gdrive.sh verificar   # sem rede; imprime o que fazer, ou nada se está tudo certo
#   rclone_gdrive.sh trocar      # põe o identificador próprio no gdrive: e autoriza
#   rclone_gdrive.sh autorizar   # renova a autorização (com o app publicado, uma vez por máquina)
#   rclone_gdrive.sh guardar     # copia o ID e a chave do rclone.conf para o ~/.ai_env
#
# Nas perguntas do rclone: "Use web browser…?" → y; "Shared Drive (Team Drive)?" → n.

set -u
REMOTO=gdrive
MARCA="$HOME/.config/rclone/gdrive-autorizado-em"
AI_ENV="$HOME/.ai_env"
VALIDADE_DIAS=7
PUBLICADO_EM="2026-11-28T19:54:00-03:00"   # o app saiu do modo de teste

tem_remoto() {
  command -v rclone >/dev/null 2>&1 && rclone listremotes 2>/dev/null | grep -qx "$REMOTO:"
}

campo() {  # $1 = nome do campo no bloco [gdrive] do rclone.conf
  local conf
  conf=$(rclone config file 2>/dev/null | tail -1)
  [ -f "$conf" ] || return 0
  awk -v alvo="$1" -v sec="[$REMOTO]" '
    $0 == sec {dentro=1; next}
    /^\[/ {dentro=0}
    dentro {
      i = index($0, " = ")
      if (i > 0 && substr($0, 1, i-1) == alvo) { print substr($0, i+3); exit }
    }' "$conf"
}

usa_proprio() {
  [[ "$(campo client_id)" =~ ^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$ ]]
}

dias_desde_autorizacao() {  # imprime os dias inteiros, ou nada se a marca não existe
  [ -f "$MARCA" ] || return 0
  local quando agora
  quando=$(date -d "$(cat "$MARCA")" +%s 2>/dev/null) || return 0
  agora=$(date +%s)
  echo $(( (agora - quando) / 86400 ))
}

marcar() {
  mkdir -p "$(dirname "$MARCA")"
  date -Iseconds > "$MARCA"
}

carregar_credencial() {
  # shellcheck disable=SC1090
  [ -f "$AI_ENV" ] && . "$AI_ENV"
  ID=${RCLONE_GDRIVE_CLIENT_ID:-}
  SECRET=${RCLONE_GDRIVE_CLIENT_SECRET:-}
}

gravar_no_ai_env() {  # $1 = ID · $2 = chave; substitui as linhas antigas, se houver
  touch "$AI_ENV" && chmod 600 "$AI_ENV"
  local tmp
  tmp=$(mktemp)
  grep -v -E '^(export )?RCLONE_GDRIVE_CLIENT_(ID|SECRET)=' "$AI_ENV" > "$tmp" || true
  printf 'export RCLONE_GDRIVE_CLIENT_ID=%q\nexport RCLONE_GDRIVE_CLIENT_SECRET=%q\n' "$1" "$2" >> "$tmp"
  cat "$tmp" > "$AI_ENV" && rm -f "$tmp"
}

verificar() {
  tem_remoto || return 0
  if ! usa_proprio; then
    echo "rclone: o remoto gdrive: desta máquina ainda usa o identificador compartilhado do Google, que será desligado em 2026. No terminal: ~/.claude/scripts/rclone_gdrive.sh trocar"
    return 0
  fi
  local dias quando publicado
  dias=$(dias_desde_autorizacao)
  if [ -z "$dias" ]; then
    echo "rclone: não há registro de quando o gdrive: desta máquina foi autorizado. Autorize uma vez, para o token do app publicado, que não vence: ~/.claude/scripts/rclone_gdrive.sh autorizar"
    return 0
  fi
  quando=$(date -d "$(cat "$MARCA")" +%s 2>/dev/null)
  publicado=$(date -d "$PUBLICADO_EM" +%s)
  if [ "$quando" -ge "$publicado" ]; then
    return 0   # token do app publicado: não vence
  fi
  # token emitido em modo de teste: vale 7 dias, e a reautorização o troca pelo definitivo
  if [ "$dias" -ge "$VALIDADE_DIAS" ]; then
    echo "rclone: a autorização do gdrive: venceu (há $dias dias); o Drive não responde até renovar. No terminal: ~/.claude/scripts/rclone_gdrive.sh autorizar"
  else
    echo "rclone: o app do gdrive: foi publicado, mas o token desta máquina é de antes da publicação e vence em $((VALIDADE_DIAS - dias)) dia(s). Uma reautorização o troca por um que não vence: ~/.claude/scripts/rclone_gdrive.sh autorizar"
  fi
}

trocar() {
  tem_remoto || { echo "rclone: não há remoto $REMOTO: nesta máquina; crie-o com 'rclone config'." >&2; exit 1; }
  carregar_credencial
  if [ -z "$ID" ] || [ -z "$SECRET" ]; then
    echo "O ID e a chave não estão no ~/.ai_env. Copie-os de Google Cloud › projeto rclone-daniel › Google Auth Platform › Clients."
    read -rp "Client ID: " ID
    read -rp "Client secret: " SECRET
    [ -n "$ID" ] && [ -n "$SECRET" ] || { echo "Nada colado; nada mudou." >&2; exit 1; }
    gravar_no_ai_env "$ID" "$SECRET"
    echo "Guardados no ~/.ai_env, para a próxima máquina."
  fi
  echo 'Responda "n" à pergunta sobre Shared Drive (Team Drive).'
  rclone config update "$REMOTO" client_id "$ID" client_secret "$SECRET" || exit 1
  usa_proprio && marcar && echo "Pronto: identificador próprio e autorização registrada em $(cat "$MARCA")."
}

autorizar() {
  tem_remoto || { echo "rclone: não há remoto $REMOTO: nesta máquina." >&2; exit 1; }
  usa_proprio || { echo "Esta máquina ainda usa o identificador compartilhado; rode primeiro: $0 trocar" >&2; exit 1; }
  echo 'Responda: "y" (trocar o token), "y" (usar o navegador) e "n" (Shared Drive).'
  rclone config reconnect "$REMOTO:" || exit 1
  if timeout 60 rclone lsf "$REMOTO:" --dirs-only --max-depth 1 >/dev/null 2>&1; then
    marcar && echo "Pronto: o Drive responde, e a autorização foi registrada em $(cat "$MARCA")."
  else
    echo "O Drive não respondeu depois da autorização; a data não foi registrada." >&2
    exit 1
  fi
}

guardar() {
  tem_remoto && usa_proprio || { echo "Esta máquina não tem o identificador próprio no gdrive:." >&2; exit 1; }
  gravar_no_ai_env "$(campo client_id)" "$(campo client_secret)"
  echo "O ID e a chave do gdrive: estão no ~/.ai_env (permissão 600, fora do git)."
}

case "${1:-}" in
  verificar) verificar ;;
  trocar)    trocar ;;
  autorizar) autorizar ;;
  guardar)   guardar ;;
  *) sed -n '2,/^set -u/p' "$0" | sed 's/^# \{0,1\}//' | head -n -1; exit 2 ;;
esac
