#!/bin/bash
# Build the pcenginerecomp headless runner and libchdr, then run the framework's no-game example.
# HEAVY: only with a GRANTED ticket of the WSL Director. Run tools/fetch.sh first.
# The framework's own test suite is not built or run here.
set -eu
jobs=${JOBS:-2}
run() { nice -n 15 "$@"; }
cd ~/ys3/pcenginerecomp

run cmake -S .deps/libchdr -B .deps/libchdr-build -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=clang -DBUILD_SHARED_LIBS=ON -DCHDR_WANT_TESTS=OFF
run cmake --build .deps/libchdr-build --target chdr --parallel "$jobs"

run cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DPCE_BUILD_TESTS=OFF
run cmake --build build --parallel "$jobs"

out=.local/native-workflow-$(date +%Y%m%d-%H%M%S)
wf=examples/native-workflow/workflow.py
export CMAKE_BUILD_PARALLEL_LEVEL=$jobs
run python3 $wf capture "$out" --runner build/pce-headless
run python3 $wf prepare "$out"
run python3 $wf qualify "$out" --generator Ninja
run python3 $wf probe "$out"
echo "BUILD AND SELF-CHECK OK: $out"
