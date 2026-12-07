#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
require_env_file
wait_for_service api-server 60
compose exec -T api-server python3 -m app.cli.recover_organization_owner "$@"
