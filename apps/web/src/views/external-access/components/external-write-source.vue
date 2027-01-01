<script setup lang="ts">
import type { ExternalConnectionSummary } from "@/service/api/external-access"
import type { PopoverInst } from "naive-ui"
import { getMyConnectionSummary } from "@/service/api/external-access"
import { useAuthStore } from "@/store/modules/auth"
import { useMediaQuery } from "@vueuse/core"
import ChevronIcon from "~icons/tabler/chevron-down"
import { useId } from "vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  reference: string
  authorId?: string
  username?: string
  confirmed?: boolean
  triggerTestId: string
}>()
const { t } = useI18n()
const auth = useAuthStore()
const mine = computed(() => Boolean(props.authorId) && auth.userInfo.id === props.authorId)
const open = ref(false)
const loading = ref(false)
const connection = ref<ExternalConnectionSummary | null>(null)
const id = useId()
const trigger = ref<HTMLButtonElement>()
const popover = ref<PopoverInst>()
// Keep the link inside the parent dialog's keyboard focus boundary.
const compact = useMediaQuery("(max-width: 479px)")
const settings = computed(() => ({
  name: "profile-settings" as const,
  params: { username: auth.userInfo.username },
  query: connection.value ? { connection: connection.value.id } : {},
  hash: "#external-connections",
}))

// Never include the private connection name in a shared work or document response.
watch([open, mine, () => props.reference, () => auth.userInfo.id], async ([show, own, reference], _, onCleanup) => {
  connection.value = null
  loading.value = show && own
  if (!loading.value)
    return
  let stale = false
  onCleanup(() => {
    stale = true
  })
  try {
    const result = await getMyConnectionSummary(reference)
    if (!stale)
      connection.value = result.connection
  }
  catch {
    // The recorded reference and account settings remain available.
  }
  finally {
    if (!stale)
      loading.value = false
  }
}, { flush: "sync" })

// The owner's asynchronous details can make a bottom placement stop fitting.
watch(loading, () => {
  if (open.value)
    popover.value?.syncPosition()
}, { flush: "post" })

function focusSettings(event: KeyboardEvent) {
  if (!open.value || event.shiftKey)
    return
  const link = document.getElementById(id)?.querySelector("a")
  if (link) {
    event.preventDefault()
    link.focus()
  }
}
function escape(event: KeyboardEvent) {
  if (!open.value)
    return
  event.stopPropagation()
  open.value = false
  trigger.value?.focus()
}
</script>

<template>
  <n-popover ref="popover" v-model:show="open" trigger="click" :placement="compact ? 'bottom' : 'bottom-start'">
    <template #trigger>
      <button
        ref="trigger" class="source" type="button" :aria-expanded="open"
        :aria-controls="open ? id : undefined" :data-testid="triggerTestId" @keydown.esc="escape" @keydown.tab="focusSettings"
      >
        {{ t("externalAccess.viaExternalAI") }}
        <chevron-icon aria-hidden="true" />
      </button>
    </template>
    <div :id="id" class="source-info" data-testid="external-source-info" @keydown.esc="escape">
      <strong>{{ t(confirmed ? 'externalAccess.confirmedEdit' : 'externalAccess.directEdit') }}</strong>
      <span v-if="username">{{ t("externalAccess.grantAccount", { user: `@${username}` }) }}</span>
      <span class="reference">{{ t("externalAccess.connectionRef", { id: reference }) }}</span>
      <template v-if="mine">
        <div class="private" aria-live="polite">
          <span v-if="loading">{{ t("common.loading") }}</span>
          <template v-else-if="connection">
            <strong>{{ connection.name }}</strong>
            <span v-if="connection.revoked_at">{{ t("externalAccess.revoked") }}</span>
            <span v-else-if="Date.parse(connection.expires_at) <= Date.now()">{{ t("externalAccess.expired") }}</span>
            <span v-else>{{ t("externalAccess.expires") }} · {{ new Date(connection.expires_at).toLocaleDateString() }}</span>
          </template>
          <span v-else>{{ t("externalAccess.referenceUnavailable") }}</span>
        </div>
        <router-link
          :to="settings" data-testid="manage-my-connections"
          @keydown.shift.tab.prevent="trigger?.focus()"
        >
          {{ t("externalAccess.manageMine") }} <span aria-hidden="true">→</span>
        </router-link>
      </template>
    </div>
  </n-popover>
</template>

<style scoped>
.source {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  min-height: 26px;
  padding: 2px 5px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  font: inherit;
  font-size: 12px;
  color: var(--aira-text-secondary);
  cursor: pointer;
}
.source:hover, .source:focus-visible, .source[aria-expanded="true"] {
  color: rgb(var(--primary-color));
  background: rgb(var(--primary-color) / 8%);
}
.source[aria-expanded="true"] svg { transform: rotate(180deg); }
.source-info, .private { display: grid; gap: 4px; }
.source-info {
  width: min(234px, 58vw);
  max-height: max(96px, 50dvh - 54px);
  overflow-y: auto;
  overflow-wrap: anywhere;
  font-size: 13px;
  line-height: 1.55;
  padding: 3px 1px;
}
.reference, .private > span { color: var(--aira-text-secondary); }
.private { border-top: 1px solid #8999b035; margin-top: 5px; padding-top: 8px; }
.source-info a { width: fit-content; padding: 5px 0; color: rgb(var(--primary-color)); }
.source-info a:hover, .source-info a:focus-visible { text-decoration: underline; }
@media (pointer: coarse) {
  .source, .source-info a { min-height: 34px; }
}
</style>
