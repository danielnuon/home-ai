#!/bin/sh
# Fetches what the sandbox image needs to check Brain's front end: Node and the web packages for
# Linux, exactly as pnpm-lock.yaml pins them. Run it on the Mac before `docker build`, which has no
# network. No package's install script runs, here or in the image.
# Usage: prepare_web.sh <repository> <image folder>
set -eu

NODE=22.24.0
PNPM=10.28.0
REPO=$1
OUT=$2/web
ARCH=${WEB_ARCH:-arm64}
WEB="$REPO/src/control_center/web"

rm -rf "$OUT"
mkdir -p "$OUT/node"
cd "$OUT"
file="node-v$NODE-linux-$ARCH.tar.gz"
curl -fsSL -o "$file" "https://nodejs.org/dist/v$NODE/$file"
curl -fsSL "https://nodejs.org/dist/v$NODE/SHASUMS256.txt" | grep " $file\$" >sums
if command -v shasum >/dev/null; then shasum -a 256 -c sums; else sha256sum -c sums; fi
tar -xzf "$file" -C node --strip-components 1 "node-v$NODE-linux-$ARCH/bin/node" \
  "node-v$NODE-linux-$ARCH/LICENSE"
rm "$file" sums

cp "$WEB/package.json" "$WEB/pnpm-lock.yaml" "$WEB/pnpm-workspace.yaml" .
[ "$ARCH" = x64 ] && cpu=x64 || cpu=arm64
npx --yes "pnpm@$PNPM" install --frozen-lockfile --ignore-scripts \
  --os=linux --cpu="$cpu" --libc=glibc --package-import-method=copy
rm -f package.json pnpm-workspace.yaml
echo "ready: $OUT"
