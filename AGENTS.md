# Repository Working Rules

## Scope and ownership

- Treat this repository as the source of truth for Airalogy Platform product code, deployment behavior, release notes, and operational fixes.
- Read the relevant objective, specification, and nearby documentation before changing a subsystem.
- Preserve unrelated user changes. Stage and commit only the files that belong to the accepted change.

## Branches and worktrees

- Inspect existing branches, worktrees and local changes before starting. When a task needs isolation, create a dedicated `codex/<task>` branch and worktree. Keep track of which ones this task created.
- After the task is merged into `main` and all relevant CI checks pass, fetch the latest `origin/main`. Return the primary working directory to `main` and fast-forward it when safe. For a bare repository, use the designated `main` worktree.
- Before cleanup, verify that `main` contains all changes through the current task branch tip, including any commits made after review. For squash or rebase merges, verify equivalent changes. Check for staged, unstaged, untracked and valuable ignored files, active use and open pull requests that depend on the branch.
- Promptly remove only the temporary local worktrees and branches created for this task once those checks pass. If work is uncommitted, unmerged or still in use, or verification or fast-forward fails, preserve it and report what remains and why. Never force cleanup or reset local changes.
- After merging, check whether GitHub removed the PR head automatically. Refresh remote refs and check open PRs that use the branch as either head or base. Preserve default, protected and still-needed branches. If a temporary remote branch remains, verify its current tip was fully integrated and that CI passed. Remove it only with explicit authorization and an expected-tip check. If its tip changed, stop and reassess. Verify the remote result and prune stale tracking refs.
- Do not delete remote branches, another task’s branches or worktrees, or production data or backups without explicit authorization.

## Versioning

- `VERSION` is the canonical Airalogy Platform product release version.
- `apps/api/pyproject.toml`, the root `package.json`, and `apps/web/package.json` track component versions. Keep them aligned with the product version at release time unless a component is intentionally released independently.
- Ordinary feature, fix, and dependency commits update the `Unreleased` section of both changelogs when they affect shipped behavior. Do not bump the product version in every development commit.
- A public release change must:
  - choose the SemVer increment from the shipped compatibility impact;
  - update `VERSION` and every component version included in the release;
  - move the relevant changelog entries from `Unreleased` into the new release section;
  - create an annotated Git tag named `v<version>` from the verified release commit.

## Internal deployments

- Internal deployments do not create or push release tags or GitHub Releases. A development version may span many deployments; identify each by its full committed SHA and immutable image IDs.
- Follow `docs/en/internal-deployment.md` for the application-only fast path. Its exact-candidate source, artifact acceptance and recovery receipts replace the public-publication CI gate for this private delivery path only; failures remain blockers.
- Reuse an executor only after comparing its source inputs. Database/schema or infrastructure changes require a separate migration/recovery plan rather than the same-schema fast path.

## Dependency consistency

- Production dependency changes must update their lockfiles, affected runtime manifests, tests, and `Unreleased` changelog entries.
- When the same dependency is declared for multiple runtimes, keep the versions aligned or document and test the intentional compatibility range.
- The API host and isolated Protocol executor must use the same exact Airalogy version. Keep the automated consistency test passing.
- Prefer one generated or shared dependency source over manually duplicated pins when the build tooling can support it safely.

## Deployment identity

- Before performing deployment or maintenance, consult the applicable private operational instructions when available (`.private/ops/AGENTS.md` and `.private/ops/<instance>/README.md` in the primary checkout).
- Deploy production from a clean, committed revision and record both the Platform version and Git SHA.
- Treat an emergency server fix as temporary until the corresponding source change is committed and deployed reproducibly.
- Tag deployable images with the Platform version and an immutable Git SHA. `latest` may be a convenience alias, but must not be the only deployment identity.
- Rebuild the Protocol executor image whenever its Dockerfile, dependency manifest, or mounted executor code changes incompatibly.

## Verification and commits

- Run the smallest relevant tests first, then the broader release checks required by the affected subsystem.
- Default pre-push provides fast, affected local feedback. Use `pnpm prepush:affected` for extended affected checks and `pnpm prepush:full` for the complete local suite; a successful push is not release approval.
- Require a successful `Verification / ci-gate` for the current PR revision. Update `scripts/pre-push-tiers.mjs` and its tests when adding a suite. Review nightly failures before deployment. PR reuse on main and scheduled runs never qualify a release.
- Release reuse of source CI requires fresh, successful checks for the exact clean commit through `scripts/release-ci.mjs`. Missing, stale, skipped, or failed evidence blocks publication; immutable-artifact acceptance and recovery checks remain mandatory.
- Treat failed hooks, migrations, image builds, and deployment checks as blockers until their cause is identified.
- Run `git diff --check`, inspect the staged diff, and keep operational fixes separate from unrelated feature work.

## Production incidents and patch releases

- Follow `docs/en/release-and-deployment-identity.md` (Chinese equivalent: `docs/zh/release-and-deployment-identity.md`) for incident classification, release gates, backup evidence, and recovery.
- Separate incident recovery from feature upgrades. A production hotfix branches from the deployed release (use `codex/hotfix-*`), contains only the necessary fix and regression coverage, and is also applied to the development branch.
- Ship compatible product fixes as patch releases. Configuration or missing-artifact repairs do not inherently require a product version bump, but must have a private operational change record and a reproducible deployment procedure.
- Never overwrite a published release tag or artifact. Deploy the same immutable artifacts that passed validation; failed checks block routine publication and deployment.
- Prefer a verified compatible rollback during an incident. Direct server edits are emergency-only, require explicit authorization and a recovery plan, and must be reconciled into source and a reproducible deployment before incident closure.
- For database changes, verify a suitable recovery point and rehearse the actual source-to-target migration. Do not assume cloud redundancy is a backup or that switching application images reverses a schema migration. Record the impact on writes made after cutover.
- Keep real server addresses, credentials, backup locations, customer data, and incident evidence in private operational records, not this public repository.
- Store local operational configuration and evidence under the ignored `.private/ops/<instance>/` directory, outside disposable caches. Keep reusable deployment tools and sanitized examples tracked. Private files are not covered by Git history or clone operations; maintain a separate encrypted backup, and do not remove them with ignored-file cleanup commands or include them in build/upload contexts.
