<script setup lang="ts">
import type { AiraReference, LibraryKind } from "@/service/api/meetings"
import { documentRequest } from "@/service/api/research-documents"
import { useI18n } from "vue-i18n"

const props = defineProps<{ projectId: string, disabled: boolean }>()
const emit = defineEmits<{ focus: [] }>()
const text = defineModel<string>("text", { required: true })
const refs = defineModel<AiraReference[]>({ required: true })
const { locale, t } = useI18n()
const tr = (zh: string, en: string) => locale.value.startsWith("zh") ? zh : en
const panel = ref<"pick" | "commands" | null>(null)
const kind = ref<LibraryKind>("paper")
const area = ref("current")
const search = ref("")
const error = ref(false)
const busy = ref(false)
const results = shallowRef<AiraReference[]>([])
const categories: LibraryKind[] = ["paper", "document", "knowledge", "record", "analysis", "protocol"]
const commands = {
  paper: ["/文献", "/papers"],
  document: ["/文档", "/documents"],
  knowledge: ["/知识", "/knowledge"],
  record: ["/记录", "/records"],
  protocol: ["/协议", "/protocols"],
  analysis: ["/分析", "/analyses"],
  external: ["/站外文献", "/external"],
}
const isExternal = computed(() => /^\/(?:站外文献|external)(?:\s|$)/i.test(text.value))
const areas = computed(() => [
  { label: tr("当前项目与组织", "Project & organization"), value: "current" },
  { label: tr("同组织其他项目", "Other projects"), value: "other" },
  { label: tr("仅自己可见", "Personal"), value: "personal" },
])
const options = computed(() => categories.filter(k => area.value === "current"
  || (k !== "record" && (area.value !== "personal" || !["protocol", "analysis"].includes(k))))
  .map(value => ({ value, label: t(`page.projectAira.kind.${value}`) })))
watch(options, (values) => {
  if (!values.some(v => v.value === kind.value))
    kind.value = "paper"
})
const added = (item: AiraReference) => refs.value.some(i => i.id === item.id && i.kind === item.kind && i.version === item.version)
function choose(item: AiraReference) {
  if (added(item) || refs.value.length >= 5)
    return
  refs.value = [...refs.value, item]
  close()
  emit("focus")
}
function close() {
  panel.value = null
  search.value = ""
}
function pickCommand(pair: string[]) {
  text.value = `${tr(pair[0], pair[1])} ${text.value.replace(/^\/\s*/, "")}`
  close()
  emit("focus")
}
watch(() => props.disabled, (v) => {
  if (v)
    close()
})
watch(text, (value) => {
  if (props.disabled)
    return
  if (value === "/") {
    panel.value = "commands"
    return
  }
  if (panel.value === "commands")
    close()
  if (/(?:^|\s)@$/.test(value)) {
    text.value = value.slice(0, -1)
    panel.value = "pick"
  }
})
watch([panel, kind, area, search, () => props.projectId], ([mode], _, onCleanup) => {
  results.value = []
  if (mode !== "pick")
    return
  busy.value = true
  error.value = false
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const rows = await documentRequest<AiraReference[]>({
        url: "/meetings/aira/references",
        params: { project_id: props.projectId, area: area.value, kind: kind.value, q: search.value.trim() },
        signal: controller.signal,
        metadata: { noRetry: true, showError: false },
      })
      if (!controller.signal.aborted)
        results.value = rows
    }
    catch {
      if (!controller.signal.aborted)
        error.value = true
    }
    finally {
      if (!controller.signal.aborted)
        busy.value = false
    }
  }, search.value ? 220 : 0)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
})
</script>

<template>
  <div class="library-bar" data-testid="aira-library">
    <n-popover :show="!!panel" trigger="manual" placement="top-start" :show-arrow="false" :style="{ padding: '0' }" @clickoutside="close" @keydown.esc="close">
      <template #trigger>
        <button type="button" class="add-source" :aria-expanded="!!panel" :title="tr('指定参考资料或检索范围', 'Choose sources or a search')" :disabled="disabled" @click="panel ? close() : panel = 'pick'">
          <icon-tabler-at /><span>{{ tr("引用资料", "Sources") }}</span>
        </button>
      </template>
      <div class="picker" data-testid="aira-source-picker" @keydown.esc.stop="close" @keydown.enter.stop>
        <div class="tabs">
          <button type="button" :aria-pressed="panel === 'pick'" @click="panel = 'pick'">{{ tr("@ 指定资料", "@ Sources") }}</button>
          <button type="button" :aria-pressed="panel === 'commands'" @click="panel = 'commands'">{{ tr("/ 指定检索", "/ Search") }}</button>
          <button type="button" class="ml-auto" :aria-label="t('common.close')" @click="close"><icon-tabler-x /></button>
        </div>
        <template v-if="panel === 'pick'">
          <div class="grid grid-cols-[1fr_1.45fr] gap-2">
            <n-select v-model:value="kind" :to="false" :options="options" :aria-label="tr('资料类型', 'Source type')" />
            <n-select v-model:value="area" :to="false" :options="areas" :aria-label="tr('查找范围', 'Scope')" />
          </div>
          <n-input v-model:value="search" clearable maxlength="120" :placeholder="tr('搜索可读资料', 'Search accessible sources')" @keydown.enter.prevent />
          <p v-if="area !== 'current'" class="hint">{{ tr("选中的内容会用于本次项目对话，并发送给配置的 AI 服务。", "Selected content will be used in this project chat and sent to the configured AI service.") }}</p>
          <p v-if="busy || error || !results.length" role="status" class="hint">{{ busy ? tr("正在查找…", "Searching…") : error ? t("page.projectAira.searchFailed") : tr("没有找到可用资料", "No sources found") }}</p>
          <div v-else class="matches">
            <button v-for="row in results" :key="`${row.id}:${row.version}`" type="button" :disabled="added(row) || refs.length >= 5" @click="choose(row)">
              <span>{{ row.title }}<small>{{ row.project || (row.scope === "lab" ? tr("组织共享", "Organization") : tr("个人", "Personal")) }}</small></span>
              <icon-tabler-check v-if="added(row)" /><icon-tabler-plus v-else />
            </button>
          </div>
          <p v-if="refs.length >= 5" class="hint">{{ tr("每次最多指定 5 份资料", "Select up to five sources") }}</p>
        </template>
        <div v-else class="matches">
          <button v-for="(pair, key) in commands" :key="key" type="button" @click="pickCommand(pair)">
            <strong>{{ tr(pair[0], pair[1]) }}</strong>
            <small>{{ key === 'external' ? tr("发送关键词至外部服务", "Send keywords externally") : t(`page.projectAira.kind.${key}`) }}</small>
          </button>
        </div>
      </div>
    </n-popover>
    <button v-for="(refItem, index) in refs" :key="index" type="button" :disabled="disabled" class="reference" :title="refItem.title" :aria-label="`${tr('移除', 'Remove')} ${refItem.title}`" @click="refs = refs.filter((_, i) => i !== index)">
      <span>{{ refItem.title }}</span><icon-tabler-x />
    </button>
    <small v-if="isExternal" role="status">{{ tr("仅将指令后的文字发送至配置的外部文献服务。请勿输入保密内容。", "Only text after the command goes to the configured external search service. Omit confidential details.") }}</small>
  </div>
</template>

<style scoped>
.library-bar,.tabs,.add-source,.reference { display:flex; align-items:center; gap:5px; }
.library-bar { flex-wrap:wrap; min-width:0; }
button { cursor:pointer; border:0; background:none; color:inherit; border-radius:7px; min-height:32px; padding:4px 8px; }
button:disabled { cursor:default; opacity:.55; }
button:focus-visible,button:hover:not(:disabled),.tabs button[aria-pressed=true],.reference { background:#edf4ff; color:#1457b8; }
.add-source,.reference { font-size:13px; color:#275999; max-width:100%; }
.reference span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:160px; }
.picker { width:min(344px,calc(100vw - 28px)); max-height:min(480px,55dvh); display:grid; gap:9px; padding:12px; overflow:auto; font-size:14px; }
.matches { max-height:250px; overflow:auto; overscroll-behavior:contain; }
.matches button { width:100%; display:flex; justify-content:space-between; align-items:center; gap:9px; text-align:left; min-height:40px; overflow-wrap:anywhere; }
svg { flex-shrink:0; }
small,.hint { display:block; color:#586d86; margin:0; font-size:12px; }
@media (pointer:coarse) { button { min-height:40px; } }
</style>
