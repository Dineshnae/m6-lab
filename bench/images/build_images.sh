#!/usr/bin/env bash
# Builds the two benchmark images. M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
#   build_images.sh agent [path to a HiSA git clone]   (default ~/src/hisa; the clone must contain the pinned commit)
#   build_images.sh verifier
# Needs docker with buildx. On the project VM run it through the queue (agent: 4 cores).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HISA_COMMIT=f6171c155412d43b57260fe52811579e618d3d05
case "${1:-}" in
  agent)
    CLONE="${2:-$HOME/src/hisa}"
    SRC="$(mktemp -d)"; trap 'rm -rf "$SRC"' EXIT
    git -C "$CLONE" archive "$HISA_COMMIT" | tar -x -C "$SRC"
    docker buildx build --progress=plain --load --build-context "hisa_src=$SRC" \
      --build-arg "JOBS=${JOBS:-4}" -t m6bench/openfoam-hisa:2606 "$HERE/agent"
    docker image inspect -f '{{.RepoTags}} id={{.Id}} bytes={{.Size}}' m6bench/openfoam-hisa:2606 ;;
  verifier)
    docker buildx build --progress=plain --load -t m6bench/verifier:1 "$HERE/verifier"
    docker image inspect -f '{{.RepoTags}} id={{.Id}} bytes={{.Size}}' m6bench/verifier:1 ;;
  *) sed -n '2,6p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac
