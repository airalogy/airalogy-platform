#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib.sh"

site_url="http://localhost:8080"
lab_name="Airalogy Lab"
lab_uid="main"
organization_type=""
organization_name=""
organization_uid=""
tls_email=""
force=false
docker_subnet="192.168.248.0/24"
network_cloud=none
protected_cidrs=""

usage() {
  cat <<'EOF'
Usage: generate-env.sh [options]

Options:
  --site-url URL    Public URL, for example https://lab.example.org
  --lab-name NAME   Display name of the single laboratory
  --lab-uid UID     Stable lowercase route identifier (default: main)
  --organization-name NAME  Single-organization profile and display name
  --organization-uid UID    Stable organization route identifier (default: main)
  --organization-type TYPE  company, university, institution, laboratory or other
  --tls-email EMAIL ACME account email for automatic TLS
  --force           Replace an existing .env file
  --docker-subnet CIDR       Candidate Docker subnet (default: 192.168.248.0/24)
  --network-cloud PROVIDER   aliyun (ECS IMDS) or none (manual protected ranges)
  --protected-cidrs CIDRS    VPC/VPN/LAN ranges, comma-separated; none for no extras
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --docker-subnet|--network-cloud|--protected-cidrs)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      case "$1" in
        --docker-subnet) docker_subnet="$2" ;;
        --network-cloud) network_cloud="$2" ;;
        --protected-cidrs) protected_cidrs="$2" ;;
      esac
      shift 2
      ;;
    --organization-name|--organization-uid|--organization-type)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      case "$1" in
        --organization-name) organization_name="$2" ;;
        --organization-uid) organization_uid="$2" ;;
        --organization-type) organization_type="$2" ;;
      esac
      shift 2
      ;;
    --site-url)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      site_url="$2"
      shift 2
      ;;
    --lab-name)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      lab_name="$2"
      shift 2
      ;;
    --lab-uid)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      lab_uid="$2"
      shift 2
      ;;
    --tls-email)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      tls_email="$2"
      shift 2
      ;;
    --force)
      force=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      usage >&2
      exit 2
      ;;
  esac
done

deployment_mode=single_lab
config_prefix=SINGLE_LAB
project_uid=lab_protocols
project_name="General"
if [[ -n "$organization_name$organization_uid$organization_type" ]]; then
  [[ "$lab_name" == "Airalogy Lab" && "$lab_uid" == main ]] || { echo "Do not mix --lab-* and --organization-* options" >&2; exit 2; }
  deployment_mode=single_organization
  config_prefix=SINGLE_ORGANIZATION
  lab_name="${organization_name:-Airalogy Organization}"
  lab_uid="${organization_uid:-main}"
  organization_type="${organization_type:-company}"
  case "$organization_type" in company|university|institution|laboratory|other) ;; *) echo "invalid --organization-type" >&2; exit 2 ;; esac
  project_uid=workspace
fi

command -v openssl >/dev/null 2>&1 || { echo "openssl is required" >&2; exit 1; }
[[ "$network_cloud" == none || "$network_cloud" == aliyun ]] || { echo "invalid --network-cloud" >&2; exit 1; }
[[ "$docker_subnet" != *$'\n'* && "$protected_cidrs" != *$'\n'* ]] || { echo "network settings must be single-line values" >&2; exit 1; }
[[ "$lab_uid" =~ ^[a-z][a-z0-9_]{2,31}$ ]] || { echo "invalid --lab-uid" >&2; exit 1; }
[[ "$site_url" =~ ^https?://[^/]+/?$ ]] || { echo "--site-url must be an HTTP(S) origin without a path" >&2; exit 1; }
[[ "$lab_name" != *$'\n'* && "$tls_email" != *$'\n'* ]] || { echo "values must not contain newlines" >&2; exit 1; }

if [[ -e "$ENV_FILE" && "$force" != true ]]; then
  echo "$ENV_FILE already exists; use --force to replace it" >&2
  exit 1
fi

if [[ "$site_url" == https://* ]]; then
  [[ -n "$tls_email" ]] || { echo "--tls-email is required for HTTPS deployments" >&2; exit 1; }
  site_address="${site_url#https://}"
  site_address="${site_address%/}"
  [[ "$site_address" != *:* ]] || { echo "HTTPS deployments require standard public ports 80/443" >&2; exit 1; }
  http_port=80
  https_port=443
else
  tls_email="${tls_email:-admin@localhost.invalid}"
  site_address=":80"
  authority="${site_url#http://}"
  authority="${authority%/}"
  if [[ "$authority" == *:* ]]; then
    http_port="${authority##*:}"
  else
    http_port=80
  fi
  https_port=8443
fi

secret_key="$(openssl rand -hex 48)"
aes_key="$(openssl rand -hex 32)"
inner_api_key="$(openssl rand -hex 32)"
initial_admin_token="$(openssl rand -hex 24)"
postgres_password="$(openssl rand -hex 24)"
minio_password="$(openssl rand -hex 24)"
platform_version="$(tr -d '\r\n' <"$REPO_ROOT/VERSION")"
deployment_id="dep_$(openssl rand -hex 16)"
git_commit="$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || printf 'unknown')"
git_tag="$(git -C "$REPO_ROOT" describe --tags --exact-match 2>/dev/null || true)"
build_time="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [[ -n "$(git -C "$REPO_ROOT" status --porcelain 2>/dev/null || true)" ]]; then
  build_dirty=true
else
  build_dirty=false
fi

umask 077
mkdir -p "$(dirname "$ENV_FILE")"
destination="$ENV_FILE"
ENV_FILE="$(mktemp "$destination.XXXXXX")"
trap 'rm -f "$ENV_FILE" "$ENV_FILE.tmp.$$"' EXIT
cat >"$ENV_FILE" <<EOF
COMPOSE_PROJECT_NAME=airalogy-single-lab
AIRALOGY_DOCKER_SUBNET=$docker_subnet
NETWORK_PREFLIGHT_CLOUD=$network_cloud
NETWORK_PREFLIGHT_PROTECTED_CIDRS=$protected_cidrs
NETWORK_PREFLIGHT_ENDPOINTS=
PLATFORM_VERSION=$platform_version
AIRALOGY_DEPLOYMENT_ID=$deployment_id
GIT_TAG=$git_tag
GIT_COMMIT=$git_commit
BUILD_TIME=$build_time
BUILD_DIRTY=$build_dirty
AIRALOGY_RELEASE_MANIFEST_SHA256=
AIRALOGY_API_IMAGE=airalogy-platform-api:$platform_version
AIRALOGY_WEB_IMAGE=airalogy-platform-web:$platform_version
AIRALOGY_PROTOCOL_EXECUTOR_IMAGE=airalogy-platform-protocol-executor:$platform_version
AIRALOGY_POSTGRES_IMAGE=airalogy-platform-postgres:$platform_version
AIRALOGY_RELEASE_METADATA_REQUIRED=false
AIRALOGY_RELEASE_MANIFEST_FILE=./release-manifest.json
AIRALOGY_RELEASE_METADATA_FILE=./release-manifest.env
AIRALOGY_STATE_DIR=./state/$deployment_id
REDIS_IMAGE=redis:7-alpine
MINIO_IMAGE=airalogy-platform-object-storage:$platform_version
MINIO_MC_IMAGE=airalogy-platform-object-storage:$platform_version
COMPONENT_BUILD_MEMORY_MB=3072
WEB_BUILD_MEMORY_MB=6144

SITE_URL=$site_url
SITE_ADDRESS=$site_address
HTTP_BIND_ADDRESS=0.0.0.0
HTTP_PORT=$http_port
HTTPS_BIND_ADDRESS=0.0.0.0
HTTPS_PORT=$https_port
TLS_EMAIL=$tls_email

APP_ENV=production
DEPLOYMENT_MODE=$deployment_mode
LAB_STRUCTURE_MODE=structured
API_ROOT_PATH=
SIGNUP_MODE=invite_only
DOCUMENTATION_PROFILE=customer_managed
DOCUMENTATION_URL=/docs/
SUPPORT_URL=
${config_prefix}_UID=$lab_uid
${config_prefix}_NAME=$lab_name
${config_prefix}_DESCRIPTION=
${config_prefix}_DEFAULT_PROJECT_UID=$project_uid
${config_prefix}_DEFAULT_PROJECT_NAME=$project_name
SINGLE_ORGANIZATION_TYPE=$organization_type
INVITATION_TTL_HOURS=168
PASSWORD_RESET_TTL_MINUTES=60

SECRET_KEY=$secret_key
AES_KEY=$aes_key
INNER_API_KEY=$inner_api_key
INITIAL_ADMIN_TOKEN=$initial_admin_token

POSTGRES_USER=airalogy
POSTGRES_PASSWORD=$postgres_password
POSTGRES_DB=airalogy

STORAGE_BACKEND=minio
MINIO_ROOT_USER=airalogy
MINIO_ROOT_PASSWORD=$minio_password
MINIO_BUCKET=airalogy
MINIO_CONSOLE_PORT=9201
REDIS_MAXMEMORY=256mb

LOG_REQUEST_BODIES=false
LOG_LEVEL=INFO
SQL_LOG_LEVEL=WARNING
LOG_MAX_BYTES=10485760
LOG_BACKUP_COUNT=5
RECORD_DELETE_GRACE_DAYS=7
MAX_LABS_PER_USER=1

RESEARCH_EMAIL_NOTIFICATIONS_ENABLED=false
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_ADDRESS=
SMTP_SECURITY=starttls
SMTP_TIMEOUT_SECONDS=10

VITE_APP_TITLE=$lab_name
VITE_APP_DESC=Private laboratory research workspace.
VITE_DOCS_URL=/docs/

APT_DEBIAN_MIRROR=http://deb.debian.org/debian
APT_DEBIAN_SECURITY_MIRROR=http://deb.debian.org/debian-security
APT_POSTGRES_MIRROR=http://apt.postgresql.org/pub/repos/apt

AI_ENABLED=
DASHSCOPE_API_KEY=
DASHSCOPE_BASE_URL=
OPENAI_API_KEY=
OPENAI_BASE_URL=
ENABLE_GPT_MODEL=false
MASTERBRAIN_CALL_MODE=package
CHAT_API_ENDPOINT=
CHAT_MODEL_FAST=qwen3.5-flash
CHAT_MODEL_ACCURATE=qwen3.5-plus
CHAT_MODEL_DEEP=qwen-max

SMS_LOGIN_ENABLED=false
SMS_SIGNUP_REQUIRED=false
ALIBABA_CLOUD_ACCESS_KEY_ID=
ALIBABA_CLOUD_ACCESS_KEY_SECRET=
ALIBABA_CLOUD_SMS_SIGN_NAME=
ALIBABA_CLOUD_SMS_VERIFY_CODE_TEMPLATE_CODE=
ALIBABA_CLOUD_SMS_SENDER_ID=
SMS_COUNTRY_CODE_ALLOWLIST=

AIRALOGY_ENGINE_IMAGE=ghcr.io/airalogy/airalogy-engine:0.19.0@sha256:3781620f7cb09f52962aaef59c328c6d4551c7b3e19684a2c6b187ad6d24b10a
AIRALOGY_ENGINE_DEBUG=false
AIRALOGY_ENGINE_BOXLITE_HOME=

# Optional dedicated data disk for a new deployment. Run platformctl storage-init first.
AIRALOGY_DATA_ROOT=
BACKUP_DIR=./backups
BACKUP_DISK_ID=
BACKUP_RESERVE_MIB=256
# Optional host-managed backup delegates (comma-separated organization administrator UUIDs).
# The single-organization owner has access automatically and can delegate in Settings.
BACKUP_OPERATOR_IDS=
EOF
# Release bundles carry the image digests and build identity in their rendered template.
template="$DEPLOY_DIR/.env.example"
if [[ -f "$DEPLOY_DIR/release-manifest.json" || -f "$DEPLOY_DIR/release-manifest.env" ]] || grep -qs '^AIRALOGY_RELEASE_METADATA_REQUIRED=true$' "$template"; then
  [[ -f "$DEPLOY_DIR/release-manifest.json" && -f "$DEPLOY_DIR/release-manifest.env" ]] || die "incomplete release bundle"
  [[ "$(env_value_from "$template" AIRALOGY_RELEASE_METADATA_REQUIRED)" == true ]] || die "missing release configuration template"
  [[ "$(env_value_from "$template" PLATFORM_VERSION)" == "$platform_version" ]] || die "release version mismatch"
  for key in GIT_TAG GIT_COMMIT BUILD_TIME BUILD_DIRTY AIRALOGY_RELEASE_METADATA_REQUIRED \
    AIRALOGY_RELEASE_MANIFEST_SHA256 AIRALOGY_API_IMAGE AIRALOGY_WEB_IMAGE \
    AIRALOGY_PROTOCOL_EXECUTOR_IMAGE AIRALOGY_POSTGRES_IMAGE REDIS_IMAGE MINIO_IMAGE MINIO_MC_IMAGE; do
    value="$(env_value_from "$template" "$key")"
    [[ -n "$value" ]] || die "release template is missing $key"
    set_env_value "$key" "$value"
  done
  verify_release_metadata
fi
chmod 600 "$ENV_FILE"
if [[ "$force" == true ]]; then
  mv -f "$ENV_FILE" "$destination"
else
  ln "$ENV_FILE" "$destination" || die "unable to create $destination"
fi

printf 'Wrote %s with mode 600.\n' "$destination"
printf 'Initial setup code: %s\n' "$initial_admin_token"
