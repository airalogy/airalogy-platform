#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

source "$SCRIPT_DIR/upgrade_bundle.sh"

case "${1:-}" in
  --plan|--prefetch|-h|--help) ;;
  *) lock_maintenance "$@" ;;
esac

if [[ "${1:-}" == --plan || "${1:-}" == --prefetch ]]; then
  mode="$1"
  shift
  if [[ "$#" -gt 0 ]]; then
    [[ "$mode" == --plan && "$#" == 1 && "$1" == --json ]] || die "unexpected option for $mode"
  fi
  require_env_file
  python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE"
  release_metadata_required || die "Upgrade planning and prefetch require a published release bundle"
  select_upgrade_bundle
  verify_release_metadata
  require_command docker
  if [[ "$mode" == --plan ]]; then
    export AIRALOGY_DEPLOYMENT_ID="$(env_value AIRALOGY_DEPLOYMENT_ID)"
    exec python3 -B "$SCRIPT_DIR/upgrade_plan.py" "$(release_manifest_file)" "$(deployment_state_dir)/current-release.env" "$@"
  fi
  pull_release_images
  verify_release_images
  info "Verified Platform $(env_value PLATFORM_VERSION). No services were changed. Run platformctl upgrade --no-pull to apply."
  exit 0
fi

build_db=false
pull=true
while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-db)
      build_db=true
      shift
      ;;
    --no-pull)
      pull=false
      shift
      ;;
    -h|--help)
      echo "usage: upgrade.sh --plan [--json] | --prefetch | [--build-db] [--no-pull]"
      exit 0
      ;;
    *)
      die "unknown option: $1"
      ;;
  esac
done

require_env_file
if release_metadata_required; then select_upgrade_bundle; fi
"$SCRIPT_DIR/preflight.sh"
release_mode=false
if release_metadata_required; then
  release_mode=true
  if [[ "$pull" == true ]]; then
    pull_release_images
  else
    export AIRALOGY_UPGRADE_LOCAL_ONLY=true
  fi
  verify_release_images
fi
if [[ "$release_mode" != true ]]; then
  [[ "$(env_value MINIO_IMAGE)" == "airalogy-platform-object-storage:$(env_value PLATFORM_VERSION)" ]] || \
    die "Source upgrades must use the bundled Platform storage tag; do not rebuild over an upstream or custom image name"
  compose build minio
fi
verify_object_storage_compatibility "$(env_value MINIO_IMAGE)"
wait_for_service api-server 60
wait_for_service web 60

running_image_id() {
  local service="$1"
  local container_id
  container_id="$(compose ps -q "$service")"
  [[ -n "$container_id" ]] || return 1
  docker inspect --format '{{.Image}}' "$container_id"
}

current_api_image="$(running_image_id api-server)" || die "api-server must be running before upgrade"
current_web_image="$(running_image_id web)" || die "web must be running before upgrade"
current_db_image=""
if [[ "$build_db" == true || "$release_mode" == true ]]; then
  current_db_image="$(running_image_id db)" || die "db must be running before --build-db upgrade"
fi

# The backup belongs to the running installation. Preserve its original
# identity and configuration, not the pending bundle's exported values.
backup_path="$(
  if [[ "$bundle_overlay" == true ]]; then unset "${release_keys[@]}"; fi
  "$SCRIPT_DIR/backup.sh" pre-upgrade
)"
[[ "$backup_path" != *$'\n'* && -d "$backup_path" ]] || die "backup.sh did not return exactly one backup directory"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
state_dir="$(deployment_state_dir)"
state_file="$state_dir/upgrades/$timestamp.env"
mkdir -p "$state_dir/upgrades"
chmod 700 "$state_dir"
ln -sfn "upgrades/$timestamp.env" "$state_dir/last-upgrade.env"

previous_api="airalogy-platform-api:rollback-$timestamp"
previous_web="airalogy-platform-web:rollback-$timestamp"
previous_db=""
docker image tag "$current_api_image" "$previous_api"
docker image tag "$current_web_image" "$previous_web"
if [[ "$build_db" == true || "$release_mode" == true ]]; then
  previous_db="airalogy-platform-postgres:rollback-$timestamp"
  docker image tag "$current_db_image" "$previous_db"
fi

previous_snapshot="$state_dir/upgrades/$timestamp.previous-release.env"
current_state="$state_dir/current-release.env"
if [[ -f "$current_state" ]]; then
  cp "$current_state" "$previous_snapshot"
else
  previous_payload="$(running_version_payload)"
  previous_api_container="$(compose ps -q api-server)"
  previous_executor="$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$previous_api_container" | awk -F= '$1 == "AIRALOGY_PROTOCOL_EXECUTOR_IMAGE" { sub(/^[^=]*=/, ""); print; exit }')"
  [[ -n "$previous_executor" ]] || previous_executor="$(env_value AIRALOGY_PROTOCOL_EXECUTOR_IMAGE)"
  {
    printf 'PLATFORM_VERSION=%s\n' "$(printf '%s\n' "$previous_payload" | json_string_field version)"
    printf 'GIT_TAG=%s\n' "$(printf '%s\n' "$previous_payload" | json_string_field tag)"
    printf 'GIT_COMMIT=%s\n' "$(printf '%s\n' "$previous_payload" | json_string_field commit)"
    printf 'BUILD_TIME=%s\n' "$(printf '%s\n' "$previous_payload" | json_string_field build_time)"
    printf 'BUILD_DIRTY=%s\n' "$(printf '%s\n' "$previous_payload" | sed -n 's/.*"dirty":\([^,}]*\).*/\1/p')"
    printf 'DATABASE_REVISION=%s\n' "$(printf '%s\n' "$previous_payload" | json_string_field database_revision)"
    printf 'AIRALOGY_API_IMAGE=%s\n' "$previous_api"
    printf 'AIRALOGY_WEB_IMAGE=%s\n' "$previous_web"
    printf 'AIRALOGY_PROTOCOL_EXECUTOR_IMAGE=%s\n' "$previous_executor"
    printf 'AIRALOGY_POSTGRES_IMAGE=%s\n' "${previous_db:-$(env_value AIRALOGY_POSTGRES_IMAGE)}"
    printf 'MINIO_IMAGE=%s\n' "$(running_image_id minio)"
    printf 'MINIO_MC_IMAGE=%s\n' "$(env_value MINIO_MC_IMAGE)"
  } >"$previous_snapshot"
fi
chmod 600 "$previous_snapshot"

# Releases before the GHCR Redis image did not record it in their snapshot.
if [[ -z "$(env_value_from "$previous_snapshot" REDIS_IMAGE)" ]]; then
  previous_redis="$(docker inspect --format '{{.Config.Image}}' "$(compose ps -q redis)")"
  [[ -n "$previous_redis" ]] || die "unable to identify the running Redis image for rollback"
  printf 'REDIS_IMAGE=%s\n' "$previous_redis" >>"$previous_snapshot"
fi
previous_manifest_checksum="$(env_value_from "$previous_snapshot" AIRALOGY_RELEASE_MANIFEST_SHA256)"
previous_release_metadata="$(archived_release_metadata_for_checksum "$previous_manifest_checksum")"
previous_release_manifest=""
if [[ -n "$previous_manifest_checksum" ]]; then
  [[ -n "$previous_release_metadata" ]] || die "previous release metadata archive is unavailable"
  previous_release_manifest="${previous_release_metadata%.env}.json"
  [[ -f "$previous_release_manifest" ]] || die "previous release manifest archive is incomplete"
fi

cat >"$state_file" <<EOF
UPGRADE_STARTED_AT=$timestamp
BACKUP_PATH=$backup_path
PREVIOUS_API_IMAGE=$previous_api
PREVIOUS_WEB_IMAGE=$previous_web
PREVIOUS_DB_IMAGE=$previous_db
PREVIOUS_DEPLOYMENT_SNAPSHOT=$previous_snapshot
PREVIOUS_RELEASE_MANIFEST=$previous_release_manifest
PREVIOUS_RELEASE_METADATA=$previous_release_metadata
STATUS=building
TARGET_VERSION=$(env_value PLATFORM_VERSION)
TARGET_COMMIT=$(env_value GIT_COMMIT)
TARGET_RELEASE_MANIFEST_SHA256=$(env_value AIRALOGY_RELEASE_MANIFEST_SHA256)
EOF
chmod 600 "$state_file"

set_upgrade_status() {
  local status="$1"
  sed -i.bak "s/^STATUS=.*/STATUS=$status/" "$state_file"
  rm -f "$state_file.bak"
}

previous_containers_stopped=false
new_release_started=false
staged_aira_env=""

clear_staged_env() {
  if [[ -n "$staged_aira_env" ]]; then
    rm -f -- "$staged_aira_env"
  fi
}

restart_previous_containers() {
  info "Restarting the pre-upgrade application containers..."
  compose start api-server web >/dev/null
  wait_for_service api-server 300
  wait_for_service web 180
}

restart_on_early_exit() {
  local exit_code="$?"
  trap - EXIT
  clear_staged_env
  if [[ "$exit_code" -ne 0 && "$previous_containers_stopped" == true && "$new_release_started" == false ]]; then
    restart_previous_containers || info "Automatic restart failed. Run scripts/rollback.sh."
  fi
  exit "$exit_code"
}
trap restart_on_early_exit EXIT

# Use the migrated file only for starting the target. The backup and every
# failure path keep the original installation config until health checks pass.
staged_aira_env="$(python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE" --stage "$state_dir/upgrades")"

start_upgrade() (
  if [[ -n "$staged_aira_env" ]]; then
    export AIRALOGY_ENV_FILE="$staged_aira_env"
  fi
  compose up -d --remove-orphans
)

recover_previous_release() {
  info "Restoring the pre-upgrade release and backup..."
  export AIRALOGY_API_IMAGE="$previous_api"
  export AIRALOGY_WEB_IMAGE="$previous_web"
  if [[ -n "$previous_db" ]]; then
    export AIRALOGY_POSTGRES_IMAGE="$previous_db"
  fi
  export_snapshot_identity "$previous_snapshot"
  export AIRALOGY_PROTOCOL_EXECUTOR_IMAGE="$(env_value_from "$previous_snapshot" AIRALOGY_PROTOCOL_EXECUTOR_IMAGE)"
  restore_storage_snapshot "$previous_snapshot"
  "$SCRIPT_DIR/restore.sh" "$backup_path" --yes --rollback-config || return 1
  activate_deployment_snapshot "$previous_snapshot" "$previous_release_manifest" "$previous_release_metadata" || return 1
  verify_running_release || return 1
  write_deployment_state automatic_recovery recovered
}

build_service() {
  local service="$1"
  local build_args=(build)
  if [[ "$pull" == true ]]; then
    build_args+=(--pull)
  fi
  build_args+=("$service")
  compose "${build_args[@]}"
}

info "Stopping API and Web for the versioned upgrade..."
compose stop api-server web >/dev/null
previous_containers_stopped=true

build_failed=false
if [[ "$release_mode" != true ]]; then
  if [[ "$build_db" == true ]] && ! build_service db; then
    build_failed=true
  fi
  if [[ "$build_failed" == false ]] && ! build_service protocol-executor-image; then
    build_failed=true
  fi
  if [[ "$build_failed" == false ]] && ! build_service api-server; then
    build_failed=true
  fi
  if [[ "$build_failed" == false ]] && ! build_service web; then
    build_failed=true
  fi
fi

if [[ "$build_failed" == true ]]; then
  set_upgrade_status failed
  if restart_previous_containers; then
    previous_containers_stopped=false
    info "Upgrade build failed; the pre-upgrade containers were restarted."
  else
    info "Upgrade build and automatic restart failed. Run scripts/rollback.sh."
  fi
  exit 1
fi

set_upgrade_status starting
new_release_started=true
if ! start_upgrade; then
  set_upgrade_status failed
  if recover_previous_release; then
    info "Upgrade startup failed; the pre-upgrade release was restored."
  else
    info "Upgrade startup and automatic recovery failed. Run scripts/rollback.sh."
  fi
  exit 1
fi

if wait_for_service api-server 600 && wait_for_service web 300 && (verify_running_release) && persist_upgrade_bundle; then
  set_upgrade_status complete
  write_deployment_state upgrade
  previous_containers_stopped=false
  clear_staged_env
  trap - EXIT
  info "Upgrade complete. Rollback state: $state_file"
else
  set_upgrade_status failed
  if recover_previous_release; then
    info "Upgrade health check failed; the pre-upgrade release was restored."
  else
    info "Upgrade health check and automatic recovery failed. Run scripts/rollback.sh."
  fi
  exit 1
fi
