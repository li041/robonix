#!/usr/bin/env bash
# SPDX-License-Identifier: MulanPSL-2.0
set -euo pipefail
PKG="$(cd "$(dirname "$0")/.." && pwd)"
export FOUNDIT_ENV_SETUP="${FOUNDIT_ENV_SETUP:-$HOME/lixinhao_HDD/envs/foundit/setup.bash}"
export FOUNDIT_PYTHON="${FOUNDIT_PYTHON:-$HOME/lixinhao_HDD/envs/foundit/bin/python}"
export ROBONIX_PKG_HOST_DIR="$PKG"
export PYTHONPATH="$PKG:$PKG/rbnx-build/codegen/proto_gen:$PKG/rbnx-build/codegen/robonix_mcp_types:${PYTHONPATH:-}"

exec "$PKG/rbnx-build/venv/bin/python" -m foundit_driver.driver
