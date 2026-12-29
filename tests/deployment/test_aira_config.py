"""Exercise the public offline migration and the upgrade/rollback file handoff."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "single-lab"


class AiraConfigTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.env = self.root / "instance.env"
        self.backup = self.root / "snapshot.env"
        self.settings = {
            **os.environ,
            "AIRALOGY_ENV_FILE": str(self.env),
            "AIRALOGY_STATE_DIR": str(self.root),
            "PLATFORM_VERSION": "2.0.0",
        }
        self.prefix = (
            f"AIRALOGY_STATE_DIR={self.root}\r\n"
            "# MASTERBRAIN_CALL_MODE=unused\r\n"
            'OTHER="private-fixture\r\nMASTERBRAIN_CALL_MODE=inside-secret\r\nend"\r\n'
            "CHAT_API_ENDPOINT=https://example.invalid\r\n"
        ).encode()

    def invoke(self, *args, public=False, ok=True):
        command = ([DEPLOY / "platformctl", "migrate-aira"] if public else
                   [sys.executable, DEPLOY / "scripts/aira_config.py", self.env])
        result = subprocess.run([*command, *args], env=self.settings, text=True, capture_output=True)
        self.assertNotIn("private-fixture", result.stdout + result.stderr)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout.strip()

    def test_full_migration_preserves_file_and_can_be_repeated(self):
        legacy = (
            "export MASTERBRAIN_CALL_MODE = 'external' # remote\r\n"
            ' MASTERBRAIN_OPENCODE_BIN="/opt/with spaces/bin"\r\n'
            "MASTERBRAIN_OPENCODE_DIR=/tmp/private-fixture\r\n"
            "MASTERBRAIN_OPENCODE_STARTUP_TIMEOUT_SECONDS=50\r\n"
            "MASTERBRAIN_CODE_EDIT_IDLE_TIMEOUT_SECONDS=120\r\n"
            "MASTERBRAIN_CODE_EDIT_MAX_MANAGED_RUNTIMES=8\r\n"
            "MASTERBRAIN_CODE_EDIT_MAX_MANAGED_RUNTIMES_PER_NAMESPACE=3"
        ).encode()
        original = self.prefix + legacy
        self.env.write_bytes(original)
        self.invoke(public=True)
        self.invoke("--require-current", ok=False)
        self.assertEqual(self.env.read_bytes(), original)
        self.invoke("--apply", self.backup, public=True)
        self.assertEqual(self.backup.read_bytes(), original)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        migrated = self.prefix + legacy.replace(b"MASTERBRAIN_", b"AIRA_")
        self.assertEqual(self.env.read_bytes(), migrated)
        self.invoke("--require-current")
        self.invoke("--apply", self.backup, public=True)
        self.assertEqual(self.invoke("--stage", self.root), "")
        self.assertEqual(self.env.read_bytes(), migrated)
        self.assertEqual(self.backup.read_bytes(), original)

    def test_conflicts_duplicates_and_references_fail_before_backup(self):
        for invalid in [
            "MASTERBRAIN_OPENCODE_DIR=private-fixture\nAIRA_OPENCODE_DIR=/other",
            "MASTERBRAIN_CALL_MODE=package\nMASTERBRAIN_CALL_MODE=package",
            "AIRA_CALL_MODE=external\nAIRA_CALL_MODE=package",
            "MASTERBRAIN_CALL_MODE=typo",
            "MASTERBRAIN_CALL_MODE=external\nVAR=$MASTERBRAIN_CALL_MODE",
            "MASTERBRAIN_CALL_MODE=external\nOTHER='unclosed",
        ]:
            with self.subTest(invalid=invalid):
                original = self.prefix + invalid.encode()
                self.env.write_bytes(original)
                self.invoke("--apply", self.backup, public=True, ok=False)
                self.assertEqual(self.env.read_bytes(), original)
                self.assertFalse(self.backup.exists())

    def test_empty_mode_and_escaped_quotes_in_other_values(self):
        original = self.prefix + b'PATH_HINT="example\\\\"\nMASTERBRAIN_CALL_MODE=\n'
        self.env.write_bytes(original)
        self.invoke("--apply", self.backup, public=True)
        self.assertEqual(self.env.read_bytes(), self.prefix + b'PATH_HINT="example\\\\"\nAIRA_CALL_MODE=\n')

    def test_backup_collision_does_not_overwrite_or_follow_symlinks(self):
        original = self.prefix + b"MASTERBRAIN_CALL_MODE=external"
        self.env.write_bytes(original)
        self.backup.symlink_to(self.env)
        self.invoke("--apply", self.backup, public=True, ok=False)
        self.assertEqual(self.env.read_bytes(), original)

    def test_upgrade_stages_commit_checks_edits_and_rollback_keeps_user_changes(self):
        original = self.prefix + b"PLATFORM_VERSION=1.0.0\nMASTERBRAIN_CALL_MODE=external\n"
        self.backup.write_bytes(original)
        target = self.root / "real.env"
        target.write_bytes(original)
        self.env.symlink_to(target)
        staged = Path(self.invoke("--stage", self.root))
        self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
        self.assertEqual(staged.read_bytes(), self.prefix + b"PLATFORM_VERSION=1.0.0\nAIRA_CALL_MODE=external\n")
        self.assertEqual(target.read_bytes(), original)
        commit = ("--commit", staged, "--release-keys", "PLATFORM_VERSION")
        target.write_bytes(original + b"OTHER_CHANGE=1\n")
        self.invoke(*commit, ok=False)
        self.assertEqual(target.read_bytes(), original + b"OTHER_CHANGE=1\n")
        target.write_bytes(original)
        self.invoke(*commit)
        self.assertTrue(self.env.is_symlink())
        self.assertEqual(target.read_bytes(), self.prefix + b"AIRA_CALL_MODE=external\nPLATFORM_VERSION=2.0.0\n")
        target.write_bytes(target.read_bytes().replace(b"example.invalid", b"updated.invalid"))
        for _ in range(2):
            self.invoke("--rollback-from", self.backup)
            self.assertEqual(target.read_bytes(), self.prefix.replace(b"example.invalid", b"updated.invalid")
                             + b"MASTERBRAIN_CALL_MODE=external\nPLATFORM_VERSION=2.0.0\n")

    def test_equal_aliases_collapse_and_source_upgrade_needs_no_release_overlay(self):
        original = self.prefix + b'MASTERBRAIN_CALL_MODE="external"\nAIRA_CALL_MODE=external # keep\n'
        self.env.write_bytes(original)
        self.backup.write_bytes(original)
        staged = self.invoke("--stage", self.root)
        self.invoke("--commit", staged)
        self.assertEqual(self.env.read_bytes(), self.prefix + b"AIRA_CALL_MODE=external # keep\n")
        self.invoke("--rollback-from", self.backup)
        self.assertIn(b"MASTERBRAIN_CALL_MODE=external", self.env.read_bytes())
        self.assertIn(b"AIRA_CALL_MODE=external", self.env.read_bytes())
