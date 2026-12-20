#!/bin/sh
# Double-click to start Murmur on a Mac. Keep this window open while you use it; close it to stop.
cd "$(dirname "$0")" || exit 1
if python3 -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
  exec sh ./start-murmur.sh
fi
echo "Murmur needs Python 3. macOS will offer to install Apple's command line tools, which include it."
xcode-select --install 2>/dev/null
echo "When that has finished, double-click Start Murmur.command again."
read -r _
