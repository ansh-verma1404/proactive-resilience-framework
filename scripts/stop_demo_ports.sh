#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

pkill -f "${SCRIPT_DIR}/keep_port_forward.sh" || true
echo "Stopped demo port-forward processes."
