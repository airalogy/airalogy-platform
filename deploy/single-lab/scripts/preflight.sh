#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

config_only=false
if [[ "${1:-}" == "--config-only" ]]; then
  config_only=true
elif [[ $# -gt 0 ]]; then
  die "usage: preflight.sh [--config-only]"
fi

require_command docker
require_command python3
require_env_file
python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE"

required=(
  COMPOSE_PROJECT_NAME AIRALOGY_DOCKER_SUBNET PLATFORM_VERSION AIRALOGY_DEPLOYMENT_ID
  SITE_URL SITE_ADDRESS TLS_EMAIL BACKUP_DIR
  AIRALOGY_API_IMAGE AIRALOGY_WEB_IMAGE AIRALOGY_PROTOCOL_EXECUTOR_IMAGE
  AIRALOGY_POSTGRES_IMAGE AIRALOGY_ENGINE_IMAGE
  AIRALOGY_RELEASE_METADATA_REQUIRED AIRALOGY_RELEASE_MANIFEST_FILE
  AIRALOGY_RELEASE_METADATA_FILE AIRALOGY_STATE_DIR
  SECRET_KEY AES_KEY INNER_API_KEY
  INITIAL_ADMIN_TOKEN POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
  MINIO_ROOT_USER MINIO_ROOT_PASSWORD MINIO_BUCKET
  MINIO_IMAGE MINIO_MC_IMAGE
)
for key in "${required[@]}"; do
  [[ -n "$(env_value "$key")" ]] || die "$key is required in $ENV_FILE"
done

for key in SECRET_KEY AES_KEY INNER_API_KEY INITIAL_ADMIN_TOKEN POSTGRES_PASSWORD MINIO_ROOT_PASSWORD; do
  value="$(env_value "$key")"
  [[ "$value" != *replace-with* && "$value" != change-me-* ]] || die "$key still uses a placeholder"
done

[[ "$(env_value DEPLOYMENT_MODE)" == "single_lab" || "$(env_value DEPLOYMENT_MODE)" == "single_organization" ]] || die "DEPLOYMENT_MODE must be single_lab or single_organization"
repository_version="$(tr -d '\r\n' <"$REPO_ROOT/VERSION")"
[[ "$(env_value PLATFORM_VERSION)" =~ ^[0-9]+\.[0-9]+\.[0-9]+([-.][0-9A-Za-z.-]+)?$ ]] || die "PLATFORM_VERSION must be a semantic version"
if ! release_metadata_required; then
  [[ "$(env_value PLATFORM_VERSION)" == "$repository_version" ]] || die "PLATFORM_VERSION must match VERSION ($repository_version)"
fi
[[ "$(env_value AIRALOGY_DEPLOYMENT_ID)" =~ ^dep_[0-9a-f]{32}$ ]] || die "AIRALOGY_DEPLOYMENT_ID must be an opaque dep_ identifier"
[[ "$(env_value AIRALOGY_DEPLOYMENT_ID)" != "dep_00000000000000000000000000000000" ]] || die "AIRALOGY_DEPLOYMENT_ID still uses the example placeholder"
structure_mode="$(env_value ORGANIZATION_STRUCTURE_MODE)"
legacy_structure_mode="$(env_value LAB_STRUCTURE_MODE)"
[[ -z "$structure_mode" || -z "$legacy_structure_mode" || "$structure_mode" == "$legacy_structure_mode" ]] || die "ORGANIZATION_STRUCTURE_MODE conflicts with LAB_STRUCTURE_MODE"
[[ "${structure_mode:-$legacy_structure_mode}" == "structured" ]] || die "ORGANIZATION_STRUCTURE_MODE (or LAB_STRUCTURE_MODE) must be structured"
[[ "$(env_value APP_ENV)" == "production" ]] || die "APP_ENV must be production"
[[ "$(env_value SECRET_KEY)" =~ ^.{32,}$ ]] || die "SECRET_KEY must contain at least 32 characters"
[[ "$(env_value INNER_API_KEY)" =~ ^.{32,}$ ]] || die "INNER_API_KEY must contain at least 32 characters"
[[ "$(env_value INITIAL_ADMIN_TOKEN)" =~ ^.{32,}$ ]] || die "INITIAL_ADMIN_TOKEN must contain at least 32 characters"
[[ "$(env_value AES_KEY)" =~ ^[0-9a-fA-F]{64}$ ]] || die "AES_KEY must be 64 hexadecimal characters"
[[ ! "$(env_value AES_KEY)" =~ ^0+$ ]] || die "AES_KEY must not be all zeros"
[[ "$(env_value POSTGRES_USER)" =~ ^[a-zA-Z][a-zA-Z0-9_]*$ ]] || die "POSTGRES_USER contains unsupported characters"
[[ "$(env_value POSTGRES_DB)" =~ ^[a-zA-Z][a-zA-Z0-9_]*$ ]] || die "POSTGRES_DB contains unsupported characters"
[[ "$(env_value MINIO_BUCKET)" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]] || die "MINIO_BUCKET is invalid"
[[ "$(env_value SITE_URL)" =~ ^https?://[^/]+/?$ ]] || die "SITE_URL must be an HTTP(S) origin without a path"
component_build_memory_mb="$(env_value COMPONENT_BUILD_MEMORY_MB)"
component_build_memory_mb="${component_build_memory_mb:-3072}"
[[ "$component_build_memory_mb" =~ ^[0-9]+$ ]] || die "COMPONENT_BUILD_MEMORY_MB must be an integer"
(( component_build_memory_mb >= 3072 )) || die "COMPONENT_BUILD_MEMORY_MB must be at least 3072"

web_build_memory_mb="$(env_value WEB_BUILD_MEMORY_MB)"
web_build_memory_mb="${web_build_memory_mb:-6144}"
[[ "$web_build_memory_mb" =~ ^[0-9]+$ ]] || die "WEB_BUILD_MEMORY_MB must be an integer"
(( web_build_memory_mb >= 6144 )) || die "WEB_BUILD_MEMORY_MB must be at least 6144"

mode="$(file_mode "$ENV_FILE")"
if (( 8#$mode & 077 )); then
  die "$ENV_FILE permissions are too broad ($mode); run chmod 600 '$ENV_FILE'"
fi

compose config --quiet
verify_release_metadata

for key in AIRALOGY_API_IMAGE AIRALOGY_WEB_IMAGE AIRALOGY_PROTOCOL_EXECUTOR_IMAGE AIRALOGY_POSTGRES_IMAGE AIRALOGY_ENGINE_IMAGE; do
  [[ "$(env_value "$key")" != *:latest ]] || die "$key must not use a floating latest tag"
done

if [[ "$config_only" != true ]]; then
  docker info >/dev/null 2>&1 || die "Docker daemon is not available"
  network_preflight
else
  network_preflight --config-only
fi

info "Preflight checks passed."
