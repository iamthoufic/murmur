#!/usr/bin/env sh
# Starts Murmur on Linux (and macOS from a terminal). Keep this window open while you use it.
cd "$(dirname "$0")" || exit 1
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
    exec "$py" app/server.py "$@"
  fi
done
echo "Murmur needs Python 3.9 or newer, which is free."
echo
echo "  Ubuntu, Debian, Mint:  sudo apt install python3"
echo "  Fedora:                sudo dnf install python3"
echo "  Arch:                  sudo pacman -S python"
echo "  macOS:                 xcode-select --install   (or python.org/downloads)"
echo
echo "Then run ./start-murmur.sh again."
exit 1
