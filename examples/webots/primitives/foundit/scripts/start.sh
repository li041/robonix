#!/usr/bin/env bash
# SPDX-License-Identifier: MulanPSL-2.0
# FOUND-IT++ primitive runtime — HOST process (needs GPU + FOUND-IT checkout).
set -euo pipefail
PKG="$(cd "$(dirname "$0")/.." && pwd)"

if [[ -z "${ROBONIX_ATLAS:-}" ]]; then
  echo "[foundit] warn: ROBONIX_ATLAS not set — primitive will retry registration." >&2
fi

source /opt/foundit-data/envs/foundit/setup.bash
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_zenoh_cpp}"
export ROBONIX_PKG_HOST_DIR="$PKG"
export PYTHONPATH="$PKG:$PKG/rbnx-build/codegen/robonix_mcp_types:${PYTHONPATH:-}"

exec python3 -m foundit_driver.driver
