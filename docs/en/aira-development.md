# Same-repository Aira development

Platform owns the maintained Aira source. Model adapters, research workflows, business tools and UI can be changed and verified together without first publishing another Python or npm package.

| Directory | Responsibility |
| --- | --- |
| `packages/aira-engine` | Python AI core, prompts, service endpoints and tests |
| `packages/aira-client` | TypeScript client and generated code-edit contract |
| `packages/aira-vue` | Vue composables and change-review UI |
| `apps/api`, `apps/web` | Platform identity, authorization, business execution, durable data and Aira UI |

Platform validates and authorizes model proposals before executing business operations. Studio is no longer actively maintained and remains a historical snapshot in the original Masterbrain repository; its frontend, launchers, native packaging and local workspace/library endpoints are not included in Platform. See [AI boundaries](architecture/ai-boundary.md).

## Aira packages and Canvas

Use the Python distribution `aira-engine` (import `aira_engine`) and the private workspace packages `@airalogy/aira-client` and `@airalogy/aira-vue`. Integrations must use the new names, `aira:*` scripts, prompt ID `aira` and header `X-Aira-Operation-Id`. The previous imports and aliases have been removed.

Follow the [upgrade procedure](single-lab-deployment.md#upgrade) for installed instances. Developers with a standalone `apps/api/.env` can check it from the repository root with `python3 deploy/single-lab/scripts/aira_config.py apps/api/.env`. To migrate it, append `--apply /private/path/pre-aira.env` with a new private backup path. Rename any variables supplied by a process manager at their source.

Canvas lives under `apps/web/src/components/aira`. Its host supplies a draft, persistence and a confirmation action. The Protocol adapter also checks the current AIMD source. Use the published AIMD editor for selection and rendering. Keep private drafts, access checks and publishing in Platform.

## Development

From the repository root:

```sh
corepack pnpm install --frozen-lockfile
uv --directory apps/api sync --locked
corepack pnpm aira:build
corepack pnpm aira:test
```

The API's `tool.uv.sources` installs `../../packages/aira-engine` editable for development. Frontend consumers use `workspace:*`. Use `pnpm api:dev` to watch both API and AI Python sources. Rebuild client/Vue packages with `pnpm aira:build` after frontend AI source changes. No package publication is required. `apps/api/uv.lock` is the shared Python runtime lock. Keep lockfiles updated when dependencies change.

Use `pnpm aira:contract:generate` after changing the shared Python models, and commit the generated schema. `aira:contract:check` verifies consistency. The default Python tests exclude live provider tests (`openai`, `qwen`, `e2e`, `integration`) and block network access for unmarked tests; passing offline tests is not evidence of provider availability.

## Production and compatibility

Build the API from the repository root with `docker build -f apps/api/Dockerfile -t platform-api-local .`. Its locked, non-editable installation builds the local Python source into a wheel inside the image. No development directory or sibling repository is needed at runtime. The Web image builds the local client and Vue packages first.

Platform `VERSION` and its exact Git SHA identify each delivery. Internal packages do not need separate version bumps for everyday development. The npm packages are private and the Python module is marked against public upload. Previous package releases remain intact.

The default `AIRA_CALL_MODE=package` updates with the Platform image. For `external`, retain `CHAT_API_ENDPOINT` and verify that the separately deployed service uses the same prompt ID, header and API contract before cutover. A Platform update does not upgrade that process.

The package and configuration rename requires no schema changes and preserves existing chats, Protocols and Records. Private Canvas drafts have their own database migration, `0127_aira_drafts`. Commit, deployment and repository archival remain separate operations, subject to the existing deployment checks and recovery requirements.

## Provenance

The source baseline is `airalogy/masterbrain` commit `fda4d56` plus the existing grounded field-input repair. `packages/aira-engine/migration-source.json` records the exact commit, initial hashes and path mapping. Subsequent edits belong to Platform history. Original documentation and changelogs in `packages/aira-engine/history` are historical references, not current publishing instructions. The Apache-2.0 license is preserved.

All new AI development belongs here. Archive the original Masterbrain repository after the migration has been committed, verified and documented there, and stop its independent releases. Studio remains available as historical source without active development or synchronization from Platform. Preserve existing commits, tags and published packages. Importing the source does not update any running company instance.
