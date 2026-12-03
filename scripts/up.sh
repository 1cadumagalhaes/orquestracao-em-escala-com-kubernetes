#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
bash "$SCRIPT_DIR/kind-up.sh"
bash "$SCRIPT_DIR/airflow-git-bundle-up.sh"
