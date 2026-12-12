import gzip
import hashlib
import importlib.util
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "retention", Path(__file__).resolve().parents[2] / "deploy/internal/retention.py"
)
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)


class RetentionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ops = self.root / "ops"
        self.ops.mkdir()
        self.args = Namespace(
            root=self.root, port=4000, keep=[], days=7, warn_gib=1, apply=True
        )
        self.mounted = self.enterContext(
            patch.object(retention, "mounted_candidates", return_value=set())
        )
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.old = self.candidate("a", "2025-01-01")
        self.previous = self.candidate("b", "2025-01-02")
        self.live = self.candidate("c", "2025-01-03", base=self.previous)
        self.pending = self.candidate("d", "2025-01-04")
        (self.ops / "identity.json").write_text(json.dumps({"commit": self.live.name}))
        self.version = self.enterContext(
            patch.object(
                retention,
                "check_live",
                return_value={
                    "release_manifest_sha256": retention.digest(
                        self.live / "manifest.json"
                    )
                },
            )
        )
        self.used = {"c-api", "c-web"}
        self.running = self.enterContext(
            patch.object(
                retention,
                "running",
                side_effect=lambda: (self.used.copy(), self.used.copy()),
            )
        )
        self.actions = []
        self.enterContext(patch.object(retention, "docker", side_effect=self.docker))

    def candidate(self, key, date, base=None):
        d = self.root / "candidates" / (key * 40)
        d.mkdir(parents=True)
        m = {
            "commit": d.name,
            "schema": "airalogy.internal-deployment.v1",
            "version": "1.0",
            "github_release": False,
            "base_commit": base.name if base else "0" * 40,
            "created_at": date + "T00:00:00+00:00",
            "images_archive_sha256": hashlib.sha256(b"images").hexdigest(),
            "images": {
                role: {
                    "reference": f"airalogy-platform-internal-{role}:1.0-{d.name}",
                    "image_id": f"{key}-{role}",
                    "source_commit": d.name,
                    "reused": False,
                }
                for role in ("api", "web", "executor")
            },
        }
        (d / "manifest.json").write_text(json.dumps(m))
        (d / "images.tar").write_bytes(b"images")
        (d / "images.tar.gz").write_bytes(gzip.compress(b"images"))
        (d / "retention-archive.json").write_text(json.dumps(retention.attest(d)))
        (d / "backup.tar.gz").write_bytes(b"private")
        return d

    def docker(self, *args):
        if args[:2] == ("image", "ls"):
            return "\n".join(
                f"{item['reference']} {item['image_id']}"
                for item in retention.manifest(self.old)["images"].values()
            )
        if args[:2] == ("image", "inspect"):
            role = args[-1].split(":")[0].split("-")[-1]
            return f"a-{role} {self.old.name} 1"
        self.actions.append(args)

    def run_gc(self):
        retention.collect(self.args)

    def test_preview_and_exact_scope(self):
        self.args.apply = False
        self.run_gc()
        self.assertTrue((self.old / "images.tar.gz").exists())
        self.assertEqual(self.actions, [])
        self.args.apply = True
        self.run_gc()
        self.assertEqual(
            self.actions,
            [
                ("image", "rm", "--no-prune", "a-api"),
                ("image", "rm", "--no-prune", "a-web"),
            ],
        )
        self.assertFalse((self.old / "images.tar.gz").exists())
        for d in [self.live, self.previous, self.pending]:
            self.assertTrue((d / "images.tar.gz").exists())
        self.assertEqual((self.old / "backup.tar.gz").read_bytes(), b"private")
        self.assertTrue((self.old / "images.tar").exists())

    def test_in_use_unarchived_and_pinned_skip(self):
        self.used.add("a-web")
        self.run_gc()
        self.used.remove("a-web")
        self.args.keep = [self.old.name]
        self.run_gc()
        self.args.keep = []
        (self.old / ".retain").touch()
        self.run_gc()
        (self.old / ".retain").unlink()
        (self.old / "retention-archive.json").unlink()
        self.run_gc()
        self.assertTrue((self.old / "images.tar.gz").exists())
        self.assertFalse(self.actions)

    def test_receipt_or_live_drift_fails_before_removal(self):
        self.version.return_value = {"release_manifest_sha256": "changed"}
        with self.assertRaises(ValueError):
            self.run_gc()
        self.version.return_value = {
            "release_manifest_sha256": retention.digest(self.live / "manifest.json")
        }
        (self.old / "images.tar.gz").write_bytes(gzip.compress(b"corrupt"))
        with self.assertRaises(ValueError):
            self.run_gc()
        self.assertFalse(self.actions)
        self.assertTrue((self.old / "images.tar.gz").exists())

    def test_new_container_blocks_cutover_race(self):
        self.running.side_effect = [(self.used, self.used), ({"a-api"}, set())]
        with self.assertRaises(ValueError):
            self.run_gc()
        self.assertFalse(self.actions)
        self.assertTrue((self.old / "images.tar.gz").exists())

    def test_bad_local_archive_refused(self):
        (self.old / "images.tar").write_bytes(b"error")
        with self.assertRaises(ValueError):
            retention.attest(self.old)

    def test_no_symlinks_or_unlisted_blobs(self):
        cache = self.old / "layer-cache"
        cache.mkdir()
        blob = cache / hashlib.sha256(b"verified").hexdigest()
        blob.write_bytes(b"verified")
        unknown = cache / ("f" * 64)
        unknown.write_bytes(b"unknown")
        link = cache / ("e" * 64)
        link.symlink_to(self.old / "backup.tar.gz")
        proof = retention.attest(self.old)
        proof["layers"] = [blob.name, link.name]
        (self.old / "retention-archive.json").write_text(json.dumps(proof))
        self.run_gc()
        self.assertFalse(blob.exists())
        self.assertTrue(unknown.exists())
        self.assertTrue(link.is_symlink())

    def test_bad_delta_recipe_and_wrong_rollback_block_run(self):
        rollback = self.ops / "rollbacks" / ("20251101T000000Z-" + "a" * 12)
        rollback.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Rollback"):
            self.run_gc()
        rollback.rmdir()
        (self.old / "image-delta.tar.gz").write_bytes(gzip.compress(b"more"))
        proof = retention.attest(self.old)
        proof["delta"] = {
            "parts": "incorrect",
            "raw": hashlib.sha256(b"more").hexdigest(),
        }
        (self.old / "retention-archive.json").write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "Delta"):
            self.run_gc()
        self.assertFalse(self.actions)

    def test_mounted_candidate_is_untouched(self):
        self.mounted.return_value = {self.old.name}
        self.run_gc()
        self.assertTrue((self.old / "images.tar.gz").exists())
        self.assertFalse(self.actions)
