#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lock_maintenance "$@"

backup_dir=""
assume_yes=false
rollback_config=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rollback-config)
      rollback_config=true
      shift
      ;;
    --yes)
      assume_yes=true
      shift
      ;;
    -h|--help)
      echo "usage: restore.sh BACKUP_DIRECTORY [--yes]"
      exit 0
      ;;
    *)
      [[ -z "$backup_dir" ]] || die "only one backup directory may be supplied"
      backup_dir="$1"
      shift
      ;;
  esac
done

[[ -n "$backup_dir" ]] || die "usage: restore.sh BACKUP_DIRECTORY [--yes]"
backup_dir="$(cd "$backup_dir" 2>/dev/null && pwd)" || die "backup directory not found"
for file in database.dump secrets.env manifest.env SHA256SUMS; do
  [[ -f "$backup_dir/$file" ]] || die "backup is missing $file"
done

require_command docker
require_command tar
require_env_file
network_preflight
python3 "$SCRIPT_DIR/backup_files.py" checksums "$backup_dir"
verify_checksums "$backup_dir"
format="$(env_value_from "$backup_dir/manifest.env" BACKUP_FORMAT_VERSION)"
case "$format" in
  1) grep -q "  objects\.tar\.gz$" "$backup_dir/SHA256SUMS" || die "Missing object archive" ;;
  2) grep -q "  objects\.jsonl$" "$backup_dir/SHA256SUMS" || die "Missing object inventory checksum"
     python3 "$SCRIPT_DIR/backup_files.py" verify "$backup_dir" ;;
  *) die "unsupported backup format" ;;
esac

backup_aes_key="$(env_value_from "$backup_dir/secrets.env" AES_KEY)"
[[ -n "$backup_aes_key" && "$backup_aes_key" == "$(env_value AES_KEY)" ]] || die "AES_KEY differs from the backup; restore its secrets.env as the deployment .env before restoring data"

if [[ "$assume_yes" != true ]]; then
  printf 'This replaces the current PostgreSQL database and MinIO bucket. Type RESTORE to continue: ' >&2
  read -r confirmation
  [[ "$confirmation" == "RESTORE" ]] || die "restore cancelled"
fi

# Only a rollback targets the previous API. Read key names from the verified
# backup and retain unrelated settings edited since the upgrade.
if [[ "$rollback_config" == true ]]; then
  python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE" --rollback-from "$backup_dir/secrets.env"
else
  python3 -B "$SCRIPT_DIR/aira_config.py" "$ENV_FILE" --require-current
fi

postgres_user="$(env_value POSTGRES_USER)"
postgres_db="$(env_value POSTGRES_DB)"
minio_user="$(env_value MINIO_ROOT_USER)"
minio_password="$(env_value MINIO_ROOT_PASSWORD)"
minio_bucket="$(env_value MINIO_BUCKET)"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT
objects="$backup_dir/objects"
if [[ "$format" == 1 ]]; then
  objects="$work_dir/objects"
  mkdir "$objects"
  tar -C "$objects" -xzf "$backup_dir/objects.tar.gz"
fi

compose stop api-server web >/dev/null
compose up -d db minio redis
wait_for_service db 120
wait_for_service minio 120

info "Restoring PostgreSQL..."
compose exec -T db dropdb \
  --username "$postgres_user" \
  --if-exists \
  --force \
  "$postgres_db"
compose exec -T db createdb --username "$postgres_user" "$postgres_db"
compose exec -T db pg_restore \
  --username "$postgres_user" \
  --dbname "$postgres_db" \
  --no-owner \
  --no-acl \
  --exit-on-error <"$backup_dir/database.dump"

info "Restoring object storage..."
network="$(minio_network)"
mc_pull=missing
if [[ "${AIRALOGY_UPGRADE_LOCAL_ONLY:-}" == true ]]; then mc_pull=never; fi
docker run --rm --pull="$mc_pull" \
  --user "$(id -u):$(id -g)" \
  --env MC_CONFIG_DIR=/tmp/airalogy-mc \
  --network "$network" \
  --volume "$objects:/restore:ro" \
  --env "MINIO_ROOT_USER=$minio_user" \
  --env "MINIO_ROOT_PASSWORD=$minio_password" \
  --env "MINIO_BUCKET=$minio_bucket" \
  --entrypoint /bin/sh \
  "$(mc_image)" \
  -ec 'mc alias set target http://minio:9200 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null; mc mb --ignore-existing target/"$MINIO_BUCKET" >/dev/null; mc mirror --overwrite --remove /restore target/"$MINIO_BUCKET"'

compose up -d api-server web
wait_for_service api-server 300
wait_for_service web 180
info "Restore complete from $backup_dir"
