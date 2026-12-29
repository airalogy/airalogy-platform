# @airalogy/aira-client

Maintained as a private Platform workspace package. Use `pnpm install` at the repository root; do not publish separately. See [development](../../docs/en/aira-development.md).

Framework-neutral types, HTTP transport, and conflict-safe workspace change helpers for Aira.

The browser client never stores model-provider credentials. Use a same-origin Platform proxy in hosted products, or point the fetch transport at a locally trusted Aira service.

The Python Pydantic models remain the source of truth for the public request/response schema. The generated fixture is exported as `@airalogy/aira-client/schema/code-edit.v1.json`; CI rejects drift between that fixture and the backend models.

```ts
import { AiraClient, createFetchTransport, handleCodeEditResponse } from "@airalogy/aira-client"

const client = new AiraClient(
  createFetchTransport({
    // Hosted products should inject their own same-origin authentication here.
    headers: () => ({ Authorization: `Bearer ${sessionToken}` }),
  }),
)

const response = await client.runCodeEdit({
  model: { name: "qwen3.5-flash", enable_thinking: false },
  prompt: "Add an optional operator_notes field.",
  files: await workspace.listFiles(),
})

const application = await handleCodeEditResponse(response, workspace)
// application.status is answer, applied, review, or blocked.
```

The host-provided `WorkspaceAdapter` receives one mutation batch for each apply or undo. It should persist that batch transactionally where the storage layer supports transactions.
