#!/usr/bin/env bash
# Install the three programs the local lakehouse runs (#66), for this user only: no root, no
# Docker, nothing installed system-wide. Removing $GRUMBLE_LAKEHOUSE_HOME removes them.
#
#   SeaweedFS 4.58   object storage with an S3 API          Apache 2.0, one Go binary
#   Lakekeeper 0.15.3 Iceberg REST catalog                  Apache 2.0, one Rust binary
#   PostgreSQL 15+   Lakekeeper's own database               PostgreSQL licence
#
# SeaweedFS and Lakekeeper come from their GitHub releases, checked against pinned SHA-256 sums.
# Postgres: an installed 15 or later is used if found (CI's Ubuntu image has one); otherwise
# Ubuntu's own 16 package is downloaded with apt-get download and unpacked here with dpkg -x, not
# installed.
set -euo pipefail

HOME_DIR="${GRUMBLE_LAKEHOUSE_HOME:-$HOME/.local/share/grumble/lakehouse}"
BIN="$HOME_DIR/bin"
mkdir -p "$BIN"

case "$(uname -m)" in
  aarch64 | arm64)
    WEED_ASSET=linux_arm64.tar.gz
    WEED_SHA=b9fc4cc129c76422b05bb78e3604c5e1df6c8ef3611f3a32e9d1f53762f94a1f
    LK_ASSET=lakekeeper-aarch64-unknown-linux-gnu.tar.gz
    LK_SHA=994f312beea51817bb61e931e190f8870bb0471eb44ab07c9878be0eb80e45ba
    ;;
  x86_64)
    WEED_ASSET=linux_amd64.tar.gz
    WEED_SHA=3cb3b788cd8fee3405599af32ac06a47f19d9087b4beed57239befe765f2b7d7
    LK_ASSET=lakekeeper-x86_64-unknown-linux-gnu.tar.gz
    LK_SHA=86fb47407709dcd8950b44061836a2ed1fd21880fbfcfaf51dd493820cd46783
    ;;
  *) echo "no pinned build for $(uname -m)" >&2; exit 1 ;;
esac

# fetch <url> <sha256> <binary name>: download, check, unpack only that binary into $BIN
fetch() {
  local url=$1 sha=$2 name=$3 work
  if [[ -x "$BIN/$name" ]]; then echo "$name: already installed"; return; fi
  work=$(mktemp -d)
  curl -fsSL "$url" -o "$work/archive.tar.gz"
  echo "$sha  $work/archive.tar.gz" | sha256sum --check --quiet
  tar -xzf "$work/archive.tar.gz" -C "$work" "$name"
  mv "$work/$name" "$BIN/$name"
  rm -rf "$work"
  echo "$name: installed"
}

fetch "https://github.com/seaweedfs/seaweedfs/releases/download/4.58/$WEED_ASSET" "$WEED_SHA" weed
fetch "https://github.com/lakekeeper/lakekeeper/releases/download/v0.15.3/$LK_ASSET" "$LK_SHA" lakekeeper

# Postgres: an installed 15 or later, else Ubuntu's 16 package unpacked here
installed=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1 || true)
if [[ -x "${GRUMBLE_PG_BIN:-}/pg_ctl" ]]; then
  echo "postgres: using $GRUMBLE_PG_BIN"
elif [[ -n "$installed" && -x "$installed/pg_ctl" ]] \
  && (( $(basename "$(dirname "$installed")") >= 15 )); then
  echo "postgres: using the installed $(basename "$(dirname "$installed")")"
elif [[ -x "$HOME_DIR/postgres/usr/lib/postgresql/16/bin/pg_ctl" ]]; then
  echo "postgres: already unpacked"
else
  command -v apt-get >/dev/null || { echo "no Postgres 16 found; set GRUMBLE_PG_BIN" >&2; exit 1; }
  work=$(mktemp -d)
  (cd "$work" && apt-get download postgresql-16 postgresql-client-16 libpq5 >/dev/null)
  for deb in "$work"/*.deb; do dpkg -x "$deb" "$HOME_DIR/postgres"; done
  rm -rf "$work"
  echo "postgres: unpacked Ubuntu's postgresql-16 package"
fi
