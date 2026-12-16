"""Manifest for relational tests which use only metadata, without a bucket."""

from hashlib import sha256


def fixture_manifest(project_id):
    return {
        "format": 1,
        "project": str(project_id),
        "files": {"protocol.aimd": {"size": 0, "sha256": sha256(b"").hexdigest()}},
    }
