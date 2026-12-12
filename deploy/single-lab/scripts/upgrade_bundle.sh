# Use the new bundle's release identity without editing the installation on
# preview, prefetch, a failed preflight or an interrupted download.
release_keys=(
  PLATFORM_VERSION GIT_COMMIT GIT_TAG BUILD_TIME BUILD_DIRTY
  AIRALOGY_RELEASE_MANIFEST_SHA256 AIRALOGY_RELEASE_MANIFEST_FILE AIRALOGY_RELEASE_METADATA_FILE
  AIRALOGY_API_IMAGE AIRALOGY_WEB_IMAGE AIRALOGY_PROTOCOL_EXECUTOR_IMAGE
  AIRALOGY_POSTGRES_IMAGE REDIS_IMAGE MINIO_IMAGE MINIO_MC_IMAGE
)
bundle_overlay=false
select_upgrade_bundle() {
  local target="$DEPLOY_DIR/release-manifest.env" state key value
  state="$(deployment_state_dir)/current-release.env"
  if [[ -f "$state" ]]; then
    [[ -n "$(env_value AIRALOGY_DEPLOYMENT_ID)" &&
      "$(env_value_from "$state" AIRALOGY_DEPLOYMENT_ID)" == "$(env_value AIRALOGY_DEPLOYMENT_ID)" ]] ||
      die "Deployment snapshot belongs to a different installation"
  fi
  [[ -f "$target" ]] || return 0
  if [[ "$(env_value AIRALOGY_RELEASE_MANIFEST_SHA256)" == "$(env_value_from "$target" AIRALOGY_RELEASE_MANIFEST_SHA256)" ]]; then
    return 0
  fi
  [[ -f "$state" && -n "$(env_value AIRALOGY_RELEASE_MANIFEST_SHA256)" &&
    "$(env_value_from "$state" AIRALOGY_RELEASE_MANIFEST_SHA256)" == "$(env_value AIRALOGY_RELEASE_MANIFEST_SHA256)" ]] ||
    die "Cannot match installed release to its saved state. Check AIRALOGY_STATE_DIR and the installation environment."
  for key in "${release_keys[@]}"; do
    value="$(env_value_from "$DEPLOY_DIR/.env.example" "$key")"
    [[ -n "$value" ]] || die "Bundle is missing $key"
    export "$key=$value"
  done
  [[ "$(release_metadata_file)" == "$target" && "$(release_manifest_file)" == "$DEPLOY_DIR/release-manifest.json" ]] ||
    die "Unexpected release metadata path"
  [[ "$GIT_COMMIT" == "$(release_value AIRALOGY_RELEASE_COMMIT)" && "$GIT_TAG" == "v$PLATFORM_VERSION" &&
     "$BUILD_DIRTY" == false && "$PLATFORM_VERSION" == "$(tr -d '\r\n' <"$REPO_ROOT/VERSION")" ]] ||
    die "Bundle identity does not match its release"
  python3 - "$state" "$PLATFORM_VERSION" <<'PY'
import re, sys
from pathlib import Path
snapshot = dict(line.split("=", 1) for line in Path(sys.argv[1]).read_text().splitlines() if "=" in line)
def version(value):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.([1-9]\d*))?", value)
    if not match:
        sys.exit("Cannot identify the installed or target version")
    channel = ("alpha", "beta", "rc", None).index(match[4])
    return (*map(int, match.groups()[:3]), channel, int(match[5] or 0))
if version(snapshot.get("PLATFORM_VERSION", "")) > version(sys.argv[2]):
    sys.exit("Target is older than the installed release. Use the documented rollback procedure.")
PY
  bundle_overlay=true
}

persist_upgrade_bundle() {
  [[ "$bundle_overlay" == true ]] || return 0
  # Write one file in the same directory, then replace it atomically.
  python3 - "$ENV_FILE" "${release_keys[@]}" <<'PY'
import os, sys, tempfile
from pathlib import Path
path = Path(sys.argv[1]).resolve()
values = {key: os.environ[key] for key in sys.argv[2:]}
lines = [s for s in path.read_text().splitlines() if s.split("=", 1)[0] not in values]
lines.extend(f"{k}={v}" for k, v in values.items())
with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
    tmp.write("\n".join(lines) + "\n")
    tmp.flush()
    os.fsync(tmp.fileno())
os.replace(tmp.name, path)
PY
}
