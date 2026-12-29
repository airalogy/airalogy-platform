#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lock_maintenance "$@"

"$SCRIPT_DIR/preflight.sh"
python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE" --require-current
if release_metadata_required; then
  pull_release_images
  verify_release_images
  compose up -d --remove-orphans
else
  [[ "$(env_value MINIO_IMAGE)" == "airalogy-platform-object-storage:$(env_value PLATFORM_VERSION)" ]] || \
    die "Source installs must use the bundled Platform storage tag; do not rebuild over an upstream or custom image name"
  compose build protocol-executor-image
  compose up -d --build --remove-orphans
fi
wait_for_service api-server 600
wait_for_service web 300
verify_running_release
write_deployment_state install

data_root="$(env_value AIRALOGY_DATA_ROOT)"
if [[ -n "$data_root" ]]; then
  info "PostgreSQL: $data_root/postgres_data"
  info "Object storage: $data_root/minio_data"
  info "Protocol workspace, logs and Caddy state: $data_root/{api_protocols,api_logs,caddy_config,caddy_data}"
fi
site_url="$(env_value SITE_URL)"
info "Airalogy Lab is ready at $site_url"
info "First run: open $site_url/setup and enter INITIAL_ADMIN_TOKEN from $ENV_FILE"
