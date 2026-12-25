<script setup lang="ts">
import type { Shortcut, useWorkspaceShortcuts } from "@/composables/useWorkspaceShortcuts"
import type { InputInst } from "naive-ui"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { shortcutGroup, shortcutKey } from "@/composables/useWorkspaceShortcuts"
import PinIcon from "~icons/tabler/pin"
import SearchIcon from "~icons/tabler/search"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  group: ReturnType<typeof shortcutGroup>
  shortcuts: ReturnType<typeof useWorkspaceShortcuts>
  subtitle: (item: Shortcut) => string
}>()
defineEmits<{ close: [], choose: [item: Shortcut] }>()
const { t } = useI18n()
const { pinned, choices, busy, searchProjects } = props.shortcuts
const scope = useUnitWorkspace()
const projects = props.group === "projects"
const input = ref<InputInst>()
watch(input, field => field?.focus(), { flush: "post" })
const query = ref("")
const results = shallowRef<Shortcut[]>([])
const loading = ref(false)
const failed = ref(false)
const more = ref(false)
const hits = computed(() => {
  const fixed = new Set(pinned.value.map(shortcutKey))
  const term = query.value.trim().toLowerCase()
  if (projects)
    return results.value.filter(item => !fixed.has(shortcutKey(item)))
  return choices.value.filter(item => shortcutGroup(item) === "quick"
    && [item.title, props.subtitle(item)].join(" ").toLowerCase().includes(term))
})
let page = 0
let generation = 0
async function load() {
  const run = ++generation
  loading.value = true
  failed.value = false
  try {
    const data = await searchProjects(query.value.trim(), page + 1)
    if (run !== generation)
      return
    if (!data) {
      failed.value = true
      return
    }
    results.value = [...results.value, ...data.items]
    more.value = data.more
    page++
  }
  catch {
    if (run === generation)
      failed.value = true
  }
  finally {
    if (run === generation)
      loading.value = false
  }
}
if (projects) {
  watch([query, () => scope.filter], (_, __, onCleanup) => {
    page = 0
    results.value = []
    more.value = failed.value = false
    loading.value = true
    const timer = setTimeout(load, query.value ? 220 : 0)
    onCleanup(() => {
      generation++
      clearTimeout(timer)
    })
  }, { immediate: true })
}
</script>

<template>
  <n-modal
    show preset="card" size="small" :title="t(projects ? 'sidebar.addProject' : 'sidebar.add')"
    style="width: min(420px, 94vw); margin: 12dvh auto auto; border-radius: 14px" :bordered="false" :auto-focus="false"
    @update:show="!$event && $emit('close')"
  >
    <div class="picker" data-testid="shortcut-picker">
      <n-input ref="input" v-model:value="query" clearable :maxlength="projects ? 64 : undefined" :placeholder="t(projects ? 'sidebar.searchProject' : 'sidebar.search')">
        <template #prefix><search-icon aria-hidden="true" /></template>
      </n-input>
      <div class="results" :aria-busy="loading">
        <button
          v-for="item in hits" :key="shortcutKey(item)" class="result" type="button" :disabled="busy"
          :title="item.title" :aria-label="`${t('sidebar.pin')} · ${item.title} · ${subtitle(item)}`" @click="$emit('choose', item)"
        >
          <span><strong>{{ item.title }}</strong><small>{{ subtitle(item) }}</small></span>
          <pin-icon aria-hidden="true" />
        </button>
        <div v-if="loading" class="status" role="status"><n-spin size="small" /></div>
        <button v-else-if="failed" class="status" type="button" @click="load">{{ t('sidebar.projectRetry') }}</button>
        <button v-else-if="more" class="status" type="button" @click="load">{{ t('sidebar.loadMore') }}</button>
        <p v-else-if="!hits.length" role="status" class="status">{{ t(query || projects ? 'sidebar.noMatches' : 'sidebar.tip') }}</p>
      </div>
    </div>
  </n-modal>
</template>

<style scoped>
.picker { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
.results { max-height: min(420px, 50dvh); overflow: auto; overscroll-behavior: contain; }
button { border: 0; background: none; cursor: pointer; font: inherit; color: inherit; border-radius: 8px; }
button:hover, button:focus-visible { background: #edf4ff; color: #145bc5; }
button:focus-visible { outline: 2px solid #2563eb; outline-offset: -2px; }
.result { display: flex; justify-content: space-between; align-items: center; gap: 12px; width: 100%; text-align: left; padding: 10px; }
.result span { display: grid; gap: 2px; overflow-wrap: anywhere; }
.result svg { width: 16px; height: 16px; flex: none; color: #577398; }
strong { font-weight: 500; }
small, .status { font-size: 13px; color: #60718a; }
.status { width: 100%; text-align: center; margin: 0; padding: 14px 8px; }
button.status { color: #145bc5; }
</style>
