import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy/single-lab"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = load("upgrade_plan", DEPLOY / "scripts/upgrade_plan.py")
runtime = load("release_runtime", ROOT / "scripts/release-runtime.py")
downloads = load("release_downloads", ROOT / "scripts/release-downloads.py")


def digest(value):
    return "sha256:" + hashlib.sha256(value.encode()).hexdigest()


class DownloadTests(unittest.TestCase):
    def test_shared_compressed_layers_count_once_across_all_services(self):
        a, b, shared = map(digest, ("api", "web", "shared"))
        inventory = {a: [[shared, 100], [digest("api-new"), 20]],
                     b: [[shared, 100], [digest("web-new"), 10]]}
        result = planner.estimate({"api": a, "web": b}, {shared}, inventory)
        self.assertEqual((result["fresh_bytes"], result["download_bytes"]), (130, 30))
        self.assertEqual(result["missing_layers"], 2)
        inventory[b][0][1] = 200
        with self.assertRaises(ValueError):
            planner.estimate({"api": a, "web": b}, set(), inventory)

    def test_registry_response_must_match_digest_and_both_architectures(self):
        with patch.object(planner.subprocess, "check_output", return_value=b"{}"):
            with self.assertRaisesRegex(ValueError, "different manifest"):
                planner.read_manifest("example.test/api", digest("other"))
        with patch.object(planner, "read_manifest", return_value={"manifests": []}):
            with self.assertRaisesRegex(ValueError, "linux/amd64"):
                planner.registry_layers({"repository": "example.test/api", "digest": digest("x")})

    def test_no_reuse_on_changed_executor_or_explicit_refresh(self):
        previous = {"release_tag": "v1.0.0", "product_version": "1.0.0", "git_commit": "a" * 40,
                    "components": {name: {"repository": "ghcr.io/org/platform-" + name.replace("_", "-"),
                                          "digest": digest(name)} for name in runtime.INPUTS}}
        previous["components"]["api"]["runtime_digest"] = digest("venv")

        def git(*args):
            if args[0] == "rev-parse":
                return "a" * 40
            return "changed" if "apps/api/protocol_assigners.py" in args else ""

        with patch.object(runtime, "git", side_effect=git), patch.object(
                runtime.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(set(runtime.select_bases(previous, "org", "b" * 40)), {"api", "object_storage"})
            self.assertFalse(runtime.select_bases(previous, "org", "b" * 40, refresh=True))
            del previous["components"]["api"]["runtime_digest"]
            self.assertEqual(set(runtime.select_bases(previous, "org", "b" * 40)), {"object_storage"})
            previous["components"]["api"]["runtime_digest"] = digest("api")
            with self.assertRaisesRegex(ValueError, "Full API image"):
                runtime.select_bases(previous, "org", "b" * 40)
            previous["git_commit"] = "c" * 40
            with self.assertRaises(ValueError):
                runtime.select_bases(previous, "org", "b" * 40)

    def test_api_only_ignores_the_virtual_host_version(self):
        prefix = b'name = "airalogy-platform-backend"\nversion = "0.1.0"\n'
        third_party = b'name = "other"\nversion = "0.1.0"\n'
        original = prefix + third_party
        for change, expected in ((original.replace(b"0.1", b"0.2", 1), True),
                                 (original.replace(b"0.1", b"0.2"), False)):
            with patch.object(runtime, "git", return_value="apps/api/uv.lock"), patch.object(
                    runtime.subprocess, "check_output", side_effect=[original, change]):
                self.assertEqual(runtime.inputs_unchanged("api", runtime.INPUTS["api"], "a", "b"), expected)
        for path in ("apps/api/Dockerfile", "packages/aira-engine/src/module.py"):
            with patch.object(runtime, "git", return_value=path):
                self.assertFalse(runtime.inputs_unchanged("api", runtime.INPUTS["api"], "a", "b"))

    def test_ci_detects_recompressed_runtime_layers(self):
        source, target = digest("old"), digest("target")
        layers = [[digest("stable"), 123]]
        inventory = {source: layers, target: layers}
        report = {"platforms": {"linux/amd64": {"images": inventory}}}
        repo = "ghcr.io/example/program"
        for name in ("protocol_executor", "api"):
            previous = {"components": {name: {"repository": repo, "runtime_digest": source, "digest": source}}}
            args = (report, {name: {"digest": target}}, previous, {name: repo + "@" + source})
            with patch.object(downloads, "registry_layers", return_value=(source, {"linux/amd64": layers})):
                inventory[target] = layers + ([[digest("app"), 200]] if name == "api" else [])
                downloads.check_reuse(*args)
                inventory[target] = [[digest("recompressed"), 123]]
                with self.assertRaisesRegex(ValueError, "Changed layers"):
                    downloads.check_reuse(*args)

    def test_release_build_retains_checks_and_runtime_payload(self):
        content = (ROOT / "deploy/reuse-runtime.Dockerfile").read_text()
        self.assertNotRegex(content, r"(?m)^(COPY|RUN|ADD) ")
        self.assertIn("org.opencontainers.image.revision", content)
        workflow = (ROOT / ".github/workflows/release.yml").read_text()
        for name in ("release-downloads.py", "release-runtime.py", "upgrade --plan --json",
                     "upgrade --prefetch", "upgrade --no-pull", "Verify public installation access"):
            self.assertIn(name, workflow)


class UpgradeCommands(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.deploy = self.root / "deploy/single-lab"
        shutil.copytree(DEPLOY, self.deploy, ignore=shutil.ignore_patterns(".env", "state", "backups", "__pycache__"))
        self.version = (ROOT / "VERSION").read_text().strip()
        (self.root / "VERSION").write_text(self.version)
        self.commit = "a" * 40
        self.state = self.root / "state"
        self.state.mkdir()
        self.log = self.root / "calls"
        self.log.touch()
        inventory = {}
        state = ["PLATFORM_VERSION=0.1.0", "DATABASE_REVISION=earlier", "AIRALOGY_DEPLOYMENT_ID=dep_test",
                 "AIRALOGY_RELEASE_MANIFEST_SHA256=" + "b" * 64]
        for name, key in planner.COMPONENTS.items():
            component = name.replace("_", "-")
            repo = "ghcr.io/example/" + component
            (self.root / (component + ".repository")).write_text(repo)
            (self.root / (component + ".digest")).write_text(digest(name))
            inventory[digest(name)] = [[digest("shared"), 100], [digest(name + "-new"), 21]]
            inventory[digest(name + "-old")] = [[digest("shared"), 100]]
            state.append(f"{key}={repo}:0.1.0@{digest(name + '-old')}")
        (self.state / "current-release.env").write_text("\n".join(state) + "\n")
        (self.root / "api.runtime-digest").write_text(digest("venv"))
        report = self.root / "downloads.json"
        report.write_text(json.dumps({"platforms": {p: {"images": inventory} for p in planner.PLATFORMS}}))
        subprocess.run(["node", str(ROOT / "scripts/create-release-metadata.mjs"),
                        "--metadata-directory", str(self.root), "--output-directory", str(self.deploy),
                        "--env-template", str(DEPLOY / ".env.example"), "--release-tag", "v" + self.version,
                        "--git-commit", self.commit, "--downloads", str(report)], check=True, capture_output=True)
        self.config = self.root / "installation.env"
        self.config.write_text("\n".join(state + [
            f"AIRALOGY_STATE_DIR={self.state}", "AIRALOGY_RELEASE_METADATA_REQUIRED=true",
            "MASTERBRAIN_CALL_MODE=external", "CHAT_API_ENDPOINT=https://example.invalid",
            "SECRET_KEY=private-fixture", "CUSTOM_SETTING=unchanged"]) + "\n")
        self.initial = self.config.read_bytes()
        self.env = {**os.environ, "AIRALOGY_ENV_FILE": str(self.config), "DOCKER_DEFAULT_PLATFORM": "linux/amd64",
                    "PATH": str(self.root) + os.pathsep + os.environ["PATH"], "QA": str(self.root),
                    "TEST_VERSION": self.version, "TEST_COMMIT": self.commit}
        docker = self.root / "docker"
        docker.write_text("""#!/bin/bash
set -eu
echo "$*" >> "$QA/calls"
ref="${*: -1}"
case "$*" in
  'image inspect '*)
    [[ "$ref" == *:0.1.0@* || -f "$QA/${ref##*@}" ]] || exit 1
    case "$*" in
      *opencontainers.image.version*) echo "$TEST_VERSION";;
      *opencontainers.image.revision*) echo "$TEST_COMMIT";;
      *".Id"*) echo saved-image;;
      *) echo "${QA_ARCH:-linux/amd64}";;
    esac;;
  'pull '*)
    if [[ "$ref" == *"/web:"* && -f "$QA/fail" ]]; then exit 4; fi
    touch "$QA/${ref##*@}";;
  compose*" ps -q "*) echo container;;
  compose*" stop api-server web") ;;
  compose*" up --no-build --pull never -d --remove-orphans")
    cp "$AIRALOGY_ENV_FILE" "$QA/target-env"
    cp "$QA/installation.env" "$QA/during-start"
    [[ ! -f "$QA/reject-start" ]] || exit 7;;
  "inspect "*".State.Health"*) echo healthy;;
  "inspect "*".Image"*) echo saved-image;;
  "image tag "*) ;;
  compose*" exec -T api-server "*) cat "$QA/payload";;
  *) exit 22;;
esac
""")
        docker.chmod(0o755)

    def cli(self, *args, ok=True):
        result = subprocess.run([str(self.deploy / "platformctl"), "upgrade", *args], env=self.env,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        self.assertNotIn("private-fixture", result.stdout + result.stderr)
        return result

    def test_plan_prefetch_resume_and_recheck_without_writes(self):
        plan = json.loads(self.cli("--plan", "--json").stdout)
        self.assertEqual(plan["current_version"], "0.1.0")
        self.assertEqual(plan["target_version"], self.version)
        self.assertTrue(plan["migration_required"])
        self.assertEqual(plan["download_bytes"], 126)
        self.assertNotIn("pull ", self.log.read_text())
        (self.root / "fail").touch()
        self.cli("--prefetch", ok=False)
        (self.root / "fail").unlink()
        self.cli("--prefetch")
        self.log.write_text("")
        self.cli("--prefetch")
        ready = json.loads(self.cli("--plan", "--json").stdout)
        self.assertTrue(ready["ready"])
        self.assertEqual(ready["download_bytes"], 0)
        self.assertNotIn("pull ", self.log.read_text())
        self.assertNotIn("compose", self.log.read_text())
        self.assertEqual(self.config.read_bytes(), self.initial)
        self.assertEqual(list(self.state.iterdir()), [self.state / "current-release.env"])

    def test_conflicting_aira_routes_stop_before_download_or_write(self):
        current = self.initial + b"AIRA_CALL_MODE=package\n"
        self.config.write_bytes(current)
        for mode in ("--plan", "--prefetch"):
            self.assertIn("Conflicting settings", self.cli(mode, ok=False).stderr)
            self.assertEqual(self.log.read_text(), "")
            self.assertEqual(self.config.read_bytes(), current)

    def test_missing_cached_image_stops_before_backup(self):
        preflight = self.deploy / "scripts/preflight.sh"
        preflight.write_text("#!/bin/bash\nexit 0\n")
        failed = self.cli("--no-pull", ok=False)
        self.assertIn("upgrade --prefetch", failed.stderr)
        self.assertNotIn("pull ", self.log.read_text())
        self.assertNotIn("compose", self.log.read_text())
        self.assertEqual(self.config.read_bytes(), self.initial)

    def test_wrong_identity_or_tampered_bundle_fails_before_download(self):
        self.env["AIRALOGY_DEPLOYMENT_ID"] = "another"
        self.cli("--prefetch", ok=False)
        del self.env["AIRALOGY_DEPLOYMENT_ID"]
        (self.deploy / "release-manifest.json").write_text("{}")
        self.cli("--prefetch", ok=False)
        self.assertEqual(self.log.read_text(), "")

    def prepare_upgrade(self):
        old = self.state / "releases"
        old.mkdir()
        (old / "original.env").write_text("AIRALOGY_RELEASE_MANIFEST_SHA256=" + "b" * 64 + "\n")
        (old / "original.json").write_text("{}")
        scripts = self.deploy / "scripts"
        (scripts / "preflight.sh").write_text("#!/bin/bash\nexit 0\n")
        (scripts / "backup.sh").write_text(
            '#!/bin/bash\nset -eu\nsource "$(dirname "$0")/lib.sh"\n'
            'cp "$ENV_FILE" "$QA/secrets.env"\n'
            'env_value PLATFORM_VERSION > "$QA/backup-version"\necho "$QA"\n')
        with (scripts / "lib.sh").open("a") as lib:
            lib.write("\nnetwork_preflight() { :; }\n")
        target = json.loads((self.deploy / "release-manifest.json").read_text())
        (self.root / "payload").write_text(json.dumps({
            "version": self.version, "tag": "v" + self.version, "commit": self.commit,
            "database_revision": target["database"]["revision"]}, separators=(",", ":")))
        self.cli("--prefetch")
        self.log.write_text("")

    def test_start_failure_uses_original_env_for_recovery_and_cleans_staging(self):
        self.prepare_upgrade()
        (self.root / "reject-start").touch()
        (self.deploy / "scripts/restore.sh").write_text(
            '#!/bin/bash\nset -eu\n[[ "$3" == --rollback-config ]]\n'
            'cp "$AIRALOGY_ENV_FILE" "$QA/recovery-env"\nexit 1\n')
        result = self.cli("--no-pull", ok=False)
        self.assertIn("automatic recovery failed", result.stderr)
        self.assertIn("AIRA_CALL_MODE=external", (self.root / "target-env").read_text())
        self.assertEqual((self.root / "recovery-env").read_bytes(), self.initial)
        self.assertEqual(self.config.read_bytes(), self.initial)
        self.assertFalse(list(self.state.rglob(".aira-*")))

    def test_no_pull_upgrade_backs_up_old_identity_and_activates_new_release(self):
        self.prepare_upgrade()
        self.cli("--no-pull")
        self.assertEqual((self.root / "secrets.env").read_bytes(), self.initial)
        self.assertEqual((self.root / "during-start").read_bytes(), self.initial)
        for env in (self.root / "target-env", self.config):
            self.assertIn("AIRA_CALL_MODE=external", env.read_text())
            self.assertNotIn("MASTERBRAIN_", env.read_text())
            self.assertIn("CHAT_API_ENDPOINT=https://example.invalid", env.read_text())
        self.assertFalse(list(self.state.rglob(".aira-*")))
        calls = self.log.read_text().splitlines()
        self.assertFalse(any(s.startswith("pull ") for s in calls))
        self.assertTrue(any(" up --no-build --pull never " in s for s in calls))
        self.assertEqual((self.root / "backup-version").read_text().strip(), "0.1.0")
        self.assertIn("STATUS=complete", (self.state / "last-upgrade.env").read_text())
        self.assertIn("PLATFORM_VERSION=" + self.version, (self.state / "current-release.env").read_text())
        self.assertIn("CUSTOM_SETTING=unchanged", self.config.read_text())
        self.assertIn("PLATFORM_VERSION=" + self.version, self.config.read_text())

    def test_wrong_architecture_and_downgrade_are_rejected(self):
        self.env["QA_ARCH"] = "linux/arm64"
        self.assertFalse(json.loads(self.cli("--plan", "--json").stdout)["ready"])
        self.assertIn("missing for linux/amd64", self.cli("--prefetch", ok=False).stderr)
        previous = self.state / "current-release.env"
        previous.write_text(previous.read_text().replace("PLATFORM_VERSION=0.1.0", "PLATFORM_VERSION=99.0.0"))
        self.assertIn("older than", self.cli("--plan", ok=False).stderr)
        self.assertEqual(self.config.read_bytes(), self.initial)

    def test_persist_only_release_keys_on_success(self):
        subprocess.run(["bash", "-ec", """
source scripts/lib.sh
source scripts/upgrade_bundle.sh
select_upgrade_bundle
verify_release_metadata
persist_upgrade_bundle
"""], cwd=self.deploy, env=self.env, check=True)
        content = self.config.read_text()
        self.assertIn("PLATFORM_VERSION=" + self.version, content)
        self.assertIn("SECRET_KEY=private-fixture", content)
        self.assertIn("CUSTOM_SETTING=unchanged", content)
        self.assertNotIn("PLATFORM_VERSION=0.1.0", content)
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
