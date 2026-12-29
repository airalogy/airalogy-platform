<script setup lang="ts">
import { toolHistoryKey } from "@/components/aira/tools"
import { type AccountChatSummary, getAccountChatHistory, getChatConversation } from "@/service/api/chat"
import { useChatInfoStore } from "@airalogy/components/chat/composables/useChatInfoStore"
import { useChatStore } from "@airalogy/components/chat/store"
import { localizeMemoryTitle } from "@airalogy/components/chat/utils/memory-history"

const emit = defineEmits<{ opened: [] }>()
const store = useChatStore()
const router = useRouter()
const { loading: responding, chatId, session } = useChatInfoStore()!
const tools = inject(toolHistoryKey, undefined)
const toolEntries = ref<{ id: string, title: string, updated: string }[]>([])
watch([() => tools?.historyRevision, () => session.value?.serverId], async (_, __, cleanup) => {
  if (!tools)
    return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  toolEntries.value = []
  try {
    const entries = await tools.readIndex(controller.signal)
    if (!controller.signal.aborted)
      toolEntries.value = entries.map(item => ({ id: item.id, title: tools.label(item.kind), updated: item.updated }))
  }
  catch { /* The regular account history remains available. */ }
}, { immediate: true })
const items = ref<AccountChatSummary[]>([])
const displayItems = computed(() => items.value.map(item => ({
  ...item,
  title: localizeMemoryTitle(item.title, item.title_is_memory_request),
})))
const page = ref(1)
const more = ref(false)
const busy = ref(false)
const failed = ref(false)
const openError = ref(false)
let sequence = 0

async function load(next: boolean) {
  if (busy.value)
    return
  busy.value = true
  failed.value = false
  try {
    const number = next ? page.value + 1 : 1
    const data = await getAccountChatHistory(number)
    const previous = next ? items.value : []
    const byId = new Map(previous.map(item => [item.id, item]))
    data.items.forEach(item => byId.set(item.id, item))
    items.value = [...byId.values()]
    page.value = number
    more.value = data.has_more
  }
  catch { failed.value = true }
  finally { busy.value = false }
}

async function select(item: AccountChatSummary) {
  const { id } = item
  const current = ++sequence
  openError.value = false
  try {
    if (item.kind === "meeting" || item.kind === "project") {
      await router.push({ name: item.kind === "project" && !item.meeting_id ? "project-overview" : "project-meetings", params: { labUid: item.lab_uid, projectUid: item.project_uid }, query: { aira: id, meeting: item.meeting_id || undefined } })
      emit("opened")
      return
    }
    const detail = await getChatConversation(id)
    if (sequence !== current || responding.value)
      return
    if (!detail || detail.id !== id)
      throw new Error("Unavailable")
    store.restoreAccountConversation(detail)
    store.reloadRoute(id)
    emit("opened")
  }
  catch {
    if (sequence === current)
      openError.value = true
  }
}

watch(responding, (active) => {
  if (!active)
    void load(false)
})
onMounted(() => load(false))
onBeforeUnmount(() => sequence++)
</script>

<template>
  <section data-testid="account-chat-history" class="min-h-0 flex flex-col gap-1 overflow-auto px-2">
    <details v-if="tools && toolEntries.length" class="tool-history">
      <summary><icon-tabler-history /> {{ tools.zh("工具记录", "Tool history") }}</summary>
      <button
        v-for="entry in toolEntries" :key="entry.id" type="button" class="history-row"
        :disabled="responding || tools.busy || !!tools.draft" @click="tools.restore(entry.id); emit('opened')"
      >
        <span class="history-row__text">{{ entry.title }}<small class="history-row__source">{{ new Date(entry.updated).toLocaleString() }}</small></span>
      </button>
    </details>
    <button
      v-for="item in displayItems" :key="item.id" type="button" class="history-row"
      :data-chat-id="item.id" :disabled="responding || tools?.busy" :title="item.title"
      :aria-current="item.id === (session?.serverId || chatId) ? 'page' : undefined" @click="select(item)"
    >
      <span class="history-row__icon" aria-hidden="true">
        <icon-tabler-calendar-event v-if="item.kind === 'meeting'" />
        <icon-tabler-folder v-else-if="item.kind === 'project'" />
        <icon-tabler-message-circle v-else />
      </span>
      <span class="history-row__text">
        <span class="history-row__title">{{ item.title || $t('chat.newChatButton') }}</span>
        <small v-if="item.kind === 'meeting' || item.kind === 'project'" class="history-row__source">
          {{ $t(item.kind === 'project' ? 'common.project' : 'page.meetings.title') }}<template v-if="item.project_name"> · {{ item.project_name }}</template>
        </small>
      </span>
    </button>
    <p v-if="openError" role="alert">
      {{ $t("chat.historyUnavailable") }}
    </p>
    <n-spin v-if="busy" size="small" />
    <n-button v-else-if="failed" size="small" @click="load(items.length > 0)">
      {{ $t("common.retry") }}
    </n-button>
    <n-button v-else-if="more" size="small" @click="load(true)">
      {{ $t("page.home.loadMore") }}
    </n-button>
    <p v-else-if="!items.length && !toolEntries.length" class="aira-text-muted p-2">
      {{ $t("chat.noAccountHistory") }}
    </p>
  </section>
</template>

<style scoped>
.tool-history summary { cursor: pointer; padding: 9px; color: var(--aira-text-muted); font-size: 13px }
.history-row {
  display: flex;
  flex: none;
  align-items: center;
  gap: .65rem;
  width: 100%;
  min-height: 42px;
  padding: .5rem .625rem;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--aira-text-primary);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.history-row:hover:enabled { background: #f2f5f9; }
.history-row[aria-current="page"] { background: #eaf2ff; color: #174e92; }
.history-row:focus-visible { outline: 2px solid #2563bf; outline-offset: -2px; }
.history-row:disabled { cursor: default; opacity: .55; }
.history-row__icon { display: grid; flex: none; place-items: center; color: var(--aira-text-secondary); }
.history-row__icon svg { width: 1rem; height: 1rem; }
.history-row__text { display: grid; flex: 1; min-width: 0; gap: .18rem; }
.history-row__title, .history-row__source { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-row__title { font-size: .875rem; line-height: 1.45; }
.history-row__source { color: var(--aira-text-secondary); font-size: .75rem; line-height: 1.35; }
@media (pointer: coarse) {
  .history-row { min-height: 44px; }
}
</style>
