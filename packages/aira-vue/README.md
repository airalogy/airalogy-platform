# @airalogy/aira-vue

Maintained as a private Platform workspace package. Use `pnpm install` at the repository root; do not publish separately. See [development](../../docs/en/aira-development.md).

Vue state and presentation primitives for Aira Protocol editing.

- `useCodeEditAssistant` owns safe auto-apply, review, conflict detection, and undo state.
- `AiraChangeReview` and `AiraChangeStatus` provide host-neutral UI.
- Built-in `en-US` and `zh-CN` messages keep shared UI localized without copying labels into every host.
- `@airalogy/aira-vue/monaco` exports an optional Monaco Diff viewer. Install and configure `monaco-editor` in the host only when that view is used.

Platform remains responsible for authentication, billing, audit, routing, its product-specific messages and modal shells, and adapting its editor store to the shared `WorkspaceAdapter` contract. Aira owns localization for the UI it ships.

Visual tokens use `--aira_engine-*` CSS custom properties with accessible defaults, so product themes do not require forking the components. `AiraChangeReview` also exposes header, summary, warnings, file-header, diff, and footer slots; product hosts can keep their own modal and design system without duplicating change-set behavior.

Import the default component styles once in the host entry point:

```ts
import "@airalogy/aira-vue/style.css"
```

```ts
import { useCodeEditAssistant } from "@airalogy/aira-vue"

const assistant = useCodeEditAssistant({
  client,
  workspace,
  // Safe edits auto-apply by default. Set false for a strict-review host.
  autoApply: true,
})

const result = await assistant.submit(request)
```

Configure localization once for an application. Locale refs are reactive, common variants such as `zh_CN` are normalized, and unsupported locales fall back to English:

```ts
import { createApp, ref } from "vue"
import { createAiraI18n } from "@airalogy/aira-vue"

const locale = ref("zh-CN")
createApp(App).use(createAiraI18n({ locale })).mount("#app")
```

For a subtree, use the provider instead:

```vue
<script setup lang="ts">
import { AiraI18nProvider } from "@airalogy/aira-vue"
</script>

<template>
  <AiraI18nProvider :locale="currentLocale">
    <AiraChangeReview :result="result" />
  </AiraI18nProvider>
</template>
```

Both the provider and individual components accept a locale-keyed `messages` catalog for product-specific wording. Existing `*Label` props remain supported as the highest-priority one-off override.

Import Monaco only in hosts that render a visual diff:

```ts
import { AiraMonacoDiff } from "@airalogy/aira-vue/monaco"
```
