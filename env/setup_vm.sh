#!/usr/bin/env bash
# M6 Lab: complete software setup of the CFD machine (Ubuntu 24.04 x86_64).
# Idempotent and non-interactive: finished steps are detected and skipped.
# Run as the normal user, sudo is used only for apt:   bash setup_vm.sh
set -euo pipefail

OF_VER=2606
HISA_REF=validated-v2606
HISA_COMMIT=f6171c155412d43b57260fe52811579e618d3d05
SU2_VER=8.6.0
SU2_SHA256=a569fc02eeb5730537fe3b351233c069f8e251c01b431f82bf3450da46781137
UV_VER=0.14.0
NODE_VER=v26.15.1
PY_VER=3.12

SRC="$HOME/src"; OPT="$HOME/opt"; LOCAL="$HOME/.local"; VENV="$HOME/m6/venv"
FOAM_BASHRC="/usr/lib/openfoam/openfoam$OF_VER/etc/bashrc"
mkdir -p "$SRC" "$OPT" "$LOCAL/bin" "$HOME/m6"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
APT=(sudo -E apt-get -y -q -o DPkg::Lock::Timeout=900)
say() { printf '\n=== %s ===\n' "$*"; }

say "1/7 OpenFOAM apt repository"
# Same result as the official add-debian-repo.sh, but limited to this repository with signed-by.
KEYRING=/etc/apt/keyrings/openfoam.gpg
LIST=/etc/apt/sources.list.d/openfoam.list
if [ ! -s "$KEYRING" ]; then
  curl -fsSL https://dl.openfoam.com/pubkey.gpg | gpg --dearmor > "$TMP/openfoam.gpg"
  sudo install -D -m 644 "$TMP/openfoam.gpg" "$KEYRING"
fi
echo "deb [arch=amd64 signed-by=$KEYRING] https://dl.openfoam.com/repos/deb noble main" > "$TMP/openfoam.list"
cmp -s "$TMP/openfoam.list" "$LIST" || sudo install -m 644 "$TMP/openfoam.list" "$LIST"

say "2/7 apt packages"
"${APT[@]}" update
"${APT[@]}" install \
  build-essential cmake git flex bison gfortran pkg-config python-is-python3 python3-numpy ca-certificates curl unzip xz-utils time bc file task-spooler \
  "openfoam$OF_VER-default" "openfoam$OF_VER-dev" "openfoam$OF_VER-tutorials" \
  mpich \
  gmsh \
  xvfb libgl1 libgl1-mesa-dri libglx-mesa0 libegl1 libegl-mesa0 libosmesa6 libxrender1 libxcursor1 libxft2 libxinerama1 libglu1-mesa

say "3/7 HiSA ($HISA_REF)"
[ -d "$SRC/hisa/.git" ] || git clone https://gitlab.com/hisa/hisa.git "$SRC/hisa"
# OpenFOAM's bashrc is not written for 'set -eu'
set +eu
# shellcheck disable=SC1090
source "$FOAM_BASHRC"
set -eu
if [ -x "$FOAM_USER_APPBIN/hisa" ] && [ "$(cat "$FOAM_USER_APPBIN/.hisa_commit" 2>/dev/null)" = "$HISA_COMMIT" ]; then
  echo "already built: $FOAM_USER_APPBIN/hisa"
else
  git -C "$SRC/hisa" cat-file -e "$HISA_COMMIT^{commit}" 2>/dev/null || git -C "$SRC/hisa" fetch --tags
  git -C "$SRC/hisa" -c advice.detachedHead=false checkout -q "$HISA_COMMIT"
  ( cd "$SRC/hisa" && WM_NCOMPPROCS=8 ./Allwmake 2>&1 | tee "$SRC/hisa_build.log" | tail -n 40 )
  [ -x "$FOAM_USER_APPBIN/hisa" ] || { echo "HiSA build failed, see $SRC/hisa_build.log" >&2; exit 1; }
  echo "$HISA_COMMIT" > "$FOAM_USER_APPBIN/.hisa_commit"
fi

say "4/7 SU2 v$SU2_VER"
if [ ! -x "$OPT/su2/bin/SU2_CFD" ] || [ "$(cat "$OPT/su2/.zip_sha256" 2>/dev/null)" != "$SU2_SHA256" ]; then
  curl -fsSL -o "$TMP/su2.zip" \
    "https://github.com/su2code/SU2/releases/download/v$SU2_VER/SU2_v${SU2_VER}_linux64-mpi.zip"
  echo "$SU2_SHA256  $TMP/su2.zip" | sha256sum -c -
  rm -rf "$OPT/su2"; mkdir -p "$OPT/su2"
  unzip -q "$TMP/su2.zip" -d "$OPT/su2"
  chmod +x "$OPT/su2/bin/"SU2_* "$OPT/su2/bin/"*.py 2>/dev/null || true
  echo "$SU2_SHA256" > "$OPT/su2/.zip_sha256"
fi

say "5/7 uv $UV_VER"
if [ "$("$LOCAL/bin/uv" --version 2>/dev/null | awk '{print $2}')" != "$UV_VER" ]; then
  U=uv-x86_64-unknown-linux-gnu.tar.gz
  for f in "$U" "$U.sha256"; do
    curl -fsSL -o "$TMP/$f" "https://github.com/astral-sh/uv/releases/download/$UV_VER/$f"
  done
  ( cd "$TMP" && sha256sum -c "$U.sha256" && tar -xzf "$U" )
  install -m 755 "$TMP/uv-x86_64-unknown-linux-gnu/uv" "$TMP/uv-x86_64-unknown-linux-gnu/uvx" "$LOCAL/bin/"
fi

say "6/7 Python $PY_VER environment"
UV="$LOCAL/bin/uv"
[ -x "$VENV/bin/python" ] || "$UV" venv --python "$PY_VER" "$VENV"
"$UV" pip install --python "$VENV/bin/python" \
  numpy scipy pandas matplotlib scikit-learn pyvista meshio h5py pytest tqdm pyyaml
"$UV" pip install --python "$VENV/bin/python" --index-url https://download.pytorch.org/whl/cpu torch
"$UV" pip freeze --python "$VENV/bin/python" > "$VENV/requirements.lock.txt"

say "7/7 Node.js $NODE_VER"
if [ "$("$LOCAL/bin/node" --version 2>/dev/null)" != "$NODE_VER" ]; then
  N="node-$NODE_VER-linux-x64"
  curl -fsSL -o "$TMP/$N.tar.xz" "https://nodejs.org/dist/$NODE_VER/$N.tar.xz"
  curl -fsSL -o "$TMP/SHASUMS256.txt" "https://nodejs.org/dist/$NODE_VER/SHASUMS256.txt"
  ( cd "$TMP" && grep " $N.tar.xz\$" SHASUMS256.txt | sha256sum -c - )
  tar -xJf "$TMP/$N.tar.xz" -C "$LOCAL" --strip-components=1 --exclude='*.md' --exclude='*/LICENSE'
fi

say "Installed versions"
dpkg-query -W -f='${Package} ${Version}\n' "openfoam$OF_VER" "openfoam$OF_VER-dev" openmpi-bin mpich gmsh cmake gcc
echo "hisa $(cat "$FOAM_USER_APPBIN/.hisa_commit") -> $FOAM_USER_APPBIN/hisa"
echo "su2 $SU2_VER -> $OPT/su2/bin"
"$UV" --version; "$VENV/bin/python" --version; "$LOCAL/bin/node" --version
echo "SETUP COMPLETE"
