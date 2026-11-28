#!/usr/bin/env bash
# SessionStart: o gdrive: do rclone precisa de troca ou de renovação nesta máquina?
#
# Por que existe (28/11/2026). A outra máquina ainda usa o identificador compartilhado, que o
# Google vai desligar em 2026, e o token emitido enquanto o app estava em modo de teste vence
# em 7 dias. O app foi publicado no mesmo dia, e daí em diante a autorização não vence: o
# gancho só fala até cada máquina trocar o identificador e autorizar uma vez depois disso.
# O Daniel pediu que isso ficasse programado. Este gancho não usa a rede nem muda nada: chama `scripts/rclone_gdrive.sh
# verificar`, que lê o rclone.conf e a data da última autorização, e só fala quando há o que
# fazer. Tudo certo, ou rclone ausente, é silêncio. Falha nunca derruba a sessão.

INPUT=$(cat 2>/dev/null)
SOURCE=$(printf '%s' "$INPUT" | jq -r '.source // "startup"' 2>/dev/null)
case "$SOURCE" in
  startup|resume) ;;
  *) exit 0 ;;
esac

MSG=$(timeout 5 "$HOME/.claude/scripts/rclone_gdrive.sh" verificar 2>/dev/null)
[ -n "$MSG" ] || exit 0
jq -n --arg m "$MSG" \
  '{systemMessage: $m, hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: ($m + " A autorização abre o navegador e pede um clique do Daniel: diga a ele o comando, para rodar no terminal; não rode por ele.")}}'
exit 0
