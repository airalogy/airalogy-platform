<script setup lang="ts">
import type { HandoffKind } from "@/utils/codex-handoff"
import { getHandoffCapabilities } from "@/service/api/external-access"
import { useAuthStore } from "@/store/modules/auth"
import { codexLink, handoffReference, validRepo } from "@/utils/codex-handoff"
import { useClosableMessage } from "@airalogy/composables"
import { copyToClip } from "@airalogy/shared/utils"
import { useStorage } from "@vueuse/core"
import CopyIcon from "~icons/tabler/copy"
import MoreIcon from "~icons/tabler/dots"
import LaunchIcon from "~icons/tabler/external-link"
import TerminalIcon from "~icons/tabler/terminal-2"
import { useI18n } from "vue-i18n"

const props = defineProps<{ kind: HandoffKind, projectId: string, sourceId: string, title: string }>()
const { t } = useI18n()
const auth = useAuthStore()
const message = useClosableMessage()
const mode = useStorage(() => `handoff-mode:${auth.userInfo.id}`, "open", undefined, { writeDefaults: false })
const reference = computed(() => handoffReference(props.kind, props.projectId, props.sourceId))
const visible = ref(false)
const show = ref(false)
const repo = ref("")
const preview = ref(false)
const status = ref("")
const savedRepo = useStorage(() => `handoff-origin:${auth.userInfo.id}:${props.projectId}`, "", undefined, { writeDefaults: false })
const prompt = computed(() => reference.value
  ? [t("handoff.context", reference.value), t(`handoff.${props.kind}Task`), t("handoff.boundary")].join("\n")
  : "")
const origin = computed(() => validRepo(savedRepo.value) ? savedRepo.value : "")
const directLink = computed(() => codexLink(prompt.value, origin.value))
const href = computed(() => codexLink(prompt.value, repo.value.trim()))

watch([reference, mode, () => auth.userInfo.id], async ([target, preference, user], _, onCleanup) => {
  show.value = visible.value = false
  if (!target || !user || preference === "hidden")
    return
  let stale = false
  onCleanup(() => {
    stale = true
  })
  try {
    const capabilities = await getHandoffCapabilities(target.project)
    if (!stale)
      visible.value = props.kind === "analysis" ? capabilities.analysis : capabilities.collaboration
  }
  catch {
    // Never block reading the source or assume an unavailable grant is usable.
  }
}, { immediate: true })

function prepare() {
  status.value = ""
  preview.value = false
  repo.value = origin.value
  show.value = true
}

function rememberRepo() {
  if (href.value)
    savedRepo.value = repo.value.trim()
}

async function copy() {
  try {
    await copyToClip(prompt.value)
    if (show.value)
      status.value = t("handoff.copied")
    else
      message.success(t("handoff.copied"))
  }
  catch {
    if (!show.value)
      prepare()
    preview.value = true
    status.value = t("handoff.manual")
  }
}
</script>

<template>
  <n-button-group v-if="visible" size="small" class="handoff-trigger">
    <n-button v-if="mode === 'copy'" data-testid="codex-handoff" @click="copy">
      <template #icon><copy-icon /></template>
      {{ t("handoff.copy") }}
    </n-button>
    <n-button v-else tag="a" :href="directLink || undefined" rel="noreferrer" data-testid="codex-handoff" :title="t('handoff.tip')">
      <template #icon><terminal-icon /></template>
      {{ t("handoff.continue") }}
    </n-button>
    <n-button
      :aria-label="t('handoff.more')" :title="t('handoff.more')" aria-haspopup="dialog"
      data-testid="codex-options" @click="prepare"
    >
      <template #icon><more-icon /></template>
    </n-button>
  </n-button-group>
  <n-modal
    v-if="visible" v-model:show="show" preset="card" :title="t('handoff.more')"
    :style="{ width: 'min(510px, calc(100vw - 24px))', maxHeight: '90dvh', overflow: 'auto' }"
    data-testid="codex-handoff-dialog"
  >
    <div class="handoff">
      <div class="source">
        <span>{{ t(`handoff.${kind}`) }}</span>
        <strong>{{ title }}</strong>
      </div>
      <p class="hint">{{ t("handoff.privacy") }}</p>
      <details :open="preview" @toggle="preview = ($event.target as HTMLDetailsElement).open">
        <summary>{{ t("handoff.preview") }}</summary>
        <textarea readonly rows="6" :aria-label="t('handoff.preview')" :value="prompt" data-testid="codex-prompt" />
      </details>
      <details>
        <summary>
          {{ t("handoff.repo") }}
          <span v-if="repo && href" class="remote">{{ repo.replace(/^https:\/\//, "") }}</span>
        </summary>
        <n-input
          v-model:value="repo" clearable placeholder="https://github.com/owner/repo.git"
          :input-props="{ 'aria-label': t('handoff.repo'), 'autocomplete': 'off', 'spellcheck': false }"
          :status="href ? undefined : 'error'" data-testid="codex-origin"
        />
        <p v-if="!href" role="alert" class="error">{{ t("handoff.invalid") }}</p>
        <p class="hint">{{ t("handoff.repoHint") }}</p>
      </details>
      <div class="actions">
        <n-button :type="mode === 'copy' ? 'primary' : 'default'" data-testid="codex-copy" @click="copy">
          <template #icon><copy-icon /></template>
          {{ t("handoff.copy") }}
        </n-button>
        <n-button
          tag="a" :type="mode === 'copy' ? 'default' : 'primary'" :href="href || undefined"
          :disabled="!href" rel="noreferrer" data-testid="codex-launch" @click="rememberRepo"
        >
          <template #icon><launch-icon /></template>
          {{ t("handoff.open") }}
        </n-button>
      </div>
      <p class="hint" role="status">{{ status || t("handoff.fallback") }}</p>
    </div>
  </n-modal>
</template>

<style scoped>
.handoff { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; line-height: 1.6; }
.handoff p { margin: 0; }
.source { display: grid; gap: 3px; padding: 12px 16px; background: #f0f6ff; border-radius: 10px; overflow-wrap: anywhere; color: #193657; }
.source span { font-size: 13px; color: #245ca4; }
.hint { font-size: 13px; color: var(--aira-text-secondary); }
.error { color: var(--n-error-color, #b51e39); font-size: 13px; }
summary { cursor: pointer; color: #175db3; }
.remote { display: block; margin-left: 1rem; color: var(--aira-text-secondary); font-size: 13px; overflow-wrap: anywhere; }
details[open] .remote { display: none; }
details[open] summary { margin-bottom: 8px; }
textarea { display: block; width: 100%; resize: vertical; border: 1px solid #dce3ec; border-radius: 8px; padding: 10px; font: inherit; font-size: 13px; }
.actions { display: flex; justify-content: flex-end; gap: 10px; padding-top: 16px; border-top: 1px solid #dce3ec; }
@media (max-width: 480px) {
  .handoff-trigger :deep(.n-button) { min-height: 40px; min-width: 40px; }
  .actions { flex-direction: column-reverse; }
  .actions > * { width: 100%; min-height: 42px; }
}
</style>
