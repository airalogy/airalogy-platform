# Protocol source storage and recovery

Every edition uses the same storage model. A release stores its complete set of paths, sizes and SHA-256 digests in the database. Identical files share an object within a Project. Forks into other Projects have independent copies. Downloads assemble a ZIP on demand. Protect signed download links as credentials for their one-hour lifetime.

## Offline upgrade to 0116

Restore a consistent backup into an isolated database and bucket and rehearse the procedure there first. For cutover, stop writes and workers and take a fresh backup of PostgreSQL and the entire bucket, including `protocols/` and `protocol-sources/`. Keep enough space for both generations and temporary extraction. Archive original ZIPs separately if their exact bytes are required. Disable age-based expiration of source objects.

Run these commands in the new API environment against the matching database and bucket. Run preflight on the old schema and proceed only if it succeeds.

```sh
python -m app.cli.protocol_sources --preflight
alembic upgrade head
python -m app.cli.protocol_sources
```

Preflight reads all archives and checks paths and limits of 4096 entries and 100 MiB uncompressed per package. Migration takes an exclusive lock on the version table and verifies every converted release, including soft-deleted Protocols. Missing, damaged or unsafe sources block migration. Restore trusted originals before retrying. A failed transaction leaves the archives intact and newly written objects available for reuse. The running application reads only manifests. Check historical downloads, Record associations, cross-Project forks and execution before reopening writes.

## Retiring old archives and unused files

Use a dedicated complete bucket and database. Store reports in a private location using new filenames. Run the first command on the upgraded isolated restore. Run the second on the upgraded live data.

```sh
python -m app.cli.protocol_sources --restore-report /private/path/restore.json
python -m app.cli.protocol_sources --plan /private/path/plan.json
```

Review the plan, wait at least seven days and confirm the backup is recoverable. Pause writes during cleanup.

```sh
python -m app.cli.protocol_sources --apply /private/path/plan.json --restored /private/path/restore.json
python -m app.cli.protocol_sources
```

Old ZIPs and cached media copies must match the independent restore and pass a fresh content check. Unreferenced source files must already be at least seven days old at planning time. Cleanup rechecks all references under a Project lock and retains files used by soft-deleted Protocols. Interrupted cleanup can resume with the same plan. Never use a partial restore to clean a shared bucket.

## Rollback to 0115

Stop writes, back up the current database and bucket together and reserve space for rebuilt archives. Use the new API environment.

```sh
python -m app.cli.protocol_sources --materialize
alembic downgrade 0115_work_numbers
python -m app.cli.protocol_sources --preflight
```

Materialization keeps manifests and rebuilds only missing ZIPs. Downgrade verifies each archive against its manifest before dropping the column. Source file bytes are preserved. Archive metadata and compression may differ. Check downloads and execution with the old application before resuming writes. If restoring a pre-upgrade backup instead, separately preserve and reconcile writes since cutover.
