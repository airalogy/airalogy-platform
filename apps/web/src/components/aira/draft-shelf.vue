<script setup lang="ts">
import type { ChatDocument } from "./chat-document"
import type { Tools } from "./tools"
import { documentRequest } from "@/service/api/research-documents"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useI18n } from "vue-i18n"
import { draftListRevision, type DraftMeta, type DraftResult, draftUrl } from "./private-draft"

const props = defineProps<{
  doc: ChatDocument
  tools: Tools
  parent?: string
  project?: string
  busy?: boolean
  documents: boolean
}>()
type Entry = Pick<DraftMeta, "kind" | "id" | "updated_at">
const auth = useAuthStore()
const { locale } = useI18n()
const { zh } = props.tools
const rows = ref<Entry[]>([])
const available = computed(() => rows.value.filter(v => v.id !== props.doc.storage.id
  && v.id !== props.tools.storage.id && (v.kind === "document"
  ? props.documents
  : props.tools.allowed(v.kind === "task" ? "research-task-draft" : "protocol-draft"))))
function label(entry: Entry) {
  return entry.kind === "document"
    ? zh("文档", "Document")
    : entry.kind === "task" ? zh("科研任务", "Research task") : zh("协议", "Protocol")
}
const button = ref<HTMLDetailsElement>()
const failure = ref(false)
const loading = ref(false)
const more = ref(false)
let request: AbortController | undefined
let sequence = 0
const blocked = computed(() => props.busy || props.tools.busy || props.doc.locked
  || props.doc.editing || props.doc.choosing || props.doc.storage.failed || props.tools.storage.failed)

async function resume(entry: Entry, auto = false) {
  if (blocked.value || loading.value || (auto && (props.doc.visible || props.tools.turns.length || props.tools.active)))
    return
  const ticket = sequence
  loading.value = true
  failure.value = false
  try {
    if (!await props.doc.storage.flush() || !await props.tools.storage.flush() || ticket !== sequence)
      return
    const result = await documentRequest<DraftResult>({ url: `${draftUrl}/${entry.id}` })
    if (sequence !== ticket || blocked.value || result.id !== entry.id || result.kind !== entry.kind
      || (auto && (props.doc.visible || props.tools.turns.length || props.tools.active))) {
      return
    }
    if (button.value)
      button.value.open = false
    if (entry.kind === "document") {
      props.tools.reset()
      props.doc.storage.open(result)
    }
    else {
      props.doc.pause()
      props.tools.reset()
      props.tools.storage.open(result)
    }
  }
  catch {
    if (ticket === sequence)
      failure.value = true
  }
  finally {
    if (ticket === sequence)
      loading.value = false
  }
}
async function refresh(auto: boolean, offset = 0) {
  request?.abort()
  request = new AbortController()
  const { signal } = request
  if (!auth.userInfo.id)
    return
  try {
    const entries = await documentRequest<Entry[]>({
      url: draftUrl,
      params: { project: props.project, parent: props.parent, offset },
      signal,
      metadata: { noRetry: true },
    })
    if (signal.aborted)
      return
    rows.value = offset ? [...rows.value, ...entries] : entries
    more.value = entries.length === 20
    // A new chat may list unattached drafts, but never insert one automatically.
    if (auto && props.parent && available.value[0])
      await resume(available.value[0], true)
  }
  catch {
    if (!signal.aborted)
      failure.value = true
  }
}
watch([() => props.parent, () => props.project, () => auth.userInfo.id, organizationUid, () => props.documents], () => {
  sequence++
  loading.value = failure.value = more.value = false
  rows.value = []
  void refresh(true)
}, { immediate: true })
watch(draftListRevision, () => void refresh(false))
onScopeDispose(() => {
  sequence++
  request?.abort()
})
</script>

<template>
  <div v-if="available.length || failure || more" class="shelf" data-testid="draft-shelf">
    <details v-if="available.length || more" ref="button">
      <summary><icon-tabler-history /> {{ zh("继续修改草稿", "Resume draft") }} · {{ available.length }}{{ more ? '+' : '' }}</summary>
      <div class="items">
        <button v-for="row in available" :key="row.id" type="button" :disabled="loading || blocked" @click="resume(row)">
          <span>{{ label(row) }}</span>
          <time>{{ new Date(row.updated_at).toLocaleString(locale) }}</time>
        </button>
        <button v-if="more" type="button" @click="refresh(false, rows.length)">{{ zh("查看更多", "Load more") }}</button>
      </div>
    </details>
    <p v-if="failure" role="alert">
      {{ zh("无法读取草稿，请检查访问权限。", "Unable to load drafts. Check access.") }}
      <button type="button" @click="failure = false; refresh(true)">{{ zh("重试", "Retry") }}</button>
    </p>
  </div>
</template>

<style scoped>
.shelf { padding:4px 8px; color:#526986; font-size:13px; min-width:0 }
summary,button { display:flex; align-items:center; gap:6px; min-height:36px; cursor:pointer }
summary::-webkit-details-marker { display:none }
button { color:#225caa; justify-content:space-between; width:100%; padding:4px 8px; flex-wrap:wrap; border-radius:8px }
button:hover { background:#eff5ff }
.items { max-height:220px; overflow:auto }
time { color:#526986; font-size:12px }
@media(pointer:coarse) { summary,button { min-height:44px } }
</style>
