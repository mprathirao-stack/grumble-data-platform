#!/usr/bin/env bash
# Install Redpanda, the Kafka-compatible broker the change replay uses (#68), for this user only:
# no root, no Docker, nothing installed system-wide. Removing $GRUMBLE_STREAM_HOME removes it.
#
#   Redpanda 26.3.2   Kafka API broker   Redpanda Community Edition licence (not open source:
#                                        free to use, not to redistribute or modify; see
#                                        docs/streaming.md)
#
# The broker comes from Redpanda's own package repository as a .deb, checked against a pinned
# SHA-256 sum and unpacked here with dpkg -x, not installed. The package ships its own loader and
# libraries, so `grumble stream up` runs it through that loader (bundled lib/ld.so).
set -euo pipefail

HOME_DIR="${GRUMBLE_STREAM_HOME:-$HOME/.local/share/grumble/stream}"
POOL=https://linux.pkg.redpanda.com/apt/pool/redpanda-apt

case "$(uname -m)" in
  aarch64 | arm64)
    DEB=redpanda_26.3.2-1_arm64_6d7dda61d9e8dfc04624de3d582348ee.deb
    SHA=e6ec51b8f2a7d7a74e69d8a16797e0c7089887c7d95394133c4dd8cfc0a25119
    ;;
  x86_64)
    DEB=redpanda_26.3.2-1_amd64_42b037fe1b4574264b634b31db633606.deb
    SHA=5737129f0cc3b84fc722a0f5fee070f04225bfd53b89cbfc8a942de3293ace59
    ;;
  *) echo "no pinned build for $(uname -m)" >&2; exit 1 ;;
esac

if [[ -x "$HOME_DIR/redpanda/opt/redpanda/libexec/redpanda" ]]; then
  echo "redpanda: already installed"
  exit 0
fi
mkdir -p "$HOME_DIR"
work=$(mktemp -d)
curl -fsSL "$POOL/$DEB" -o "$work/redpanda.deb"
echo "$SHA  $work/redpanda.deb" | sha256sum --check --quiet
dpkg -x "$work/redpanda.deb" "$work/unpacked"
mkdir -p "$HOME_DIR/redpanda"
mv "$work/unpacked/opt" "$HOME_DIR/redpanda/opt"
rm -rf "$work"
echo "redpanda: installed in $HOME_DIR/redpanda"
