# Single-Lab Deployment

The `single_lab` profile packages Airalogy Platform as one private laboratory workspace. It uses the same domain model and source tree as Community Edition; there is no separate Lab Edition fork.

The profile creates one configured Lab, a default private Project, an initial owner account, invite-only membership, administrator-issued recovery links, and a reduced navigation surface. The production stack includes the web application, API, PostgreSQL, Redis, MinIO, Caddy reverse proxy, automatic TLS, configuration validation, and lifecycle scripts.

Commercial and long-running installations should use the complete package from a GitHub Release rather than a Git worktree on the server. See [Release and Deployment Identity](./release-and-deployment-identity.md) for product versions, image digests, database revisions, opaque deployment IDs, and the boundary around private customer records.

Frequent internal updates may use the separate [internal application deployment workflow](./internal-deployment.md), without GitHub Releases. Explicitly selecting a public prerelease package remains another option. Both paths require artifact verification and recovery evidence.

## Daily workspace navigation

After signing in, Home shows recent Projects, resumable work, pending actions and personal documents. It no longer redirects to a Lab project list. The header shows the Airalogy product brand alongside the organization identity. The organization creator can update its display name and logo in Organization management → Settings. Its ID stays the same. The Airalogy company instance displays a single wordmark by default and also shows any uploaded organization logo. Project and Protocol pages omit the redundant Lab breadcrumb. Existing URLs and asset identifiers remain valid.

- **Projects** is the daily project entry. Creating a Project or choosing a Protocol inherits the configured Lab; users select a Project when several are available.
- Home shortcuts and **More** open shared Knowledge (including the Paper Library), resources/inventory/equipment and the Lab Log.
- **More → Lab management** groups members, organization, access and settings for Lab Owners/Managers. Other members use **Members and access**; existing delegated administration remains limited to its authorized scope. All writes still enforce API permissions.
- **Documents** opens personal writing by default. Personal documents remain private; Project and Lab documents use their respective audiences. A single-Lab deployment does not make every document visible to every member.
- Lab selection, creation and public discovery are omitted. Shared capabilities remain available, including when AI is disabled.

## Intended Scope

This profile is suitable for a laboratory that can operate one Linux server and accepts short maintenance windows. A practical runtime starting point is 4 CPU cores and 8 GB RAM. A host that builds the web image from source should have 16 GB RAM, with at least 8 GB available to Docker. Size SSD storage for the laboratory's records, file payloads, images, build cache, and backups. Keep backups on a different host or storage system.

It is not an HA cluster or an enterprise identity system. SSO/LDAP, multi-node failover, air-gapped installers, and compliance-specific controls remain outside this profile.

The official release bundle pulls the API, Web, Protocol Executor, PostgreSQL, Redis and object storage by digest from GitHub Container Registry (GHCR). Verify the downloaded bundle checksum, then generate the configuration and install from the extracted directory. The customer host needs anonymous GHCR access. Building from source also requires access to upstream image registries.

On a 64-bit Intel Windows Server host, run Ubuntu Server 24.04 LTS in Hyper-V and install the Linux AMD64 release inside the VM. Start with four virtual CPUs and 8 GB of guest memory. Allow separate capacity for research data and backups.

## Prerequisites

Bundled object storage is built from locked official MinIO/mc source and included in the immutable Platform release. Existing MinIO installations require a separate, rehearsed migration when the engine changes; `platformctl upgrade` and `rollback` refuse unverified changes before touching data. See the [storage build and recovery boundaries](https://github.com/airalogy/platform/blob/main/deploy/object-storage/README.md). The newer console does not retain all old administration screens; use `mc`.

- A Linux host with Docker Engine, Docker Compose v2, Python 3.11+ and iproute2
- A public DNS name pointing to the host for automatic HTTPS
- Inbound TCP ports 80 and 443, plus UDP 443 if HTTP/3 is desired
- Enough free disk space for PostgreSQL, MinIO, images, builds, and backups

For a local evaluation, a domain is not required and the generated default uses `http://localhost:8080`.

## Deployment Network Gate

Run network verification on the actual Linux Docker host before deployment. The gate runs before stopping services or creating networks and checks explicit container subnets, cloud/protected ranges, every IPv4 routing table, interfaces, existing Docker networks and configured external dependency DNS. Conflicts, failed inspections, foreign network ownership or an unplanned subnet change stop deployment. It never changes routes or deletes networks, containers or volumes.

Configure these settings, then run `./platformctl network-check`:

```dotenv
# A candidate only, not a universally safe range. Preserve a verified existing subnet.
AIRALOGY_DOCKER_SUBNET=192.168.248.0/24
NETWORK_PREFLIGHT_CLOUD=aliyun
# Additional peered VPC, VPN and LAN CIDRs, comma-separated.
NETWORK_PREFLIGHT_PROTECTED_CIDRS=
# Optional dependency hosts/URLs, including those used by other applications.
NETWORK_PREFLIGHT_ENDPOINTS=
```

ECS mode reads the primary VPC range using [IMDS security mode](https://www.alibabacloud.com/help/en/ecs/user-guide/view-instance-metadata/) and blocks deployment if that check fails; it does not request RAM credentials. Supply additional connected ranges explicitly. For other providers/on-premises hosts use `NETWORK_PREFLIGHT_CLOUD=none` and list the protected ranges, or explicitly set `NETWORK_PREFLIGHT_PROTECTED_CIDRS=none` after confirming there are no additional ranges. An empty value is not confirmation. A host's directly connected subnet alone is not the full VPC.

Existing networks may be reused only when ownership and actual subnets match, and they still undergo cloud/route checks. Before upgrading an older installation, configure its verified live subnet. If it conflicts, schedule a separate approved network migration; editing an environment variable does not perform that migration.

The gate requires Python 3.10+, iproute2 and a regular local Linux Docker Engine with IPv4 bridge networks. Remote contexts, running inside containers, rootless/Desktop engines and other network drivers require a different reviewed deployment path. `preflight --config-only` and `network-check --config-only` check offline configuration only; they do not inspect the host, metadata or DNS. Normal install/upgrade/restore/rollback and internal `compose up/run/create/start/restart` still run the live gate. Raw Docker commands can bypass the wrapper, so production operations must use `platformctl`. Resolved environment values, passwords and full service URLs are not printed.

## Install

From the repository root:

```bash
cd deploy/single-lab
./scripts/generate-env.sh \
  --site-url https://lab.example.org \
  --tls-email admin@example.org \
  --network-cloud aliyun \
  --lab-name "Example Laboratory"
./scripts/start.sh
```

`generate-env.sh` creates `.env` with mode `600` and cryptographically random application, database, storage, encryption, and bootstrap secrets. It refuses to replace an existing file unless `--force` is supplied.

For local HTTP evaluation:

```bash
./scripts/generate-env.sh --site-url http://localhost:8080 --protected-cidrs none
./scripts/start.sh
```

The first build can take time because it compiles PostgreSQL extensions and the web application. Subsequent starts reuse the images.

## First Setup

1. Open `<SITE_URL>/setup`. Choose Chinese or English at the top of the page; switching languages keeps your form inputs.
2. Get the initial setup code from your private deployment instructions or run `./scripts/show-setup-code.sh`. This verifies deployment administrator access and is not your sign-in password.
3. Choose a username and password for the owner. Email is optional. Sign in with the username or a linked email address and the same password.
4. Confirm that the configured Lab and `lab_protocols` private Project are visible.

The API serializes bootstrap requests and refuses setup if any user or Lab already exists. Production startup also requires the setup code from `.env`, which prevents an unauthenticated first visitor from claiming the instance.

## Members And Accounts

From **People and teams → People directory**, the owner or a manager enters the recipient’s organization display name and sends them a one-time link privately. This name appears in the member directory after they join. New users choose a username and password. They enter a name only if the invitation does not already include one. Email is optional unless the invitation specifies an address. Existing users sign in and confirm which account will join. Ordinary member invitations can be restricted to an email address. An email address is required to grant organization or default project administrator access in an invitation. If the person has no email, choose **Switch to a member invitation without email**. Once they join with a username, the organization owner can confirm their account in Members and grant organization administrator access. An authorized project administrator can grant project access on the project’s Members page.

Managers can add an optional private note. Invitation history shows the intended recipient, status, note, and the account that claimed the link. Managers can revoke pending links within their authority. Opening a link leaves it available until it is claimed, revoked, or expires. Existing links without a display name still work. Their notes remain private. Earlier closed invitations with no recorded outcome appear as historical. Only token hashes are stored.

Projects on the same single-organization installation share a local account. Independent installations manage credentials separately. Organization owners and managers can also issue one-time reset links for external collaborators managed by that installation. Multi-organization users manage their own passwords.

When a collaborator joins the organization, choose **Convert to organization member** and confirm the projects they will retain, or explicitly choose none. They gain ordinary membership and access to organization-wide shared resources. Selected projects retain the previous project role as ongoing membership. Other guest access ends. Their account, organization display name and authorship are preserved. They must sign in again.

The owner or a manager can also create a one-time password-reset URL for an eligible member. Managers can manage ordinary members but not the owner or other managers. Changing or resetting a password revokes previously issued login tokens.

The deployment does not require SMTP or SMS. Invitation and recovery URLs are copied and delivered through a channel chosen by the laboratory.

In **Project → Team → Invite external collaborator**, enter an organization display name, select the project permissions and optionally set an access deadline. Enter an email to bind the invitation to that account. Returning collaborators keep their existing organization display name. The platform sends email when SMTP is enabled. Leave the email blank to share a single-use link privately, for example via WeChat. The first collaborator to accept receives the selected project access. They can sign in or create an account. An email-bound invitation requires the matching address. The link lasts up to seven days and a project manager can revoke it before use.

After creating the invitation, choose **Copy invitation link** in the dialog and send it privately to the recipient. If you close the dialog or lose the link, find the pending invitation in **Project → Team**, select **Generate a new link**, confirm, and copy the replacement. The old link stops working immediately. The recipient, permissions and expiration stay the same.

To change an accepted invitation, open **Actions → Change project permissions** in the project team. Choose reading, recording, or protocol editing and the expiry. Protocol editors can submit records and publish a new text version of shared protocols. Existing protocol fields, executable definitions and historical versions are preserved. Organization administrators can open **Projects and permissions** on either kind of person and follow a project link directly to their team row.

Under **Organization management → People and teams → People directory**, administrators can view everyone, filter by staff or external collaborators, edit a collaborator’s organization display name and see their current projects. Converted employees retain their organization display names. To convert an employee, use **Convert to external collaborator** in the Actions menu at the end of their row. Review the projects to retain with read access, or explicitly remove all project access. Transfer ownership first if the member owns a project. Conversion ends previous sessions and removes internal access while preserving account identity and historical attribution. The project team can withdraw a pending invitation or revoke accepted access.

If no owner or manager can sign in, a Docker host administrator can issue a reset link without exposing a recovery endpoint on the network:

```bash
./scripts/operator-reset-link.sh owner_username
```

This command works only for a current member of the configured Lab and requires local access to the running API container and deployment `.env`. Creating a new link invalidates any previous unused reset link for that account.

### Ownership handover and recovery

Each single-organization installation has one owner and may have several administrators. In **Organization management → Settings → Danger Zone → Transfer organization ownership**, the owner selects an existing administrator and confirms with their password. The successor signs in with their own account and accepts under **Danger Zone** at the bottom of Members within 48 hours. Until then, the owner retains authority and can withdraw the request. The successor can decline.

On acceptance, the successor becomes the sole owner and the previous owner becomes an ordinary member. Both must sign in again. The owner can review recent handovers in the settings Danger Zone. Project ownership, individual grants and historical attribution stay with the respective accounts. Review these separately when offboarding.

If the owner is unavailable, verify the successor's identity and authorization with the organization through a trusted channel. From the deployment directory a host operator can then name an existing internal member and supply the verification case reference. Keep personal documents and credentials out of that reference. The successor must still accept in person using their own account.

```bash
./scripts/recover-organization-owner.sh successor_username --reference CASE-123
```

## Organization And Access Control

The single-organization profile enables `LAB_STRUCTURE_MODE=structured` by default. The institution can have up to ten levels of units by default. Set `ORGANIZATION_MAX_UNIT_DEPTH` to a value from 3 to 32 to change the limit. The institution itself does not count as a level. Units can use custom labels, such as college, department, lab or team. A member may belong to multiple units, and parent unit managers can maintain descendants. Projects have their own three-level hierarchy including the root. Setting a responsible unit does not grant project access.

The access workspace provides fixed roles, Lab / Project / Protocol scopes, downward inheritance, resource inheritance breaks, grant expiry, revocation, and effective-access explanations. Effective capabilities are the union of direct grants, grants from the member's organizational units and ancestor units, grants inherited from ancestor resources, and compatible legacy roles. Arbitrary policy expressions and explicit deny rules are intentionally excluded so decisions remain explainable.

An actor can delegate only capabilities they already hold at the target scope. Lab owner and administrator are membership identities managed on the Members screen, not ordinary scoped grants. Project managers can delegate lower roles inside Projects they manage; organizational-unit managers can maintain their unit and descendants but gain no research-resource access from that responsibility alone. Grant creation, updates, revocation, and revocation caused by Lab-member removal are recorded in an append-only audit trail.

Existing `ProjectUser`, Lab Group, `ProtocolUser`, and Project Group assignments remain compatibility inputs to the same effective-access resolver. Groups created before this upgrade remain as organizational units with the `other` type. New deployments should prefer organizational units plus scoped grants.

See [Lab Access Control](./access-control.md) for the complete role matrix, inheritance rules, administrative workflows, API index, and troubleshooting guidance.

## Network And TLS

Caddy is the only public service. It serves the Vue application and proxies same-origin requests:

- `/api/*` to FastAPI, with `/api` removed before forwarding
- `/minio/*` to MinIO, preserving the upstream host required by signed URLs

PostgreSQL, Redis, and the MinIO API are not published. The MinIO console is bound to `127.0.0.1` only. For a public domain, Caddy obtains and renews TLS certificates automatically; ports 80 and 443 must reach the host.

## Configuration

Edit `deploy/single-lab/.env`, then restart affected services. Backend-only changes need `docker compose` restart; values beginning with `VITE_` are compiled into the web image and require a web rebuild.

Before startup, both `preflight.sh` and the backend validate critical settings. Production rejects placeholder secrets, invalid AES keys, weak MinIO credentials, non-HTTPS remote origins, request-body logging, an incorrect API prefix, and a non-single-Lab profile.

Owners and managers can select a text model, test its connection and save an organization API key under **Organization AI** in organization settings. The connection test reads the provider’s model catalog. Inference charges accrue to the provider account that owns the key. Saved policies apply to subsequent calls. Organizations without a saved policy inherit the deployment settings below. Leave `AI_ENABLED` unset to allow self-service configuration. An explicit `false` also blocks organization activation and connection tests. Recovering encrypted keys requires the original deployment `AES_KEY`.

AI features are optional. The instance auto-detects a usable provider; set `AI_ENABLED=false` to hide all AI entry points and reject AI requests explicitly. Protocol and Record workflows remain available without AI. Setting `AI_ENABLED=true` still requires a configured provider. GPT is disabled by default: it is omitted from the model selector and rejected by the API. To enable it, set both `OPENAI_API_KEY` and `ENABLE_GPT_MODEL=true`. A legacy external Aira deployment may instead use `AIRA_CALL_MODE=external` with `CHAT_API_ENDPOINT`. This backend-only change requires an API container restart, not a Web image rebuild.

Research work and approval requests always appear in the private in-product attention inbox. Optional email reminders are disabled by default. To enable them, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_ADDRESS`, optional paired `SMTP_USERNAME`/`SMTP_PASSWORD`, and `SMTP_SECURITY=starttls` or `ssl`, then set `RESEARCH_EMAIL_NOTIFICATIONS_ENABLED=true` and restart the API. Remote production deployments reject unencrypted SMTP. Delivery uses the persistent job worker with five attempts; a failure is reported in the inbox but never blocks the underlying Research Task. `SITE_URL` supplies the same-origin task link included in the email.

SMS login and mandatory phone verification at signup are disabled by default with `SMS_LOGIN_ENABLED=false` and `SMS_SIGNUP_REQUIRED=false`, so Single-Lab does not depend on an SMS service. To enable either capability, configure the Alibaba Cloud access key fields and a non-empty `SMS_COUNTRY_CODE_ALLOWLIST`. Allowing country code `86` also requires `ALIBABA_CLOUD_SMS_SIGN_NAME` and `ALIBABA_CLOUD_SMS_VERIFY_CODE_TEMPLATE_CODE`; allowing any other country code requires `ALIBABA_CLOUD_SMS_SENDER_ID`. Then enable the required switch and restart the API container. The login and signup pages read the effective capabilities from `/api/instance`, so later switch changes do not require rebuilding Web. The first Platform deployment containing these capability-aware pages must rebuild Web because their code changed. The switches remain independent and do not disable SMS used for password reset or phone changes.

`LAB_STRUCTURE_MODE=structured` is required by the production single-Lab stack. The Community profile defaults to `flat` but can opt into `structured`; both profiles use the same authorization engine and database model.

`COMPONENT_BUILD_MEMORY_MB` and `WEB_BUILD_MEMORY_MB` control the Node.js heap limits used only while building the web image. Keep the generated defaults unless the host has a deliberately different Docker memory allocation.

### Historical research activity times

Migration `0090_activity_instants` adds a nullable instant to Records and Protocol versions. The API captures it for each new submission or revision. Log ordering and calendar dates use this instant. Upgrading preserves the original timestamps and leaves the new column empty on existing rows.

For legacy rows, the default retains the previous PostgreSQL session timezone interpretation. If you can establish the timezone of the API processes that originally wrote those rows, set `LEGACY_ACTIVITY_TIME_ZONE` in the API environment to that IANA name (for example, `Asia/Shanghai`) and restart the API. Check known events on either side of midnight against independent evidence in a restored database first. Changing the setting affects the display of legacy rows. Viewers choose calendar dates in their own timezone.

If writer zones varied or a repeated daylight-saving hour is ambiguous, leave the setting unset until the affected periods can be reconciled from evidence. Roll back the application against the compatible schema if needed. A schema downgrade is blocked once exact instants have been saved, because it would discard them.

## Operations

Check status and logs:

```bash
./platformctl status
./platformctl logs

# Docker Compose remains available for lower-level inspection.
docker compose --env-file .env -f compose.yml ps
docker compose --env-file .env -f compose.yml logs -f api-server web
```

Stop the stack without deleting data:

```bash
./scripts/stop.sh
```

Do not add `--volumes` unless the persistent PostgreSQL, MinIO, Caddy, and application volumes are intentionally being destroyed.

### Backup

[Configure data disks, scheduled backups, retention and cross-host recovery](./single-instance-backups.md).

```bash
backup_path="$(./scripts/backup.sh)"
echo "$backup_path"
```

The script briefly pauses API writes, creates a PostgreSQL custom-format dump, mirrors and archives the MinIO bucket, copies the deployment secrets, writes a manifest and SHA-256 checksums, then restores API service. Backups contain plaintext credentials and encryption keys; keep them encrypted, access-controlled, and off-host.

### Restore

```bash
./scripts/restore.sh ./backups/20260711T120000Z-manual
```

Restore verifies checksums and the AES key, stops application writes, replaces the database and bucket, and waits for the API and web health checks. For disaster recovery on a new server, first use the backup's `secrets.env` as `deploy/single-lab/.env`, then run restore. This preserves the key needed to decrypt stored protocol secrets.

### Upgrade

**Aira settings on existing installations**. Keep the original `.env` for the new `platformctl upgrade`. Planning and prefetch only check settings. The upgrade backs up the installed configuration, starts the target with a private temporary file and writes the release identity and renamed settings together after health checks pass. Resolve duplicate keys or conflicting values before continuing. Rollback identifies the names needed by the old release from the verified backup and keeps unrelated configuration changes.

The `MASTERBRAIN_` prefix becomes `AIRA_` for `CALL_MODE`, `OPENCODE_BIN`, `OPENCODE_DIR`, `OPENCODE_STARTUP_TIMEOUT_SECONDS`, `CODE_EDIT_IDLE_TIMEOUT_SECONDS`, `CODE_EDIT_MAX_MANAGED_RUNTIMES` and `CODE_EDIT_MAX_MANAGED_RUNTIMES_PER_NAMESPACE`. Model settings, credentials and `CHAT_API_ENDPOINT` stay unchanged. [Update external services](aira-development.md) separately.

For custom installations, `./platformctl migrate-aira` runs a read-only check. If bypassing the standard upgrade, run `./platformctl migrate-aira --apply /private/path/pre-aira.env` during maintenance. Use a new backup path, protect the backup as a secret and restore it alongside the old application for a manual rollback. For a standard upgrade, proceed directly with the steps below so the automatic backup contains the original keys.

Read the target release notes and check the migration path and recovery plan. For a verified release bundle with a layer index, update the deployment files in the existing installation directory. Preserve the installed `.env`, state, data, backups and a copy of the previous bundle. From the new `deploy/single-lab` directory, run the first three commands while users are working. Schedule the fourth for maintenance.

```bash
./platformctl upgrade --plan
./platformctl upgrade --prefetch
./platformctl upgrade --plan --json
./platformctl upgrade --no-pull
./platformctl status
```

- `--plan` reads the release manifest, installed snapshot and local Docker metadata. It reports versions, database revisions and estimated download size per component. An unknown source revision is reported as unknown. A revision difference does not establish a safe migration path.
- `--prefetch` downloads and verifies images for this host without editing configuration or stopping services. Rerun after an interruption to skip complete images. Docker reuses cached layers.
- Check `ready` in `--plan --json`. Even at 0 MB, image metadata may still be missing. The estimate deduplicates compressed layers by digest and excludes metadata, network overhead and retries. Skipping versions, clearing the cache or having other images locally may affect actual traffic.
- `--no-pull` checks local images again and fails before backup or downtime if any are missing. It disables pulls and builds during cutover. Host network checks still apply. Keep the Docker cache intact. When using a different directory, make sure `AIRALOGY_ENV_FILE`, `AIRALOGY_STATE_DIR`, data and backup paths still resolve to the same installation. Check relative paths in particular.

Running `./platformctl upgrade` directly also works. A release bundle fetches missing images before downtime. The script performs preflight checks, takes a consistent backup, preserves rollback images, runs Alembic migrations at API startup and waits for readiness. It persists the new release settings only after verification. On startup or health failure it attempts to recover the previous images and backup. Recovery replaces writes made after cutover.

For source deployments use `./platformctl upgrade` to build services. Add `--build-db` for a PostgreSQL extension image change. Planning and prefetching require a release bundle.

### Rollback

```bash
./scripts/rollback.sh
```

Rollback uses the previous API/Web/PostgreSQL images and Protocol Executor configuration, restores the pre-upgrade database and object backup, and persistently restores the previous release manifest and image identity. It is intentionally confirmation-gated because post-upgrade writes are replaced.

## Verification

On a disposable, fresh deployment, run:

```bash
./scripts/acceptance-test.sh
```

This bootstraps an owner, verifies the default Project, invites a member, checks member permissions, changes and resets the member password, verifies JWT revocation, and confirms one-time token consumption. It creates test accounts and therefore refuses to run on an initialized instance.

The health endpoints are:

- `/api/health/live`: process liveness
- `/api/health/ready`: PostgreSQL, Redis, and object-storage readiness
- `/api/system/version`: product, source, release-manifest, database-revision, and opaque deployment identity

Run `./platformctl support-bundle` when an authorized service provider needs diagnostic evidence. The bundle excludes secrets, logs, research data, users, and customer names.

## Security Checklist

- Keep `.env` and backups readable only by administrators.
- Use a dedicated host, current OS security updates, and a host firewall.
- Expose only Caddy ports; do not publish PostgreSQL, Redis, or the MinIO API.
- Keep `LOG_REQUEST_BODIES=false`; research records and credentials may be present in requests.
- Keep file log rotation enabled through `LOG_MAX_BYTES` and `LOG_BACKUP_COUNT`.
- Test restore regularly. A backup that has not been restored is not yet operationally proven.
- Rotate provider keys and deployment secrets under a documented maintenance procedure.

## Troubleshooting

Run `./scripts/preflight.sh` first. If startup fails, inspect `docker compose --env-file .env -f compose.yml logs api-server`. A migration or production configuration failure intentionally prevents the API from becoming healthy.

If signed object URLs fail, verify that `MINIO_PROXY_PATH=/minio` and that no additional proxy rewrites the path or upstream `Host` header. If automatic TLS fails, verify DNS and public reachability on ports 80 and 443.
