<script setup lang="ts">
import type { ReviewWindow } from "@/service/api/activity-review"
import type { WritingConnection, WritingSession, WritingTarget } from "@/service/api/external-access"
import { startWriting, writingConnections } from "@/service/api/external-access"
import { useAuthStore } from "@/store/modules/auth"
import { codexLink, writingReference } from "@/utils/codex-handoff"
import { copyToClip } from "@airalogy/shared/utils"
import { useStorage } from "@vueuse/core"
import CopyIcon from "~icons/tabler/copy"
import LaunchIcon from "~icons/tabler/external-link"
import TerminalIcon from "~icons/tabler/terminal-2"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  window?: ReviewWindow
  period?: string
  documentId?: string
  revision?: number
  label: string
  disabled?: boolean
}>()
const { t, locale } = useI18n()
const auth = useAuthStore()
const mode = useStorage(() => `handoff-mode:${auth.userInfo.id}`, "open", undefined, { writeDefaults: false })
const target = computed<WritingTarget>(() => ({
  locale: locale.value.startsWith("zh") ? "zh-CN" : "en-US",
  window: props.window,
  period: props.period,
  document_id: props.documentId,
  revision: props.revision,
}))
const kind = computed(() => props.documentId ? "document" : props.period ? "report" : "review")
const connections = shallowRef<WritingConnection[]>([])
const selected = ref("")
const connection = computed(() => connections.value.find(item => item.grant_id === selected.value))
const choices = computed(() => connections.value.map(item => ({
  value: item.grant_id,
  label: `${item.name} · ${item.projects[0]?.name} · ${item.grant_id.slice(0, 8)}`,
})))
const session = shallowRef<WritingSession>()
const show = ref(false)
const busy = ref(false)
const status = ref("")
const preview = ref(false)
let request = 0
const key = computed(() => JSON.stringify([auth.userInfo.id, mode.value, target.value]))
watch(key, (_, __, onCleanup) => {
  show.value = false
  connections.value = []
  selected.value = ""
  session.value = undefined
  request++
  if (mode.value === "hidden" || !auth.userInfo.id)
    return
  let stale = false
  const timer = setTimeout(async () => {
    try {
      const options = await writingConnections(target.value)
      if (stale)
        return
      connections.value = options
      if (options.length === 1)
        selected.value = options[0].grant_id
    }
    catch {
      // Optional integration. Never block the editor or fall back to a broader grant.
    }
  }, 180)
  onCleanup(() => {
    clearTimeout(timer)
    stale = true
  })
}, { immediate: true })

const prompt = computed(() => {
  const value = session.value
  if (!value)
    return ""
  const reference = writingReference(value.project_id, value.handoff_id, value.multi)
  if (!reference)
    return ""
  return [t("handoff.context", reference), t(`externalWriting.${kind.value}Task`), t("handoff.boundary")].join("\n")
})
const href = computed(() => codexLink(prompt.value, ""))
function reset() {
  request++
  session.value = undefined
  preview.value = false
  status.value = ""
  busy.value = false
}
async function prepare() {
  if (!connection.value || props.disabled || busy.value)
    return
  const id = ++request
  busy.value = true
  status.value = ""
  try {
    const result = await startWriting(target.value, connection.value)
    if (id === request)
      session.value = result
  }
  catch {
    if (id === request)
      status.value = t("externalWriting.unavailable")
  }
  finally {
    if (id === request)
      busy.value = false
  }
}
async function copy() {
  try {
    await copyToClip(prompt.value)
    status.value = t("handoff.copied")
  }
  catch {
    preview.value = true
    status.value = t("handoff.manual")
  }
}
</script>

<template>
  <n-button v-if="connections.length" :disabled="disabled" :data-testid="`codex-writing-${kind}`" @click="reset(); show = true">
    <template #icon>
      <terminal-icon />
    </template>
    {{ t(`externalWriting.${kind}`) }}
  </n-button>
  <n-modal
    v-model:show="show" preset="card" :title="t(`externalWriting.${kind}`)"
    class="aira-dialog" style="--aira-dialog-width: 32rem" @after-leave="reset"
  >
    <section class="writing-transfer" data-testid="writing-transfer">
      <header>
        <strong>{{ label }}</strong>
        <span v-if="window">{{ window.date_from }} – {{ window.date_to }} · {{ window.time_zone }}</span>
        <span v-else>v{{ revision }}</span>
      </header>
      <n-select
        v-if="choices.length > 1" v-model:value="selected" :options="choices" :disabled="busy || Boolean(session)"
        :placeholder="t('externalWriting.choose')" :aria-label="t('externalWriting.choose')"
      />
      <span v-else-if="connection">{{ connection.name }} · {{ connection.projects[0]?.name }}</span>
      <p v-if="connection && window && (connection.partial || connection.projects.length > 1)">
        {{ t(connection.partial ? "externalWriting.partial" : "externalWriting.projects") }}
        {{ connection.projects.map(p => p.name).join(" · ") }}
      </p>
      <p>{{ t(documentId ? 'externalWriting.documentPrivacy' : 'externalWriting.reviewPrivacy') }}</p>
      <p>{{ t("handoff.privacy") }}</p>
      <template v-if="session && prompt">
        <details :open="preview" @toggle="preview = ($event.target as HTMLDetailsElement).open">
          <summary>{{ t("handoff.preview") }}</summary>
          <textarea readonly rows="7" :value="prompt" :aria-label="t('handoff.preview')" data-testid="writing-prompt" />
        </details>
        <small>{{ t("externalAccess.expires") }} · {{ new Date(session.expires_at).toLocaleString() }}</small>
        <footer>
          <n-button :type="mode === 'copy' ? 'primary' : 'default'" @click="copy">
            <template #icon>
              <copy-icon />
            </template>{{ t("handoff.copy") }}
          </n-button>
          <n-button tag="a" :type="mode === 'copy' ? 'default' : 'primary'" rel="noreferrer" :href="href || undefined" data-testid="writing-launch">
            <template #icon>
              <launch-icon />
            </template>{{ t("handoff.open") }}
          </n-button>
        </footer>
      </template>
      <n-button v-else type="primary" :loading="busy" :disabled="!connection || disabled" data-testid="writing-prepare" @click="prepare">
        {{ t("externalWriting.prepare") }}
      </n-button>
      <p v-if="status" role="status">
        {{ status }}
      </p>
    </section>
  </n-modal>
</template>

<style scoped>
.writing-transfer { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; line-height: 1.6; overflow-wrap: anywhere; }
header { display: grid; gap: 4px; padding: 12px 16px; border-radius: 10px; background: #f0f6ff; color: #193657; }
p, span, small { margin: 0; color: var(--aira-text-secondary); font-size: 13px; }
summary { color: var(--primary-color, #175db3); cursor: pointer; }
textarea { margin-top: 8px; width: 100%; resize: vertical; border: 1px solid #dce3ec; border-radius: 8px; padding: 10px; font: inherit; }
footer { display: flex; flex-wrap: wrap; gap: 8px; justify-content: flex-end; }
@media (max-width: 480px) {
  footer > * { width: 100%; }
}
</style>
