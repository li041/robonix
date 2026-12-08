#!/usr/bin/env bash
# SPDX-License-Identifier: MulanPSL-2.0
set -euo pipefail
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
PKG="${RBNX_PACKAGE_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$PKG"
BUILD="$PKG/rbnx-build"
VENV="$BUILD/venv"
CLEAN="${RBNX_BUILD_CLEAN:-}"
FLAGS=(--mcp)
command -v uv >/dev/null || { echo "[foundit/build] uv is required" >&2; exit 1; }
command -v rbnx >/dev/null || { echo "[foundit/build] rbnx is required" >&2; exit 1; }
if [[ "$CLEAN" == "1" ]]; then
  rm -rf "$BUILD"
fi
mkdir -p "$BUILD"
if [[ ! -d "$VENV" ]]; then
  uv venv "$VENV"
fi
UV_NO_CONFIG=1 VIRTUAL_ENV="$VENV" uv sync --active --no-managed-python
echo "[foundit/build] rbnx codegen ${FLAGS[*]}"
RBNX_CODEGEN_PYTHON="$VENV/bin/python" \
  PATH="$VENV/bin:$PATH" \
  "$PKG/../../scripts/run_python_codegen.sh" "$PKG" "${FLAGS[@]}"
echo "[foundit/build] done."
