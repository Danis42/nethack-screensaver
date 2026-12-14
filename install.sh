#!/bin/sh
# NHSV installer: a NetHack screensaver for the terminal that replays recorded human games.
#   curl -fsSL https://raw.githubusercontent.com/Danis42/nethack-screensaver/main/install.sh | sh
# Installs into ~/.local (no root, no package manager). Run it again to update.
# Options (environment): NHSV_NO_HOOK=1 skips the ~/.zshrc line.
set -eu

VERSION="v1.0.0"
REPO="https://github.com/Danis42/nethack-screensaver"
REPLAYS="nhsv-replays-v1.tar"
REPLAYS_SHA256="e53ed013f5336afe30a715059b4580097ee72978b435e8363a31108000c9a2bb"
SOURCE_URL="${NHSV_SOURCE_URL:-$REPO/archive/refs/tags/$VERSION.tar.gz}"  # overrides for testing
RELEASE_URL="${NHSV_RELEASE_URL:-$REPO/releases/download/$VERSION}"

DATA="${XDG_DATA_HOME:-$HOME/.local/share}/nhsv"
APP="$DATA/app"
BIN="$HOME/.local/bin"
ZSHRC="${ZDOTDIR:-$HOME}/.zshrc"

say() { printf '%s\n' "nhsv: $*"; }
die() { printf '%s\n' "nhsv: $*" >&2; exit 1; }

fetch() {  # url file
    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 3 --progress-bar -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -q --show-progress -O "$2" "$1"
    else
        die "needs curl or wget"
    fi
}

[ "$(uname -s)" = Linux ] || say "warning: only tested on Linux"
PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "needs python3 (3.11 or newer)"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "needs Python 3.11 or newer, found $("$PY" -V 2>&1)"
command -v bash >/dev/null 2>&1 || die "needs bash"
command -v tar >/dev/null 2>&1 || die "needs tar"
command -v sha256sum >/dev/null 2>&1 || die "needs sha256sum (coreutils)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DATA" "$BIN"

# 1. Program: from this checkout if the script runs inside one, otherwise the release source.
HERE="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/nhsv/player.py" ] && [ -f "$HERE/bin/nhsv" ]; then
    SRC="$HERE"
else
    say "downloading NHSV $VERSION"
    fetch "$SOURCE_URL" "$TMP/src.tar.gz"
    mkdir "$TMP/src"
    tar -xzf "$TMP/src.tar.gz" -C "$TMP/src" --strip-components=1
    SRC="$TMP/src"
fi
rm -rf "$APP.new"
mkdir -p "$APP.new"
cp -R "$SRC/nhsv" "$SRC/bin" "$SRC/zsh" "$SRC/uninstall.sh" "$SRC/LICENSE" "$APP.new/"
find "$APP.new" -name __pycache__ -prune -exec rm -rf {} +
chmod +x "$APP.new/bin/nhsv" "$APP.new/uninstall.sh"
rm -rf "$APP"
mv "$APP.new" "$APP"
ln -sf "$APP/bin/nhsv" "$BIN/nhsv"
say "program installed in $APP"

# 2. Replays (about 105 MB), only when this release's set is not there yet.
R="$DATA/replays"
if [ "$(cat "$R/.release" 2>/dev/null || true)" = "$REPLAYS_SHA256" ]; then
    say "replays are up to date"
else
    say "downloading the replays (about 105 MB)"
    fetch "$RELEASE_URL/$REPLAYS" "$TMP/$REPLAYS"
    echo "$REPLAYS_SHA256  $TMP/$REPLAYS" | sha256sum -c --quiet - || die "replay download is damaged, try again"
    mkdir "$TMP/replays"
    tar -xf "$TMP/$REPLAYS" -C "$TMP/replays"
    mkdir -p "$R"
    if [ -f "$R/.manifest" ]; then  # remove the previous release's replays, keep anything else
        while IFS= read -r f; do rm -f "$R/$f"; done <"$R/.manifest"
    fi
    (cd "$TMP/replays" && ls -- *.nhsv) >"$TMP/manifest"
    mv "$TMP"/replays/*.nhsv "$R/"
    mv "$TMP/manifest" "$R/.manifest"
    echo "$REPLAYS_SHA256" >"$R/.release"
    say "$(wc -l <"$R/.manifest") replays installed in $R"
fi

# 3. Start after idle time at the zsh prompt.
LINE="source \"$APP/zsh/nhsv.zsh\""
if [ "${NHSV_NO_HOOK:-}" = 1 ]; then
    say "skipped the zsh hook (NHSV_NO_HOOK=1)"
elif grep -qF "$LINE" "$ZSHRC" 2>/dev/null; then
    say "zsh hook already in $ZSHRC"
elif [ -f "$ZSHRC" ] || [ "$(basename "${SHELL:-}")" = zsh ]; then
    printf '\n# >>> nhsv >>>\n%s\n# <<< nhsv <<<\n' "$LINE" >>"$ZSHRC"
    say "added the zsh hook to $ZSHRC (starts after 5 minutes idle; NHSV_IDLE=seconds to change)"
else
    say "no ~/.zshrc: the idle start needs zsh. You can still run 'nhsv' by hand."
fi

case ":$PATH:" in
    *":$BIN:"*) ;;
    *) say "note: $BIN is not on your PATH; add it, or run $BIN/nhsv" ;;
esac
say "done. Try it now: nhsv   (p pauses, arrows step while paused, any other key exits)"
