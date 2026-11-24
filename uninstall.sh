#!/bin/sh
# Removes NHSV: the program, its replays, the zsh hook and the nhsv command. Keeps ~/.config/nhsv.
set -eu

DATA="${XDG_DATA_HOME:-$HOME/.local/share}/nhsv"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/nhsv"
BIN="$HOME/.local/bin"
ZSHRC="${ZDOTDIR:-$HOME}/.zshrc"

if [ -f "$ZSHRC" ] && grep -q '^# >>> nhsv >>>$' "$ZSHRC"; then
    cp "$ZSHRC" "$ZSHRC.bak-nhsv"
    sed '/^# >>> nhsv >>>$/,/^# <<< nhsv <<<$/d' "$ZSHRC.bak-nhsv" >"$ZSHRC"
    echo "nhsv: removed the hook from $ZSHRC (backup: $ZSHRC.bak-nhsv)"
fi
if [ -L "$BIN/nhsv" ] && [ "$(readlink "$BIN/nhsv")" = "$DATA/app/bin/nhsv" ]; then
    rm -f "$BIN/nhsv"
fi
R="$DATA/replays"
if [ -f "$R/.manifest" ]; then
    while IFS= read -r f; do rm -f "$R/$f"; done <"$R/.manifest"
    rm -f "$R/.manifest" "$R/.release"
    rmdir "$R" 2>/dev/null || true
fi
rm -rf "$DATA/app" "$STATE"
rmdir "$DATA" 2>/dev/null || true
echo "nhsv: uninstalled (settings in ~/.config/nhsv are kept). Open a new terminal to drop the hook."
