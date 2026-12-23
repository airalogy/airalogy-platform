# Isolated local preview

Use a trusted checkout on macOS or Linux with Node 22, pnpm, uv and a local Docker Compose v2 daemon. No company service, cloud account, or database connection string is required. Never run an unreviewed branch with access to private data. A public script can read anything the current user can read.

```sh
pnpm install --frozen-lockfile
pnpm dev:local
```

Open http://127.0.0.1:3172 and use development quick start. This creates sample accounts and a separate demo project. The orange badge shows the local environment and, after an import, the snapshot date. Vite refreshes the page and the API reloads changes to its app directory. Stop with Ctrl+C or `pnpm dev:stop` in another terminal.

The three commands use a dedicated local profile. They reject service overrides, CI and non-local Docker contexts. The launcher passes a minimal environment to the API and web app. The preview skips app dotenv files and the resource worker. AI is off by default. SMS and research email remain off. Database migrations run against a generated local database. These profiles do not block network access. Install dependencies from trusted sources and keep production credentials and integrations out of the preview.

## Testing Aira in a private copy

With an existing private copy, stop the preview and run `pnpm dev:local --aira`. This allows the local organization owner to enable a model in **Organization AI** with a dedicated development key. The launcher ignores shell and application provider credentials. It rejects this option for demo accounts, structural snapshots, imports and stop commands.

The local organization stores its key encrypted in this copy. Starting normally with `pnpm dev:local` blocks model calls again without deleting the key. A fresh snapshot has no model settings. Test with synthetic text in a new chat. Messages, attachments and context included by a skill can go to the configured provider and incur charges. Check what can be shared before using project skills.

## Optional structural snapshot

1. On a trusted host with an authorized read-only connection to a compatible single-organization **backup**, review [structure.sql](./structure.sql) and run it using local PostgreSQL client configuration. Keep connection settings on that host. Use a private output directory outside any checkout. For example, from this directory on that host, with the authorized profile already selected:

   ```sh
   umask 077
   psql -XqAt -v ON_ERROR_STOP=1 -f structure.sql > "$HOME/airalogy-preview.json"
   ```

   The query runs in a read-only transaction. It produces no row unless there is exactly one organization. Check the exit status and the output before transfer. Do not use a raw SQL dump.

2. Transfer only the approved JSON using a private channel. Install it as `${XDG_DATA_HOME:-$HOME/.local/share}/airalogy/preview/airalogy-preview.json` on the development machine. Use mode 700 for the directory and 600 for the regular file. Do not use a symlink. The file is still sensitive.
3. Stop the preview. Run `pnpm dev:sync --offline` in the target worktree and then `pnpm dev:local`. This explicitly bypasses every private provider. Without a provider configured, `pnpm dev:sync` also reads the local file.

Both paths validate the schema, references and size (12 MiB maximum), migrate a new database and switch the worktree pointer only after the import commits. Ordinary starts preserve local edits. Refresh starts a separate copy without merging those edits.

The structural snapshot keeps hierarchy, membership, direct roles and project issue metadata including assignments, dates (UTC minute precision for timestamps) and statuses. Local names, titles, content, credentials and identifiers are synthetic. The local development owner can access imported projects. Effective production permissions, audit history and integrations are not replicated. There is no export of raw identities, meeting or document text, protocol code, attachments, financial records, access tokens or passwords. Team shape, project sizes and dates may still identify an organization. Keep the file, local database, logs and screenshots private.

## Optional private provider

A trusted operator may enable automatic retrieval on one reviewed checkout. `pnpm dev:local` and `pnpm dev:stop` never launch a provider. Stop the preview before running `pnpm dev:sync`. A configured provider must return a fresh result or the command stops without reading the offline file. The snapshot stream is never written to the inbox. Use `--offline` only for an intentional local import.

Keep the adapter, its own worktree allowlist, transport configuration, audited export query and all credentials outside the repository. Do not put them in frontend variables, project config, tickets or CI. Use a dedicated read-only source where available. Never run an arbitrary query supplied by a branch. The checkout checks prevent accidental use. They cannot protect secrets from untrusted code executed as the same OS user.

To enroll one checkout on this machine:

1. The slot is the first 16 hex characters of the SHA-256 digest of the absolute, resolved checkout root encoded in UTF-8. It is the same slot used for local storage. The slot directory is inside the preview directory above. It and the provider's parent directory must be owner-only (700).
2. In that slot, create a regular private file `source.airalogy-preview.json` (600) with two required JSON fields. `checkout` holds the resolved checkout root. `provider` holds the resolved absolute path to a private executable outside the worktree (700). Do not use symlinks. A moved checkout needs a new opt-in. Remove the mapping and revoke the provider's own permission to disable automatic acquisition.
3. The executable runs in the checkout root without a shell. It must verify that the actual working directory is approved before accessing a source. Its first argument is a fresh 32-character lowercase hexadecimal request ID. The environment contains the system PATH, HOME and optional SSH_AUTH_SOCK. The provider should use a pinned, independently reviewed read-only export on the source host and have the source echo the request ID as the first line (ASCII plus LF). Follow it with the single JSON object defined by `structure.sql`, with today's UTC snapshot date. Exit zero only on success. The launcher rejects nonzero exits, stale or mismatched responses, invalid data and transfers over 75 seconds. It suppresses provider diagnostics.

### Private work preview

By default, providers and offline imports use the structural schema above. For a separately authorized work preview, the operator must allow the exact checkout in a private adapter and set the optional mapping field `"mode": "private"`. In this mode `pnpm dev:sync` adds `--private` after the request ID and expects the strict version 2 schema in [private_data.py](./private_data.py). Keep the reviewed export query and source configuration outside the checkout. Return only the approved fields in an authorized single-organization scope. The adapter must refuse private queries from any other checkout.

- `pnpm dev:sync --structure` requests only the structural projection. `pnpm dev:sync --offline` always bypasses the provider and accepts only version 1. A failed private import never falls back to another dataset.
- Private copies include organization and participant names, project descriptions, work details, assignments and event text. Local identifiers replace source IDs. Login credentials, integration settings, linked files and financial tables have no fields in this projection. Free text may contain sensitive information. Review the scope at the source. Do not share preview data, logs or screenshots.
- A private copy uses its own local owner and session key. Its access across projects differs from that of an individual member. Quick start and signup are disabled. The active database name in the slot's `active.json` identifies the subdirectory containing the owner-only `login.airalogy-preview.json`. Use that account only on the local preview. A new import creates a new password. Restarting the existing copy does not contact the provider.

## Storage and recovery

One preview runs at a time on loopback ports 3172, 4172, 55472, 56472 and 59472. Worktrees share PostgreSQL, Redis and object storage services. Each checkout path has its own slot and each import uses a new database, bucket and protocol directory. The cache is ephemeral. The preview data directory holds private keys and per-slot `active.json` and `previous.json` pointers. Keep it outside Git and outside public or synced folders. Stop preserves containers and persistent data. Refresh keeps prior databases and buckets, so monitor space. To switch back, stop the preview, preserve the current pointer and replace it with the previous pointer from the same slot. Only use compatible local code. Do not delete volumes or key files as a reset.

These safeguards apply to these commands. Ordinary `pnpm dev`, direct Alembic commands and deployment tooling retain their existing behavior.
