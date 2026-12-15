# Internal application deployment

Use one public source repository. Keep each instance's access, targets, backups and acceptance evidence in an ignored, access-restricted private directory with a separate encrypted backup. Never pass instance secrets to frontend builds. Configure `git config --local airalogy.privatePatterns /absolute/private/patterns` with one literal per line for local-only host and path checks. The built-in checks cover common files and key formats. Review every diff as these checks cannot identify all private information.

Run `python3 deploy/internal/platform-internal.py plan --base FULL_DEPLOYED_SHA` on the clean reviewed main commit. The web and application routes can reuse cached build layers. Reuse an executor only if its inputs and image identity verify. Migration requires a verified restore and a rehearsal from the deployed revision. Manual changes require separate review. Always qualify the exact artifacts before private cutover. Pushing source alone never updates an instance.

Frequent internal deployments can share a development version such as `0.5.0-beta.1`. Identify each by its full committed SHA, immutable image IDs and source/image archive hashes. Image tags include the full version and SHA; never overwrite them. This path does not push release tags or create GitHub Releases. Public product publication retains the [formal release gates](./release-and-deployment-identity.md).

The initial fast path supports healthy, existing, same-schema installations. Build API and Web for the target architecture; retain the existing database, Redis and object storage. Reuse the executor only when its labeled source commit is available and its Dockerfile, dependencies and mounted execution code match exactly. API and Web are rebuilt so diagnostics identify the candidate. Changed migrations, database images, storage or base Compose definitions block this path and require a separate source-to-target migration/recovery plan.

From the clean candidate checkout:

```bash
python3 deploy/internal/platform-internal.py prepare \
  --base <full-deployed-SHA> --platform linux/amd64 \
  --web-origin https://workspace.example.org \
  --output /private/ops/candidate \
  --reuse-executor <verified-executor-image>
```

Omit executor reuse to rebuild it. The tool exports only selected images and committed API/deployment source, and binds their bytes in a private manifest. It neither publishes nor connects to production. Store credentials, instance configuration and evidence under persistent ignored `.private/ops/<instance>/`, outside build contexts. Investigate failed builds before retrying with a new output directory; existing image identities cannot be overwritten.

Review the actual deployed-to-candidate diff and run applicable version/lock, unit/type, permission and browser checks. The delivery tool tests are `python3 -m unittest discover -s tests/deployment`. Reuse successful results for the same exact candidate; changing the commit invalidates receipts. Record real reviewed commands:

For local source checks, use the shared runner, for example `node scripts/pre-push.mjs --check types` and `node scripts/pre-push.mjs --check api-tests`. The runner and pre-push reuse the most recent successful result for at most 24 hours, only for the same clean commit, working directory, command, environment, tool binaries and installed dependency metadata. Logs are bound by SHA256 under ignored `.cache/local-checks/`; environment values and credentials are not written to receipts. Dirty/untracked source, changed configuration, a failed/interrupted retry, missing or altered logs, or expired evidence require a real run. Use `--fresh` to force one. Commands run directly outside this runner do not produce reusable receipts.

This cache is local feedback, not release certification or a cache of build artifacts. CI, live image availability, real database integration, browser/artifact acceptance and recovery checks are never reused through it. No cache is used when `CI`, `GITHUB_ACTIONS` or `RESOURCE_TEST_DATABASE_URL` is set. Internal artifact/migration/recovery receipts below remain separate requirements.

Hosted checks run for affected pull requests and pushes to `main`, with manual dispatch retained. Development-branch pushes no longer launch a duplicate copy of the PR suite. A merged main revision is still independently checked; unchanged job names and formal release gates remain in place. Superseded research/network validation runs are cancelled, while release publication is not. Internal deployments do not wait for all hosted workflows; public releases still require the exact-commit source CI evidence defined in `scripts/release-ci.mjs`.

```bash
python3 deploy/internal/platform-internal.py check --bundle /private/ops/candidate --name source -- bash /private/ops/check-source.sh
python3 deploy/internal/platform-internal.py check --bundle /private/ops/candidate --name artifact-acceptance -- bash /private/ops/check-artifacts.sh
python3 deploy/internal/platform-internal.py check --bundle /private/ops/candidate --name recovery -- bash /private/ops/check-recovery.sh
python3 deploy/internal/platform-internal.py ready --bundle /private/ops/candidate
```

Source checks must use the exact clean checkout. Artifact acceptance loads the exact archived images and checks affected authenticated save/reload and permission flows with isolated synthetic data. Recovery checks establish an applicable recovery point, database restoration, file/Protocol integrity, old-application compatibility and treatment of new writes. A health probe alone is not acceptance. Missing, failed, mismatched or older-than-24-hour receipts block readiness; a failed retry replaces prior success.

## Deliver through private GHCR

For connected installations, distribute the qualified API, Web and Protocol executor images through GHCR. Keep the full offline bundle on the build machine. The instance adapter uses the same manifest image IDs at cutover.

1. On the build machine, sign in to Docker with package write access and to the GitHub CLI with access to the package metadata. The default destination is the private organization container package `ghcr.io/airalogy/airalogy-platform`. To use another, pass `--repository ghcr.io/<organization>/<private-package>` to both commands below. For first use, select an existing private package or initialize a dedicated package with a non-sensitive image and verify its **Private** visibility. The receiving server only needs Docker package read access.
2. After `ready` succeeds, run the following on the build machine. It pushes the accepted image IDs, pulls back the returned digests, verifies their identities and writes `ghcr.json`. Delivery of the same images can be retried.

   ```bash
   python3 deploy/internal/platform-internal.py publish-ghcr --bundle /private/ops/candidate
   ```

3. Transfer `manifest.json`, `ghcr.json`, `source.tar.gz` and all required `check-*.json` and `check-*.log` files to a dedicated candidate directory over a trusted private channel. Check logs may contain instance details. Only images go to GHCR. Connected delivery can omit `images.tar`.
4. Run the matching deployment tool on the receiver. It verifies the source archive and check receipts, pulls each digest for the target architecture, then compares the image IDs, architecture and source revisions to the accepted manifest. Continue with the instance cutover after this succeeds. For offline delivery, transfer the original `images.tar`, run `docker image load -i /private/ops/candidate/images.tar` and run the existing `ready` command. Both paths use the same accepted images and receipts.

   ```bash
   python3 deploy/internal/platform-internal.py pull-ghcr --bundle /private/ops/candidate
   ```

To build the executor from a private mirror, copy the complete official `python:3.13.5-slim` multi-platform index and layers to GHCR with their original digests. Pass `--executor-python-repository ghcr.io/<organization>/<python-package>` to `prepare`. Both Dockerfile stages use the pinned index digest. The default source is the official Python repository.

## Instance cutover

Readiness does not perform cutover. A private instance adapter rechecks deployed SHA, configuration, schema and supporting images for drift; verifies transferred artifacts and mounted source; obtains a final consistent recovery point; preserves old configuration/images; and replaces only application services by exact image IDs with no build/pull. It must not replace infrastructure or restore over production data automatically. For compatible same-schema failures, restore the previous application and preserve new writes. Verify identity, health, existing data and affected user tasks after cutover, then retain the private receipt.

Keep recoverable source, artifacts and configuration in an independent encrypted backup. The tool does not replace a backup system. Public release notes and complete distributable packages are prepared at a later external release milestone.

## Additive schema delivery

For a reviewed additive schema upgrade, pass `--migration-plan /private/ops/migration-plan.json` to `prepare`. This is a separate migration lane, not a relaxation of the same-schema path. The private JSON identifies exact `base_commit` and `target_commit`, `source_revision` and `target_revision`, the complete `changed_paths`, and concrete `backup_plan`, `migration_validation`, `rollback_policy` and `write_impact`. Only newly added migration files and model registration changes are supported; edits to prior migrations or infrastructure still require another procedure.

The plan is embedded in the immutable candidate manifest and requires an additional exact-artifact `check --name migration` receipt. Restore the source database independently, verify its revision and existing data, run the target migration using the candidate image/source, and compare data and permission behavior. Readiness rejects missing migration evidence. Recovery must consider application-level permissions as well as SQL compatibility: a pre-meeting application cannot safely serve a database after restricted meetings have been created. Never automatically downgrade populated meeting tables or restore over writes after cutover.

## Retaining internal artifacts

The Linux host needs Python 3.11+, Docker CLI access, local readiness and version endpoints, `ops/identity.json`, `candidates/<commit>/manifest.json` and the deployment lock at `ops/internal-deploy.lock`. Retain the accepted image archive on the build host and back it up independently. Verify its bytes there and produce a receipt bound to the exact manifest.

```bash
python3 deploy/internal/retention.py --attest "$BUNDLE" > retention-archive.json
```

Send this receipt alongside the other checks to the corresponding server candidate directory over the trusted operations channel. Keep the receipt only as long as the archive exists. It proves integrity at verification time. An instance adapter may maintain independently verified receipts keyed by full commit in `ops/retention-archives.json`. Legacy transfers also require verified reconstruction, layer hashes and delta digests. Missing receipts cause candidates to be skipped.

```bash
python3 deploy/internal/retention.py --root "$INSTANCE_ROOT" --port "$LOCAL_PORT"
```

Review the preview before adding `--apply`. Schedule outside backup windows. The default minimum age is seven days. Collect stderr for low storage warnings below 15 GiB. Live and rollback revisions, API and Web images used by any container, bind mounts and newer candidates remain protected. Pin additional candidates with a `.retain` file or `--keep <commit>`. The tool leaves databases, volumes, business backups, source, receipts and executors intact. Lock contention, health failures, identity drift or verification failures stop processing. Investigate the last completed operation and preview again before resuming.

## Receipt retirement and storage checks

Before staging an update, verify the active and rollback archives and available disk space. Supply the full live commit. A failed check blocks deployment. Repeat the check with the new live commit after acceptance.

```bash
python3 deploy/internal/retention.py --root "$INSTANCE_ROOT" --port "$LOCAL_PORT" --expect-live "$LIVE_SHA" --check-space
```

Before retiring an archive, check every incremental recipe and its base. Verify replacement copies or revoke all affected receipts, including transitive dependents. Preview the list first. Repeat the command with `--apply` only after review. Repeat `--revoke` for more commits.

```bash
python3 deploy/internal/retention.py --root "$INSTANCE_ROOT" --port "$LOCAL_PORT" --expect-live "$LIVE_SHA" --revoke "$RETIRED_SHA"
```

Revocation never collects artifacts. It records the old receipt in `ops/retention-revoked.json` before removing the active index entry. That record overrides candidate receipts and stale restored indexes. Keep it with the instance. The tool takes the backup and deployment locks itself. Do not pre-lock those files in a scheduler. Exit code 75 indicates lock contention.
