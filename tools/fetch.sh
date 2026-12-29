#!/bin/bash
# Fetch the pinned libchdr source for pcenginerecomp. Network only, builds nothing.
set -eu
cd ~/ys3/pcenginerecomp
pin=$(grep '^PIN = ' scripts/bootstrap_chd.py | cut -d'"' -f2)
src=.deps/libchdr
if [ ! -d "$src/.git" ]; then
  mkdir -p "$src"
  git init -q "$src"
  git -C "$src" remote add origin https://github.com/rtissera/libchdr.git
fi
if [ "$(git -C "$src" rev-parse HEAD 2>/dev/null)" != "$pin" ]; then
  timeout 80 git -C "$src" fetch -q --depth 1 origin "$pin"
  git -C "$src" checkout -q --detach FETCH_HEAD
fi
test "$(git -C "$src" rev-parse HEAD)" = "$pin"
echo "libchdr $pin ready"
