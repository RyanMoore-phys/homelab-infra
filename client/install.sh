#!/bin/sh
# Install `ai`, the homelab's local AI from a terminal (homelab-infra ADR-0014), for
# this user. On a new machine that is already on the tailnet:
#
#   curl -fsSLO https://raw.githubusercontent.com/RyanMoore-phys/homelab-infra/main/client/install.sh
#   sh install.sh --host LOGIN@GATEWAY --key
#
#   --host LOGIN@GATEWAY  how this machine reaches the gateway over SSH (default: main)
#   --key                 make ~/.ssh/homelab-ai, a key for the AI alone, and print the
#                         entry that lets it in (the gateway's owner adds it and applies)
#
# It installs one file, ~/.local/share/homelab-ai/ai, linked as ~/.local/bin/ai; puts
# ~/.local/bin on PATH in your shell's start file if it is missing (a copy of that file
# is kept beside it); writes ~/.config/homelab-ai/env; then tries `ai list`.
# Needs Python 3.9 or later, ssh and curl; never sudo. Run it again to upgrade.
set -eu

SOURCE=${AI_SOURCE:-https://raw.githubusercontent.com/RyanMoore-phys/homelab-infra/main/client}
HOST=main
KEY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --host) HOST=${2:?--host needs LOGIN@GATEWAY}; shift 2 ;;
    --key) KEY=1; shift ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "install.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
need() { command -v "$1" > /dev/null 2>&1 || { say "install.sh: $1 is needed ($2)" >&2; exit 1; }; }
need python3 "Python 3.9 or later"
need ssh "OpenSSH"
need curl "curl"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
  || { say "install.sh: python3 is older than 3.9" >&2; exit 1; }

DIR="$HOME/.local/share/homelab-ai"
BIN="$HOME/.local/bin"
CONF="$HOME/.config/homelab-ai"
mkdir -p "$DIR" "$BIN" "$CONF"
chmod 700 "$CONF"

# The one file; it must be Python before it replaces anything.
tmp=$(mktemp "$DIR/.ai.XXXXXX")
trap 'rm -f "$tmp"' EXIT
curl -fsSL "$SOURCE/homelab_ai.py" -o "$tmp"
python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$tmp"
chmod 755 "$tmp"
mv "$tmp" "$DIR/ai"
ln -sf "$DIR/ai" "$BIN/ai"
say "installed $("$DIR/ai" --version) as $BIN/ai"

# ~/.local/bin on PATH, for new terminals.
case ":$PATH:" in
  *":$BIN:"*) ;;
  *)
    case "$(basename "${SHELL:-sh}")" in
      zsh) rc="$HOME/.zshrc" ;;
      bash) if [ "$(uname)" = Darwin ]; then rc="$HOME/.bash_profile"; else rc="$HOME/.bashrc"; fi ;;
      *) rc="$HOME/.profile" ;;
    esac
    if ! grep -qs '\.local/bin' "$rc"; then
      [ -f "$rc" ] && cp -p "$rc" "$rc.bak-homelab-ai"
      # shellcheck disable=SC2016  # written literally, expanded by the shell later
      printf '\n# ai, the homelab local AI (homelab-infra)\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc"
      say "added ~/.local/bin to PATH in $rc; open a new terminal (or: . $rc)"
    fi ;;
esac

# A key for the AI alone: with it, this machine can reach the AI and nothing else.
if [ "$KEY" = 1 ] && [ ! -f "$HOME/.ssh/homelab-ai" ]; then
  mkdir -p "$HOME/.ssh"
  chmod 700 "$HOME/.ssh"
  ssh-keygen -q -t ed25519 -N '' -C "homelab-ai $(hostname | cut -d. -f1)" -f "$HOME/.ssh/homelab-ai"
fi

umask 077
{
  say "# ai: the homelab local AI (homelab-infra ADR-0014). Written by install.sh."
  say "AI_HOST=$HOST"
  if [ -f "$HOME/.ssh/homelab-ai" ]; then say "AI_SSH_KEY=$HOME/.ssh/homelab-ai"; fi
} > "$CONF/env"

if [ -f "$HOME/.ssh/homelab-ai.pub" ]; then
  say ""
  say "To let this machine in, add this to the gateway's authorized_keys in the private"
  say "inventory (homelab-infra), then: make check LIMIT=<gateway> && make apply LIMIT=<gateway>"
  python3 -I - "${HOST%@*}" "$HOME/.ssh/homelab-ai.pub" <<'PY'
import json
import re
import sys
from pathlib import Path

user, path = sys.argv[1:]
# Accept the key made by --key. A device's comment is not enrollment data.
lines = Path(path).read_text(encoding="utf-8").splitlines()
if len(lines) != 1:
    sys.exit("install.sh: expected one Ed25519 public key in homelab-ai.pub")
match = re.fullmatch(r"ssh-ed25519[ \t]+([A-Za-z0-9+/]+={0,2})(?:[ \t].*)?", lines[0])
if match is None:
    sys.exit("install.sh: expected one Ed25519 public key in homelab-ai.pub")

print(f"  - user: {json.dumps(user)}")
print(f"    key: {json.dumps('ssh-ed25519 ' + match[1])}")
print("    command: /usr/local/bin/homelab-ai-bridge")
PY
fi

say ""
if "$BIN/ai" list; then
  say ""
  say "Ready. In a folder: ai <model> (ai --help for more)."
else
  say ""
  say "ai is installed but cannot reach the AI yet: is this machine on the tailnet, and is"
  say "its key on the gateway (above)? Then try: ai list"
fi
