# External Agent access

Connect Codex or another MCP client to the projects authorized by the current user. Platform remains responsible for access control, strict data validation and Record revision history. These deterministic operations do not require Aira, Aira or an enabled model service.

This implements [Issue #11](https://github.com/airalogy/platform/issues/11) and the research workflows in [Issue #22](https://github.com/airalogy/platform/issues/22): scoped reads, imports/revisions, immutable analysis snapshots, private external results and reviewed Protocol publication. Organization project registration and project cash books have separate permissions. File downloads require separate authorization.

## Enable and connect

1. A Lab Owner or Manager opens **Lab settings → External tool access policy**. Access is off by default. Enable it only if the organization's data policy permits the external tool and its model provider to process the returned data.
2. Optionally block top-level Record variable IDs, one per line. These restrictions apply across the Lab, including otherwise public Projects. Changing the policy invalidates outstanding write confirmations.
3. Open **Project → Analysis → Analysis reports → Connect external AI**. The Project is already selected. Choose a preset such as **Project documents**, **Read and explore**, **Analyze and save reports**, or **Develop Protocols**. To submit a document and report progress through the same connection, select the required document writes under **Project documents** and add collaboration read and write access under **Customize permissions**. Review the permissions, name the grant, and set an expiration of 1–90 days. **Account settings → External AI tools** remains available for cross-project connection management. The user must currently belong to that Lab and have access to that Project. The grant never expands the user's permissions.
4. Save the token when it is shown once. The server stores only its SHA-256 digest. Do not use a browser session token or legacy API key as a substitute.
5. Configure the client privately. For a same-origin deployment, the MCP endpoint is `https://your-platform.example/api/mcp`. The settings page supplies the exact command for the current instance:

```sh
codex mcp add airalogy-1a2b3c4d --url https://your-platform.example/api/mcp --bearer-token-env-var AIRALOGY_PLATFORM_TOKEN_1A2B3C4D
```

The suffix is an example. Use the command and variable generated for your connection. Existing configurations still work. Set `AIRALOGY_PLATFORM_TOKEN_1A2B3C4D` using your client's secure environment configuration. Do not paste the token into chat, source control or shared documents; do not place it literally in the registration command. A desktop application does not necessarily inherit variables from an already-open terminal: restart it with the configured environment. See the [Codex MCP documentation](https://developers.openai.com/codex/mcp/) for client configuration.

Revocation takes effect on subsequent calls and cancels unexecuted requests. Expiry, account credential invalidation, loss of Lab/Project membership and policy changes are checked server-side on each request. An operation already committed before revocation remains a normal Record, with its history.

## Connect an individual account

Each person connects to the same instance endpoint with their own OAuth consent or personal delegated token. The organization policy, the current account permissions and the target and scopes on the grant must all allow the action. Check the identity and target with `access_context`. Refresh the MCP tool list after a role change. Both transports enforce current permissions even when a client caches the list.

| Task | Account settings → External AI tools | Tool |
| --- | --- | --- |
| Find or register a private project | An organization owner or manager selects **Organization project registration**, one organization and the required scopes | `find_organization_project`, `create_private_project` |
| Read actual cash and net cash | Select one project and **View project cash ledger**. The account must be able to view the enabled project book | `list_project_cash` |
| Post actual receipts and payments | A member who can post cash selects the cash posting permission for that project | `record_project_cash` |

Search by exact name, UID or contract number, for example `{"by":"contract_number","query":"DEMO-001"}`. To register, supply a UUID `request_id`, project `uid` and `name`, and optionally `description` and `contract_number`. Follow the returned project link. A registration reference does not record a signed contract. Enable the book and assign finance access in Platform when required.

Supply integer CNY fen and the actual transaction date. A receipt of CNY 100 is `{"request_id":"11111111-1111-4111-8111-111111111111","cash":{"kind":"cash","title":"Example receipt","day":"2025-01-10","direction":"in","receipt_purpose":"customer_receipt","amount":10000}}`. Set `receipt_purpose` to `customer_receipt` for a customer payment or `other_income` for an inflow such as a returned deposit. Use `out` for spending. Retry the same request with the same UUID. Changing the payload requires a new business decision, and conflicts with the original UUID. Check the returned ledger link or read the totals for receipts, payments and net cash.

Project owners can manage contracts and cash once the book is enabled, with separately selected scopes for MCP connections. Other members who handle both can be assigned “Project lead and finance” in the ledger settings.

To register a contract and link an existing receipt through MCP, call `access_context` to check the project and permissions on the current connection. Call `check_contract_receipt_access` to see missing connection scopes and permissions the account lacks in the selected project. For missing connection scopes, follow the client’s authorization prompt on the same connection (for example, Primary). If the client does not show a prompt, open the app’s connected accounts, reauthorize the original connection and select the same project. If the account lacks ledger permissions, review its access in the project first.

Choose “Register a contract and link an existing receipt” to select `contracts:read`, `contracts:create`, `cash:read` and `cash:link`. For the same project coverage the preset keeps the original grant’s permissions, including `cash:create` if already granted, and shows the additions. If several grants match, compare the displayed grant reference with `connection_reference` from the access check, choose the original and apply the preset before confirming. If the client did not request all four scopes, start authorization again from the same connection with the missing scopes included. Refresh the tool list and repeat the access check. Look up the exact number with `list_project_contracts` before calling `register_project_contract` with the gross amount and actual signing date. In the lookup result, `matched_totals` (also returned as `totals`) sums all matching signed contracts before pagination. It is zero for no matches. `project_totals` always sums all signed contracts in the project. Both use integer CNY fen. Read the existing customer receipt ID and revision using `list_project_cash` and call `link_project_receipt`. Read the receipt and contract collections back. Give each write a distinct request ID and reuse it unchanged on retries.

Choose “Select all available permissions” to select the ordinary project permissions requested by the client. To also allow direct meeting uploads or direct publication of new Protocols, select the corresponding mode before confirming.

MCP clients use `/api/mcp`. With a personal delegated token, HTTP clients POST the same arguments to `/api/external-access/tools/<name>`. OAuth clients request organization scopes (`projects:find projects:create`) or project scopes (`cash:read cash:create`) in separate grants. Each employee authorizes their own connection. Revocation and current ledger roles apply to subsequent calls.

A personal SDK key is for file and Record API calls. Use a dedicated delegated connection for external AI. In account settings or the OAuth consent screen, choose a single project, a fixed selection within one organization, or ongoing access within one organization. **Select all current projects** saves a snapshot. **Ongoing access** also covers projects the account can access later, until expiry or revocation. Existing credentials retain their original target. For multi-project connections, call `list_authorized_projects` and pass the chosen `project_id` to every project tool. Access and finance roles are checked at use time.

## Submit a project document and link it to work

Connect each client from your own account. Verify the account, choose a single project and select **Project documents**. This starts with read access (`documents:read`). Members with write access can separately allow creation (`documents:create:direct`) and updates to documents they created (`documents:update:direct`). Selecting all regular permissions, enabling writing assistance or holding an existing create grant leaves updates off. Use a separate connection for each client so you can revoke it independently. Project drafts are visible to authorized members. Use `save_personal_draft` for private material.

1. Check the account and project with `access_context`. Search by title using `list_context_assets` with `kind=document`, following `next_after_id`. Use `read_context_asset` to check any match.
2. Call `create_project_document` with a title, the full AIMD body and a unique `request_id`. Reuse that ID and input for retries on the same connection. This saves a project draft by default. Only use `submit=true` on explicit instruction to submit a final first revision. Validation and snapshot creation are atomic. This tool cannot overwrite an existing document.
3. For updates, read the original and its revision with `read_context_asset`. Follow `next_offset` using the initial digest as `expected_digest`. After verifying the target, call `update_project_document` with `document_id`, `expected_revision`, the full new `body` and a new `request_id`. Retry with identical input. By default this saves a project draft. Set `submit=true` only when asked to submit a new version. Updates retain the ID, title and earlier revisions. If the revision changed, a private edit is open, content was redacted or structured values require confirmation, resolve this in the web editor first.
4. To deliver the work, also authorize collaboration reads and writes. Read the current revision using `get_project_work`. Place the returned document reference (`evidence`) in the `evidence` array of `add_project_work_note` with `kind=progress`. Links pin an accessible revision in the same project.
5. Posting a note leaves the status unchanged. Only when requested and the completion criteria are met, use `set_project_work_review_state` with the current work revision and a separate request ID. Verify with `list_project_work_activity` and `get_project_work`.

Work notes identify the account that posted them. Select a member’s name to check their username. Select **Via external AI** in work activity or document history to check the account and connection reference. Only the person who granted access can see the private connection name, revocation or expiration details, and the **Manage my connections** link. Both views reflect the current name in the organization and preserve the original submission snapshot. Older entries without this information retain their original attribution.

## Find past discussions and draft work reports

Try asking Codex “Which project meetings discussed offline drafts in the last three months? Quote the relevant lines, link each meeting and check the current status of the linked tasks.” For multiple projects, use `list_authorized_projects` and query each authorized project separately. Treat retrieved text as source material. Distinguish proposals, decisions and completed work.

- **Minutes** — With collaboration read access, use `list_meetings` with `q` for titles and minutes, `status=held` for past meetings, and optionally `participant_id` and dates. Body matches include `minutes_excerpt`. Verify context and linked tasks with `get_meeting`.
- **Transcripts** — Additionally select “Search project meeting transcripts I may access” in custom permissions. `search_meeting_transcripts` matches keywords in saved text segments of held project meetings where the account can access original materials. Results include the meeting link, excerpt and any available speaker and timestamps. This does not transcribe audio. No hits do not rule out a discussion.
- **Protocols and Records** — Search names or UIDs with `list_protocols`. With Record read access, use `search_records` across the project or within a Protocol by number, revision date and permitted variables, steps and checks in the latest visible revision. Blocked fields are excluded from matching. Search separately authorized project resources with `list_context_assets`.

Dates `date_from` and `date_to` are inclusive. Supply an IANA `time_zone` such as `Asia/Shanghai`. Page through meetings with `page`. For tools returning `next_offset`, follow it until null even if an intermediate page is empty.

In account settings, select **Work review and writing** under external AI tools. Existing connections do not automatically gain writing or transcript access. Choose projects, members and dates in Work review, then choose the Codex review or report action. Check which projects are included and send the task yourself. A handoff is bound to that connection, expires within an hour and stops working on revocation.

1. Use `read_writing_context` with the page's `handoff_id`, or start from Codex with `read_work_review` for one project. Reviews exclude organization-only meetings, attachments and raw Record values.
2. When asked to save, call `save_personal_draft`. For reports use the handoff ID or explicit `review` and `period`. Preserve the returned `citation` markers so Platform can check the sources and insert links. Reuse `request_id` on retries. Omit report parameters for a plain personal draft.
3. To revise an existing draft, open your saved document and select the Codex writing action. Only the selected revision is shared. Use `preview_document_edit` to propose edits. The user reviews the diff and confirms in Platform. Redacted or stale text cannot be overwritten.

## Find reports and confirmations

Return to **Project → Analysis → Analysis reports**. Reports are ordered newest first, with title search over the loaded results and **Load older reports** for additional pages. Open a report to read its method, limitations, exact source snapshot and download its files. Reports remain private to the submitting user; placing the entry in a Project does not share it with all members.

Pending operations appear above the reports. Returned confirmation links open the exact request in its Project; saved-result links open the exact report. Completed operations can be shown separately. Use **Manage connections** to revoke a Project credential, or account settings to manage credentials across Projects. The connection check verifies that a token can reach Platform; it does not prove the external client has been configured. Start with the supplied read-only discovery prompt in your client.

## Complete an import

Ask the connected tool to:

1. Call `access_context`, then `list_protocols` and `get_protocol` to establish the target and obtain its canonical CSV header.
2. Use the columns from `csv_template`. Each row is one Record. Use `var.<id>` for measurements, `step.<id>.checked` for checkable steps, and `check.<id>.checked` for check results. Use the corresponding `.annotation` column for a note. Enter `true` or `false` for an observed state. Leave unobserved steps and checks blank. Required fields still follow the Protocol version.
3. Call `preview_import` with the Protocol ID, CSV text and a unique `request_key`. The platform validates every row with the existing importer. Invalid data returns bounded row/field errors and creates **zero Records**.
4. Open the returned confirmation URL yourself. Review the destination, row count, Protocol version and complete CSV in Platform. Approve or reject while logged into the same account that created the token. **The external token cannot approve itself.**
5. Return to the tool and call `execute_operation` with only the approved operation ID. It cannot replace the input at execution time. The result contains saved Record IDs and links.

Confirmations expire 15 minutes after preview; approval does not extend that deadline. They are temporary operation requests, not Record drafts. Changing the input requires a new preview and request key. Retrying the same preview key with identical input returns the same request; different input returns `409`. Retrying a completed operation returns its existing receipt rather than importing again. Always check status after an interrupted response before preparing a new request.

An optional photo can be omitted or left blank with just `protocols:read` and `records:import`. To attach an existing upload, grant `files:read` and place its canonical Airalogy file ID in the matching file column. Use an upload from the same project and Protocol. For another contributor's attachment, use the `airalogy_id` from `list_record_files` and pass the source Record ID in `source_record_ids` to `preview_import`. This also requires `records:read`, `records:export` and access to the source Record at execution. Upload a local photo to Platform first. The CSV accepts file references, not file bytes or download URLs.

Open a link in the receipt to check the saved Record, including photos. With `records:read`, the external tool can use `list_records` to check measurements and the recorded step/check states and notes. File references are available through the separate attachment tools.

## Correct a Record

`list_records` returns only the latest versions that the user may read. A deleted latest version also hides its retained earlier revisions from this list. Pass `record_id`, `protocol_id`, `expected_version`, changed variable values in `changes`, a meaningful `reason` and a fresh `request_key` to `preview_revision`. Only the original author may revise a Record, matching the existing Platform rule.

The user reviews the before/after values in Platform. After approval, execution creates a correction revision and retains the old version and reason. If another revision was saved meanwhile, execution fails; read the new version and preview again. There is no external delete operation.

## Disclosure and operation limits

- A project connection can cover one project, a fixed selection, or ongoing access within one organization. Project registration uses a separate organization grant. Each operation requires its own scopes. For example, revising a Record requires both `records:read` and `records:revise`.
- Lab field restrictions and existing Protocol/Record permissions are checked in the API. Public visibility alone does not allow an external token to skip Lab membership or policy.
- Protocol reads expose field IDs, titles, required status, primitive types and supported validation limits. They do not expose AIMD, executable code, environment variables, model prompts or defaults/examples. CSV templates contain headers only.
- Record reads expose primitive variables by default, including supported date/time strings. Explicit `records:complex` permits bounded arrays/objects with concrete schemas (up to four levels); unsupported references, resource/file types and values are withheld. Attachments use the separate file tools. Permanent signed URLs are never returned. Unsafe string values are omitted and named in `withheld_fields`; they are not rewritten as scientific null values. Omitted fields must not be inferred.
- A Protocol containing blocked or unsupported complex variables must be imported/revised through the normal Platform UI. V1 does not partially write such a Protocol. External import does not inject the user's broad legacy API key or Protocol environment secrets into validation; validators requiring those credentials must use the normal UI.
- Each CSV is at most 1 MiB; total request body is at most 2 MiB, including streamed bodies. Existing row limits still apply. Listings use 50 items per page with `next_offset`. At most 10 pending/approved confirmations per grant and 50 active grants per user; authenticated tool activity is limited to 120 logged calls per user per minute.
- Credentials and CSV/Record payloads are excluded from external API request logs. Audit records contain actor, grant, operation identity and result references rather than input values. Validation errors expose bounded field/line locations and categories, not arbitrary custom-validator output.
- Confirmation payloads are cleared on execution, rejection and revocation, and lazily cleared when expired operations are visited. Revision summaries remain private and require current permission to view. They are not a public activity feed.

## API and MCP contract

The public reverse proxy prefixes these application paths with `/api`:

| Endpoint | Authentication | Purpose |
| --- | --- | --- |
| `GET /external-access/dashboard` | Browser `Auth-Token` | Own grants, confirmation metadata and audit |
| `GET/PUT /external-access/labs/{id}/policy` | Browser; Lab Owner/Manager | Current policy and revision-checked update |
| `POST /external-access/grants` | Browser | One-time scoped token issuance |
| `DELETE /external-access/grants/{id}` | Browser; token owner | Revoke and cancel pending writes |
| `GET /external-access/operations/{id}` | Browser; token owner | Authorized complete preview |
| `POST /external-access/operations/{id}/decision` | Browser; token owner | Confirm exact `digest` with `approve: true/false` |
| `POST /external-access/tools/{name}` | Scoped Bearer token | Deterministic tool call with JSON arguments |
| `POST /mcp` | Scoped Bearer token | Stateless Streamable HTTP MCP |

The MCP tools are `access_context`, `list_protocols`, `get_protocol`, `list_records`, `preview_import`, `preview_revision`, `operation_status`, and `execute_operation`. Client discovery supplies each input schema. Extra arguments are rejected; the execution tool accepts only an operation ID. Tool discovery does not grant any scope.

MCP uses JSON responses, accepts `application/json, text/event-stream`, validates Origin against `SITE_URL`, negotiates supported protocol versions and returns `202` for supported notifications. There are no session IDs, legacy SSE transport or unsolicited server requests; GET/DELETE return `405`. Failed tool calls use `isError: true`. Direct HTTP clients receive appropriate `401`, `403`, `404`, `409`, `413`, `422` or `429` errors. Generic executor failures ask the user to inspect the normal Platform UI rather than returning potentially sensitive exception text.

All mutations and their idempotent receipt/audit commit together. The lock order is user call gate → shared Lab policy → grant → operation → Protocol → Record; ordinary Record corrections also acquire the stable Protocol lock and may supply `expected_version`. Calls from different Lab members do not require an exclusive Lab-wide lock. No external tool can send SQL, choose arbitrary server URLs, change members/permissions or execute an instrument.

## Deployment and follow-up

The complete feature needs migrations through `0097_external_project_coverage` and its matching web/API build. Follow the normal release and backup gates; this guide is not authorization to upgrade a live instance. Existing Labs remain disabled until explicitly configured. The independent `mcp` client is a development/test dependency only; the runtime transport uses the existing FastAPI stack.

The integration suite covers real migration round trips, real CSV validation, atomic rollback, concurrent retries, Record history, permission changes, expiry, disclosure boundaries and an independent MCP SDK client. Browser coverage exercises grant creation, user confirmation and revocation in Chinese/English at phone/desktop widths. No production/customer data is needed.

Change notifications are pull-based through `snapshot_changes`; this does not schedule a rerun. Push Webhooks, dynamic OAuth registration, refresh tokens, remote job execution and automatic publication to shared Knowledge are not provided. These are separate extensions, not prerequisites for the analysis and Protocol workflows below.

## External analysis and returned results

Open **Project → More → Connect external AI**, or Account settings → External AI tools. The destination and available actions are shown before creating credentials. Test the connection while the one-time token is visible.

| Additional scope | Capability and required authority |
| --- | --- |
| `records:export` | Freeze/export data; also requires `records:read` and the existing Project export authority (Lab Owner or Project Owner/Manager). Read permission alone is insufficient. |
| `analysis:write` / `analysis:read` | Propose/read own external results; source export and current source-read rights still required. |
| `protocols:source` | Exact source archive, separate from field/schema reads. Source may itself contain confidential research text. |
| `protocols:candidate` / `protocols:publish` | Validate/propose / publish after web confirmation; require source scope and ordinary create/update Protocol authority. |
| `protocols:create:direct` | Publish new Protocols after validation in one designated project. Requires the authoring scopes and current permission to create Protocols in that project. |
| `records:complex` | Explicitly scoped bounded structured values; no implicit access to file contents. |
| `knowledge:read`, `documents:read`, `materials:read` | Project context only; personal, other-Project and Restricted content retain normal access checks. |
| `files:read` | Explicit checksum-pinned attachments. Requires parent capability and access; Record files also require export authority. |

1. Inspect context and Protocol dictionaries. Call `create_snapshot` with a fresh `request_key` and `sources: [{protocol_id, fields, records?}]`. Optional records are exact `{id, version}` pairs; omission selects current readable revisions at capture. Each snapshot supports up to 16 Protocols, 100 selected fields each, 2,000 Records total and 16 MiB. Paging returns 50 rows of **the same** snapshot, including Protocol/schema versions, missing/unsupported/withheld status and its digest. Unconfirmed snapshots expire in 24 hours. At most 20 active snapshots per user.
2. Compute in the external tool. Sources remain separate; explicitly choose join keys, units and cardinality when combining Protocols. Fetch any separately authorized context with `list_context_assets` / `read_context_asset`; supply its digest on later text pages. `list_record_files` and `read_research_file` first return metadata, then chunks pinned by `expected_sha256`. Maximum attachment: 16 MiB; chunk: 256 KiB. No arbitrary URL fetch or secret-bearing environment is exposed.
3. Call `preview_analysis` with snapshot ID/digest, title, question, report, method, parameters, environment, executor, limitations, `execution: computed | interpretation_only`, a fresh request key, and optional files `{filename, kind, content_base64, sha256}`. Return at most 20 files totaling 1 MiB, with `.py`, `.json`, `.csv`, `.txt`, `.md`, `.png` or `.jpg/.jpeg` extensions. Code is stored, never executed by this endpoint. Add `rerun_of_id` to connect a new run to an existing result.
4. The user reviews the full report, provenance, limitations and downloadable files in Platform and confirms the exact proposal. `execute_operation` creates a normal private `AnalysisRun`, a versioned `AnalysisPipeline` method and file references atomically. It preserves the original run on rerun; an unchanged method reuses its revision, a changed method creates the next revision. Lost responses can be retried without duplicates.
5. Open the result through the returned URL. Its source digest, file checksums, environment and rerun lineage are retained. External computation is labeled **not reproduced by Platform**; absence of code/environment is explicitly marked incomplete. It is private to the submitting user, including in public Projects. Revoked source access prevents later reads/downloads. Context fetched separately is not automatically included in the Record snapshot: preserve relevant source identities/digests in the returned method/report. Promotion to shared Knowledge is deliberately blocked until an explicit source-aware publication flow is available.

Confirmed snapshots remain attached to their result; expiry does not erase an accepted research asset. Token revocation prevents further delegated access but does not delete the user's own accepted result. Lab policy changes require a new snapshot for further delegated analysis. `snapshot_changes` reports later Record revisions/additions without modifying the snapshot or starting work; deleted or inaccessible sources fail closed.

## Local Protocol development

Call `download_protocol_source` with `{protocol_id, version, format: "aira" | "zip"}`. The archive is built from that immutable published version, not the running executor directory. Source retrieval does not authorize publication.

Use the official Airalogy Python syntax/Assigner checks and the bundled local preview below. Then call `preview_protocol_candidate` with a fresh request key, `files` (relative UTF-8 text paths) and optional `binary_files` (base64 image/PDF assets), or `archive_base64` for a `.aira`/ZIP package. Limits: 50 files, 1 MB uncompressed; hidden paths, symlinks, duplicate/unsafe archive paths and disguised image files are rejected. Existing Protocols require both `protocol_id` and the exact `base_version_id`; new Protocols omit both.

Platform runs official static validation and its isolated executor with no delegated user API key or Protocol environment secrets. The owner sees the source diff, binary checksums/downloads, destination, proposed version and schema compatibility report. Confirmation and execution recheck the source digest, permissions and base version. A concurrent publication returns a conflict requiring a new preview. Publication creates a new normal Protocol version; existing Records keep their original Protocol version. Updates to existing Protocols require the user to approve the exact candidate in Platform.

For unattended creation, select **Author Protocols → Publish new Protocols after validation** when issuing a single-project connection. OAuth clients must request and receive `protocols:create:direct` alongside `protocols:read`, `protocols:source`, `protocols:candidate` and `protocols:publish`. Call `publish_new_protocol` with the same package inputs and a stable `request_key`. The platform checks the current project creation permission, validates the source and saves the Protocol in one call. The receipt includes the ID, version and link. An identical retry returns the receipt. Reusing a request key with different files or publishing a UID already in the project returns a conflict.

## Local client and preview

From a Platform source checkout, the stdlib Python client can be imported as `from tools.airalogy_agent import Client` or run directly. Python 3.11+ is required; `check` and `candidate` additionally use the installed official `airalogy` package. For a matching version, use the API environment (`uv run` from `apps/api`). It never executes Protocol Python during local static checking.

```sh
python3 tools/airalogy_agent.py --instance https://your-platform.example context
python3 tools/airalogy_agent.py --instance https://your-platform.example snapshot selection.json snapshot.json
python3 tools/airalogy_agent.py check ./my-protocol
python3 tools/airalogy_agent.py --instance https://your-platform.example candidate ./my-protocol --protocol-id UUID --base-version-id UUID
python3 tools/airalogy_agent.py --instance https://your-platform.example status OPERATION_UUID
# After the user confirms in Platform:
python3 tools/airalogy_agent.py --instance https://your-platform.example execute OPERATION_UUID
pnpm agent:preview:build
pnpm agent:preview
```

Use `--help` for exact command arguments. `call TOOL request.json` exposes the same typed HTTP tools as MCP. Credentials come from `AIRALOGY_PLATFORM_TOKEN` or a private `AIRALOGY_PLATFORM_TOKEN_FILE`, never command-line token arguments. HTTPS is required except loopback development, redirects are refused, downloads verify checksums and never overwrite existing local files.

Preview opens at `http://127.0.0.1:3109/agent-preview.html` and uses official `AimdEditor`, `AimdRecorder` and example-data generation. It edits/downloads local AIMD and tests inline fields without uploading or creating Records. Python models/server Assigners still require server validation. The preview server binds loopback, disables directory browsing and external connections; do not expose it publicly.

For a personal computer, create a separate connection in **Account settings → External AI tools**. Choose the project, permissions and a lifetime of up to 90 days. Save the credential in the client’s private credential store and reuse it until it expires. You can revoke this connection separately in account settings. The meeting upload mode controls whether each file needs confirmation.

## Browser authorization (OAuth + PKCE)

Account settings supports registering a public client name and exact callback URI. Callbacks require HTTPS or a literal loopback HTTP address, with no credentials, query or fragment. Registration returns a client ID, not a client secret. In a controlled local terminal:

```sh
python3 tools/airalogy_agent.py --instance https://your-platform.example login --client-id CLIENT_UUID --scopes 'protocols:read records:read records:export analysis:read analysis:write' --token-file /private/path/platform-token.json
```

Register `http://127.0.0.1:8765/callback` for this default CLI callback. The browser shows the client, instance, requested actions, Project, 1–7 day expiry and explicit consent. S256 PKCE, state validation, exact callback/resource binding, five-minute single-use authorization codes and audience-bound tokens are enforced. Credential files are created exclusively with owner-only permissions; expired, foreign-owned or broadly readable files are refused. Revoking a client revokes its associated grants and outstanding operations. No automatic refresh or dynamic registration is offered; clients without pre-registration support should use scoped bearer credentials.

Discovery lives at `/.well-known/oauth-authorization-server` and `/.well-known/oauth-protected-resource/api/mcp`. Proxies must forward these paths to the API in addition to `/api/*`; the supplied Caddy configuration and development proxy do so. `SITE_URL` must match the public instance origin. Tokens minted for `/api/mcp` cannot be used at `/api/external-access`, and vice versa. The HTTP and MCP workflows share validation, authorization, confirmation, audit and idempotency logic; actual compatibility with a particular desktop application's OAuth onboarding depends on that client's pre-registration support.

## Real Codex acceptance (opt-in)

`pnpm agent:codex:test` runs the installed Codex CLI against a running, isolated local Platform, using its actual MCP transport and your Codex login. It is separate from mock/unit tests and is not run automatically on commit, push or CI. Model calls consume your account's usage and can fail because of authentication, network or provider availability.

Prerequisites: locked workspace dependencies, Playwright Chromium, the API Python environment at `apps/api/.venv`, a logged-in Codex CLI supporting `exec --ignore-user-config --ephemeral`, and a disposable development instance with the standard `dev_owner` / `dev_lab` / `quickstart` fixtures. Enable external access on that **test** Lab with no blocked fields. The script refuses non-loopback endpoints and instances without development fixtures; it never enables a Lab policy itself. The web origin must match the instance's `SITE_URL`. Keep Platform AI disabled to check the independent external-tool path.

```sh
pnpm agent:codex:guards
AIRALOGY_CODEX_LIVE=1 \
E2E_API_URL=http://127.0.0.1:4108 \
E2E_WEB_URL=http://127.0.0.1:3108 \
pnpm agent:codex:test
```

The test creates its own private synthetic Project and verifies:

1. Real Codex discovers the authorized Protocol, captures an immutable snapshot and executes a Python calculation against the returned values.
2. An unapproved write is refused. A separate browser session acts as the test owner, reviews the proposal and confirms it. Codex then saves and retrieves the report and code attachment.
3. Codex downloads an exact Protocol version, edits it locally, runs the official syntax checker and submits a candidate. Browser confirmation precedes MCP publication; retrying returns the same receipt and existing Records retain their original versions.
4. Revoked credentials cannot call MCP. Created grants are revoked on both success and ordinary failure.

Only fixture setup and independent assertions use direct HTTP; Codex must use MCP for Platform access. Test-owner approvals are automation for this synthetic fixture, not permission for an external agent to approve real users' writes. The script does not edit global Codex configuration or pass the Platform token into model prompts or shell subprocesses. It keeps synthetic assets available for inspection and prints a private temporary evidence directory containing receipts, redacted client events and browser screenshots. Do not commit that directory. If the process is forcibly terminated, revoke any remaining `Synthetic Codex` grants from the test account before retrying.

## Continue in Codex

Install the desktop app and connect it to this instance over MCP. Select **Continue in Codex** on a saved project meeting, work item or one of your own external analysis reports. Meetings and work need collaboration read access. Reports require Protocol read, Record read and export, and analysis read on the same connection. Built-in analyses do not have this shortcut.

The main button opens a prefilled local chat. Tell Codex what you need, check your workspace and send. There is no mode to select. To continue an existing chat or if the app does not open, choose **… → Copy task** and paste into a connected client.

For example, use one conversation to ask the following questions and give follow-up instructions.

1. “Where did our last discussion leave off?” Review progress without changing the item.
2. “Share our agreed next step on the item and keep the owner and status.” Check the summary first because other project members can read it.
3. “Check the evidence against each criterion. What is missing?”
4. “I confirm the work is complete. Mark it done with a reason.” Completion is separate from formal acceptance.

Use **…** to preview the instructions. The link carries template instructions, project and source IDs, and optionally an HTTPS Git remote. It omits titles, bodies and credentials. Leave **Match a local code project** empty for discussion or review.

Two teammates can each enter the same credential-free HTTPS Git remote. Codex uses it to match an existing workspace on each person's computer. Opening remembers the remote in this browser per account and project. Clear the field and open again to forget it. This setting does not download code, share local files with Platform or grant server access. Check the workspace before sending, especially with multiple local copies. Client permissions and authorized connections determine which files and services Codex can access.

Account settings let you prefer copying or hide shortcuts in this browser. The shortcut cannot verify the desktop client configuration.

Read visible history with `list_project_work_activity` (30 events per page). With collaboration write access, `add_project_work_note` appends a comment or progress note, and `set_project_work_review_state` moves an item to `in_review` or `done` with a reason. Use the latest revision and a stable request ID. Completing work requires existing criteria and completed dependencies. Recheck conflicts before retrying. Read-only discussion and review are prompt instructions. They leave the client's existing permissions intact. Use a read-only grant to enforce read-only access.

## Daily project collaboration

The Meetings and work preset grants `collaboration:read` and `collaboration:write` for the selected project, independently of Protocol scopes or AI availability. Existing grants do not acquire these scopes automatically.

Tools cover authorized-project discovery (`list_projects` returns only the connection's project), project people, meeting and work search/read/create/update. `create_project_person` records a name without an account; `create_meeting_with_actions` atomically saves minutes and actions, while `save_meeting_actions` creates or links batches to a saved meeting revision. Successful writes return saved objects, revisions and browser URLs.

Check `people` and eligible project `members` in `list_project_people` first. Reuse a known `person_id`, `assignee_person_id` or `collaborator_person_ids`. For a member without a person yet, supply the account ID and the service creates a person on save. Only assign accounts with `can_assign=true`. Filter meetings and issues by `person_id` or look up issues by `assignee_id`. Never merge people or link accounts based on a name.

### Meeting discussions, work replies and follow-ups

- Call `list_meeting_comments` with `meeting_id` for discussion in chronological order, 50 entries per page. Private notes are excluded from results, counts and reply targets. Post with `add_meeting_comment`, a stable comment `id`, `meeting_id` and `body`. To reply, set `kind=comment` and pass a comment or retrospective ID from the same meeting as `reply_to`. Only held meetings accept a retrospective (`kind=review`). Meeting readers see the discussion. The minutes stay unchanged.
- Find the comment or progress event ID using `list_project_work_activity`. Call `add_project_work_note` with the work item `id`, `expected_revision`, `request_id`, `kind=comment`, `reply_to` and `body`. A retry returns the same `event_id`. Replies leave the work state unchanged.
- Supply a top-level `previous_id` and `content.status=planned` to `create_meeting` or `create_meeting_with_actions`. The caller must manage the previous, held meeting. Check the schedule, participants and visibility separately. Never copy private content automatically. Only one non-cancelled successor is allowed. Pass `existing_work_ids` in the batch to link the original work. Invalid links roll back the batch. Verify `previous_meeting` and `next_meeting` with `get_meeting`.

- For an existing project booking, use `get_meeting` to check the ID, revision, schedule and permissions. Upload the transcript to that ID using `upload_meeting_material` with a direct grant or follow the preview flow below. Read it again after upload. Only after the organizer confirms it took place, use `update_meeting` with the current `expected_revision` and full `content`. Supply `status=held`, the actual `occurred_at`, time precision and minutes. Preserve the reservation, participants and audience. Omit `agenda` to retain the original. Never infer attendance. Review any revision conflict before retrying.

Set `dependency_ids` to UUIDs of existing work in this project or other actions in the same batch in any order. Allocate stable IDs first and retry with the same content, row order and request ID. Invalid references and cycles reject the entire batch. Add only agreed dependencies.

Ordinary collaboration saves execute directly within the explicit grant and current user permissions. Read before updating and supply the expected revision. Reuse stable object and request UUIDs for retries; conflicts require reviewing current data. Account association, audience changes and deletion remain platform operations. Existing Protocol/Record/analysis preview and confirmation gates continue to apply.

The platform's authorization check is not evidence that a client is connected. Verify the client by listing tools and calling `access_context`; it reports the actual project, deployment version, scopes and available collaboration tools.

## Upload meeting materials over MCP

The ChatGPT plugin and standalone MCP clients use the same instance endpoint, `/api/mcp`. Choose **Upload meeting materials** when you already have the meeting link. Choose **Manage project meetings, work items and meeting materials** to find or create a project meeting and upload its materials with one grant for `collaboration:read collaboration:write meetings:upload`. The collaboration permissions include project work items and people names. By default, the user reviews each file before it is saved.

Call `access_context` with `{"task":"project_meetings"}`, or `{"task":"meeting_materials"}` for uploads to an existing meeting. Supply the target `project_id` for multi-project connections. OAuth clients using protocol version 2025-11-25 receive HTTP 403 with a `WWW-Authenticate` header. The tool result also includes `mcp/www_authenticate`. The same client can request the required scopes together. If a plugin requests only cash permissions, its maintainer must include the meeting scopes in its OAuth request, refresh its tools, and have the user review the new grant.

Enable **Upload meeting materials** (`meetings:upload`) on the external connection in personal settings. Choose the project for a project meeting or the organization for an organization meeting, including a meeting without a project. Existing connections need explicit consent. This scope alone is sufficient. Ordinary members can authorize uploads to organization meetings they own.

1. Provide the meeting link and file to the external tool. Call `preview_meeting_upload` with the linked `meeting_id`, `filename`, original UTF-8 `content`, and a stable `request_key`. A multi-project connection must also supply the authorized `project_id`. Use one key per file and reuse it on retry.
2. Follow the confirmation link to review the meeting, file, text and audience. SRT, WebVTT (.vtt) and TXT become original transcripts. Markdown (.md) and AIMD (.aimd) become a new AIMD minutes revision. Markdown field examples remain code. Native AIMD retains its field syntax. Submit one file at a time, up to 1 MiB and up to 200,000 characters for minutes.
3. After you approve in Platform, the tool calls `execute_operation`. Approval expires after 15 minutes. Repeating the same operation returns its receipt. If the meeting revision changed, review the current minutes and prepare a fresh preview.

Platform validates transcripts before preview and at save time. SRT and WebVTT must parse completely. Invalid timing or a missing utterance returns `invalid_transcript` with a reason and a line or cue number when available. Plain UTF-8 TXT can contain informal speech without a timeline. Convert timestamped speaker exports such as Tencent Meeting TXT to SRT or WebVTT first. The preview identifies the format, segment count and timeline status.

For recurring uploads to one project, select one project and **Upload meeting materials**, then choose **Save after validation** under the meeting save mode. OAuth clients request both `meetings:upload` and `meetings:upload:direct`. Call `upload_meeting_material` to validate and save a file in one request. Supply the reviewed `expected_revision` to replace existing minutes. Alternatively, call `preview_meeting_upload`, then pass its `id` as `operation_id` and its `digest` to `save_validated_meeting_upload`. Platform rechecks the meeting revision and access at save time. Retries return the same receipt. Existing, organization and multi-project connections continue to use per-file review.

The same permissions apply as in the web app. Organization meeting owners can upload. Project meeting editors can upload minutes, while original transcripts require source-management access. The participant list, meeting audience and separately shared minutes editions keep their existing permissions. A different file cannot overwrite an original transcript.

### Attach an ordinary file

Grant `collaboration:read`, `collaboration:write`, `meetings:upload` and `meetings:upload:direct` for one project. Check that `access_context` lists `upload_meeting_attachment`. The caller must be able to edit the meeting.

1. Verify the project, audience and revision with `get_meeting`.
2. Call `upload_meeting_attachment` with `meeting_id`, stable `request_id`, `expected_revision`, a path-free `filename`, standard Base64 `content_base64` and lowercase hexadecimal `sha256` of the original bytes. Use the web app for files over 1 MiB. This preserves original files, including .md attachments. Use `upload_meeting_material` for minutes and transcripts.
3. The default `audience=invited` covers invited and attending accounts, the organizer and the uploader. Only on explicit instruction, set `audience=meeting` for all meeting readers or `audience=selected` with `recipients` containing account IDs that can already read the meeting. An attachment cannot grant meeting access. Retry with identical arguments and check `asset.id`, audience and checksum in the receipt.
