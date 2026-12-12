# Release and Deployment Identity

Airalogy Platform identifies a deployable product as one indivisible release set rather than versioning Web and API independently in production.

## Identity layers

| Layer | Field | Purpose |
| --- | --- | --- |
| Product | `PLATFORM_VERSION` | User-facing semantic version |
| Source | Git tag and full Git SHA | Reproducible source identity |
| Release | SHA-256 of `release-manifest.json` | Binds API, Web, Protocol Executor, PostgreSQL, bundled object storage, and the Alembic revision |
| Deployment | `AIRALOGY_DEPLOYMENT_ID` | Identifies one installation without carrying customer semantics |

`AIRALOGY_DEPLOYMENT_ID` is an opaque value such as `dep_<32 random hexadecimal characters>`. Do not put customer, Lab, domain, address, or contract information in it. A commercial operator may privately map this ID to customer and support records; that mapping does not belong in this public repository.

Platform does not send deployment identity, customer data, or runtime status back to Airalogy by default. A deployment administrator must explicitly create and share a sanitized support bundle when remote support is needed.

## Internal deployment cadence

Frequent internal updates use the separate [internal application deployment workflow](./internal-deployment.md). They may share a development version while retaining distinct full commit SHAs and immutable image identities. They do not create GitHub Releases or push release tags. The public release gates below apply when publishing a complete product release; internal delivery has its own mandatory source, exact-artifact and recovery checks.

## Formal releases

`VERSION` is the canonical product version. A formal release synchronizes the root, API, Web, Compute Runner, Instrument Gateway and Instrument Interface package versions; moves both changelogs out of `Unreleased`; and creates an annotated `v<version>` tag from a clean verified commit. See the [v0.1.0 release overview](./releases/v0.1.0.md) for qualification boundaries.

The tag-triggered Release workflow verifies source CI evidence, deployment and release checks; builds multi-architecture API, Web, Protocol Executor, PostgreSQL, and bundled object-storage images; builds version-matched Compute Runner and Instrument Gateway wheels and source distributions; generates SBOM and provenance attestations; and assembles an immutable release package. Before packaging, the exact image set undergoes account/permission acceptance, backup/restore and same-release upgrade/rollback rehearsals. Test configuration, backups and state stay outside the archive; unexpected files and symbolic links block packaging. Production uses `image:version@sha256:digest`, never `latest` as its sole identity. Equipment hosts install the Gateway artifact attached to the same GitHub release and verify its release provenance before adding a local hardware adapter.

`scripts/release-ci.mjs` requires all nine registered source workflows for the exact clean Git SHA, including every browser shard and Linux/macOS job. Only this repository's `main` push or an explicit `main`/release-tag dispatch qualifies. The newest trusted run must be successful and no more than seven days old; missing, stale, incomplete, skipped or failed evidence blocks publication, without falling back to older success. If path filters did not schedule a required workflow, dispatch it at the exact release tag, wait for completion, then rerun the failed Release job without moving the tag. The verification receipt records workflow/run/attempt identities and workflow hashes as a Release workflow artifact.

This reuses completed source tests, lint and types rather than executing them again on the release path. It does not waive release metadata/lock checks, source provenance, external-image availability, exact-artifact acceptance or actual source-to-target migration/recovery evidence. Web assets compile natively on the build host because the output is architecture-independent; runtime images retain their target architectures. Production installs the validated artifacts and does not rebuild them.

A source checkout remains suitable for development and evaluation. It may be marked dirty and does not carry the verification meaning of a formal release manifest.

### Public prerelease packages

An internal installation may deliberately select an immutable prerelease package while validating new capabilities. Supported product versions are `MAJOR.MINOR.PATCH` and `MAJOR.MINOR.PATCH-{alpha,beta,rc}.N`, with `N >= 1`. Alpha denotes early evaluation, beta denotes broader testing, and rc means release candidate. These labels describe maturity; they do not certify readiness or reduce the release gates above. Do not use an rc label while known release-blocking work remains.

`VERSION`, JavaScript packages, Git tags and image tags use the product spelling, for example `0.5.0-beta.1` and `v0.5.0-beta.1`. Python package versions and wheel names use the equivalent PEP 440 spelling: `0.5.0a1`, `0.5.0b1` or `0.5.0rc1`. Bundled adapter manifests declare exact Gateway compatibility using that Python spelling. `scripts/check-version.mjs` checks this mapping; it is not independent component versioning.

Prereleases use a clean committed revision, annotated tag, fresh exact-commit source CI, immutable artifacts, provenance, acceptance and recovery evidence just like stable releases. The release manifest records `release_channel`. GitHub marks the release as a prerelease and does not select it as Latest; image publication omits the stable `MAJOR.MINOR` alias and retains the full-version and full-SHA tags. Selecting a prerelease never means installing whatever a branch or `latest` currently points to.

The current workflow publishes through the repository's GitHub Releases and container registry. A prerelease in a public repository is public, even when its intended deployment is internal. Review and authorize publication separately from private deployment; include only product source, artifacts and sanitized release notes. Keep deployment addresses, configuration, backup evidence and research data in private operational records.

For an internal instance carrying real research, record the selected version/SHA/artifact digests, verify the actual source-to-target migration and recovery point, and validate the affected user tasks after deployment. Publishing a prerelease does not update an instance automatically. Promotion to a stable version requires its own versioned release and checks; never move a published tag or relabel different bytes as the same release.

From v0.3.0, `platform-object-storage` is a fifth immutable image in the release set, containing the official MinIO server and mc client, their corresponding vendored source and license notices. Both storage image settings bind to that same digest. Upstream engine changes require separately approved fresh-storage migration and recovery evidence; normal application upgrades cannot silently reuse old MinIO data with a different engine. External OSS/RDS are unaffected.

Release metadata generation requires Node.js and Python 3.11+. The standard-library AST reader accepts annotated and ordinary literal Alembic declarations without executing migration modules. It checks ancestry, missing parents, duplicate revisions and cycles before selecting the single head. Non-literal declarations or `depends_on` relationships require explicit tooling support and block publication instead of being silently ignored.

The official `ghcr.io/airalogy/airalogy-engine:0.19.0` image supports both `linux/amd64` and `linux/arm64`. Platform pins its immutable SHA-256 manifest digest instead of relying on `latest`, so deployments on both architectures resolve to the same verified release identity.

### Layer reuse and upgrade traffic

The release job verifies the previous stable asset checksum, tag and commit. It reuses the executor, object storage or standalone API dependency stage by digest only for an ancestor release with matching build inputs. API code always comes from the target revision. The first release using a separate dependency stage builds it once. Changes to dependencies, mounted executor code or the relevant build files trigger a rebuild. Set the repository variable `PLATFORM_REFRESH_RUNTIMES=true` to refresh the bases for a release, then unset it.

The CI summary reports fresh and incremental compressed sizes and missing layers for amd64 and arm64 relative to the previous stable release. The checksummed `release-manifest.json` indexes the layers of both releases. See [single-organization upgrades](./single-lab-deployment.md#upgrade).

## Incident recovery and patch releases

This is the operating policy for maintainers; the checklist below is not a claim that every gate is automated. **Recover service separately from upgrading features.**

| Change | Delivery path |
| --- | --- |
| Compatible product defect fix | Regression test, patch release, then deploy the verified artifacts |
| Configuration, certificate, or missing matching image | Repair the environment, verify service, record the operational change; no automatic product version bump |
| Schema or data migration | Versioned release with compatibility assessment, migration rehearsal, and a data recovery plan |
| Urgent outage | Prefer a known-good compatible rollback; an explicitly authorized minimal emergency repair is temporary |

For example, a missing Protocol Executor image can be repaired by installing the image matching the running release. Improving the product's startup validation or error handling is a separate source fix and release. Do not bundle a broad feature/schema upgrade into that recovery.

### Hotfix lifecycle

1. Record the deployed version, SHA, artifact digests, database revision, impact, and sanitized diagnosis. Classify the cause before changing anything.
2. If development has moved ahead, branch from the deployed release (for example, `codex/hotfix-executor-startup`), not from unreleased feature work. Keep the fix, regression tests, and bilingual release notes focused. Apply the fix to the development branch as well.
3. Use a patch version for compatible fixes (for example, `0.2.0` to `0.2.1`); assess compatibility rather than labeling every urgent change a patch. Follow the formal release procedure above, including component versions and lockfiles. Published tags and artifacts are immutable.
4. Run focused regression tests first, then affected integration/security checks and required release gates. Local hooks provide early feedback; hosted CI and release checks remain required. Do not bypass failures to publish.
5. Validate the exact release artifacts in isolation and rehearse the actual deployed-to-target migration when relevant. Same-release upgrade tests do not qualify an older production schema. Record backup and recovery evidence before authorizing cutover.
6. Schedule any required write pause, obtain a final suitable recovery point, deploy the validated artifacts, and verify version identity, health, errors, and critical user flows such as Protocol saving and Record submission. Use designated test assets without modifying user research data.
7. Close the incident only after recording the result, remaining risks, and rollback disposition. For emergency server changes, reconcile source, tests, documentation, and reproducible deployment first. A published release is not evidence of deployment; a healthy endpoint alone is not evidence that the original task works.

### Backup and rollback gate

- Cloud replication or multi-zone redundancy does not itself establish historical recovery. Verify the actual backup policy, latest successful backup, retention, recoverable time range, restore permissions, and a successful restoration. For object storage, verify version history or a separate backup and its lifecycle rules.
- A verified cloud recovery point may satisfy the gate; a second full backup is not mandatory for every deployment. For a substantial migration or an unproven cloud recovery path, retain a dedicated pre-upgrade export/backup and rehearse restoration. A same-host copy is useful for rollback but is not independent disaster recovery.
- Cover the database, referenced files, configuration, and matching application artifacts. Document cross-store consistency and the write-pause strategy; unrelated live snapshots are not automatically one consistent recovery point.
- Decide whether the old application can run against the migrated schema. If not, image rollback alone is unsafe. Specify restore-to-new-database or other tested recovery steps, expected recovery time, and treatment of writes made after cutover. Do not automatically restore over production or discard new writes.
- Keep cloud database and object-storage infrastructure unless their replacement is a separately planned change. An application release does not authorize database engine downgrades or replacing external storage with bundled defaults.

### Private operational change record

Keep one restricted record per incident/deployment with: owner and approval; impact and cause; before/after version, SHA, artifact digests and schema; change classification and source fix; verification evidence; backup time and restore rehearsal; maintenance/write pause; rollback triggers and steps; post-cutover checks; and follow-up owner. Production addresses, credentials, data, backup paths, and unsanitized logs must not be placed in public issues, release notes, or this repository. Public changelogs describe the product fix, not the deployment topology.

## Deployment commands and support artifacts

### Local private operations directory

One public source repository can also contain local-only operational files in `.private/ops/<instance>/`. Keep reusable deployment scripts and sanitized examples in the tracked `deploy/` directory; keep instance configuration, credentials, deployment receipts and recovery evidence in `.private/`. This directory is excluded from Git and Docker build contexts. The exclusion does not encrypt files or remove material already committed to Git history, and must not be bypassed with force-add.

Create the local directories with owner-only access:

```bash
umask 077
mkdir -p .private/ops/team
chmod 700 .private .private/ops .private/ops/team
git check-ignore .private/ops/team/README.md
git ls-files -- .private/
```

The last command must produce no output. Keep a deployment record with the source commit, image digests, configuration revision, migration/recovery evidence and verification result for each update. Record secret references rather than secret values in receipts.

Git commits, clones and worktrees do not preserve these files. Maintain a separate encrypted backup and test recovery; record when and where that backup was verified in the private directory. Back up application data separately. Avoid `git clean -fdx` and other ignored-file cleanup against a checkout containing operations records; do not store permanent records in `.cache/`. When using multiple worktrees, choose one persistent checkout for private operations and refer to it explicitly. Transfer only the required deployment files, not the whole checkout: Git and Docker exclusions do not automatically apply to custom archive or upload commands.

### Release package commands

After extracting a formal release package and completing `.env`, run:

```bash
./platformctl preflight
./platformctl install
./platformctl status
```

`GET /system/version` reports the product version, tag, Git SHA, build time, dirty state, release-manifest digest, Alembic revision, and opaque deployment ID. `platformctl status` verifies the running API against the release manifest.

Create an explicitly shared diagnostic artifact with:

```bash
./platformctl support-bundle
```

The bundle contains release identity, opaque core-image IDs and digests, database revision, and service health. It excludes image repository names, `.env`, secrets, logs, database contents, Records, attachments, user identities, and customer names. Treat it as restricted operational material nonetheless.

`AIRALOGY_STATE_DIR` retains the current release, install/upgrade/rollback events, release-manifest snapshots, and failure-recovery evidence. It stores neither secrets nor customer business information.
