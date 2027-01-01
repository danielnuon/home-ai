#!/bin/sh
# Fetches what the sandbox image needs to check Brain's front end: Node and the web packages for
# Linux, exactly as pnpm-lock.yaml pins them. Run it on the Mac before `docker build`, which has no
# network. No package's install script runs, here or in the image.
# Usage: prepare_web.sh <repository> <image folder>
set -eu
# The image's user is not the one who runs this, so what is written here must be readable by all.
umask 022

NODE=22.24.0
# From https://nodejs.org/dist/v22.24.0/SHASUMS256.txt, written here so that a swapped download is
# caught too. Change both together with NODE.
SHA_arm64=c43161714546e5d65752727747aa2cec49248b03429bc26d406a8c1b097cee85
SHA_x64=041b90ba23e6cdf953295aa9eb437e4eba1e161eb492d52b63c1860ae428a463
PNPM=10.28.0
REPO=$1
OUT=$2/web
ARCH=${WEB_ARCH:-arm64}
case $ARCH in
  arm64) sha=$SHA_arm64 ;;
  x64) sha=$SHA_x64 ;;
  *) echo "WEB_ARCH must be arm64 or x64" >&2; exit 2 ;;
esac
WEB="$REPO/src/control_center/web"

rm -rf "$OUT"
mkdir -p "$OUT/node"
cd "$OUT"
file="node-v$NODE-linux-$ARCH.tar.gz"
curl -fsSL -o "$file" "https://nodejs.org/dist/v$NODE/$file"
echo "$sha  $file" >sums
if command -v shasum >/dev/null; then shasum -a 256 -c sums; else sha256sum -c sums; fi
tar -xzf "$file" -C node --strip-components 1 "node-v$NODE-linux-$ARCH/bin/node" \
  "node-v$NODE-linux-$ARCH/LICENSE"
rm "$file" sums

cp "$WEB/package.json" "$WEB/pnpm-lock.yaml" "$WEB/pnpm-workspace.yaml" .
npx --yes "pnpm@$PNPM" install --frozen-lockfile --ignore-scripts \
  --os=linux --cpu="$ARCH" --libc=glibc --package-import-method=copy
rm -f package.json pnpm-workspace.yaml
echo "ready: $OUT"
