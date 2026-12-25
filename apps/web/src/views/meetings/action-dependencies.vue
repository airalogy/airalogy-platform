<script setup lang="ts">
import type { MeetingActionDraft } from "@/service/api/meetings"
import type { ProjectWork } from "@/service/api/project-work"
import { listProjectWork } from "@/service/api/project-work"
import { useDebounceFn } from "@vueuse/core"
import LinkIcon from "~icons/tabler/git-branch"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  projectId: string
  row: MeetingActionDraft
  rows: MeetingActionDraft[]
  disabled: boolean
}>()
const ids = defineModel<string[]>({ required: true })
const { t } = useI18n()
const expanded = ref(false)
const search = ref("")
const matches = ref<ProjectWork[]>([])
const retained = ref<ProjectWork[]>([])
const loading = ref(false)
const failed = ref(false)
let request = 0
const fetchMatches = useDebounceFn(async (q: string, ticket: number) => {
  try {
    const result = await listProjectWork({ project_id: props.projectId, q, page_size: 40 })
    if (ticket === request)
      matches.value = result.items
  }
  catch {
    if (ticket === request)
      failed.value = true
  }
  finally {
    if (ticket === request)
      loading.value = false
  }
}, 200)
function query(value = "") {
  retained.value = Array.from(new Map([...retained.value, ...matches.value].filter(item => ids.value.includes(item.id)).map(item => [item.id, item])).values())
  matches.value = []
  search.value = value.trim()
  loading.value = true
  failed.value = false
  void fetchMatches(search.value, ++request)
}

// Exclude this row and every downstream draft, including indirect dependents.
const excluded = computed(() => {
  const result = new Set([props.row.id])
  function visit(id: string) {
    for (const row of props.rows) {
      if (!result.has(row.id) && row.dependency_ids.includes(id)) {
        result.add(row.id)
        visit(row.id)
      }
    }
  }
  visit(props.row.id)
  return result
})
const options = computed(() => {
  const drafts = props.rows.flatMap((row, index) => {
    if (excluded.value.has(row.id) || (!row.title.trim() && !ids.value.includes(row.id)))
      return []
    const name = t("page.projectWork.dependsNew", { n: index + 1 })
    const label = row.title.trim() ? `${name} · ${row.title.trim()}` : name
    if (!ids.value.includes(row.id) && !label.toLowerCase().includes(search.value.toLowerCase()))
      return []
    return [{ label, value: row.id }]
  })
  const existing = new Map([...retained.value, ...matches.value].map(item => [item.id, item]))
  return [...drafts, ...Array.from(existing.values(), item => ({
    value: item.id,
    label: [item.work_number ? `#${item.work_number}` : "", item.title, t(`page.projectWork.states.${item.state}`)].filter(Boolean).join(" · "),
  }))]
})
</script>

<template>
  <div class="min-w-0" :class="{ 'dependencies-open': expanded || ids.length }" data-testid="action-dependencies">
    <n-button v-if="!expanded && !ids.length" text size="small" type="primary" :disabled="disabled" @click="expanded = true">
      <template #icon><link-icon /></template>
      {{ t("page.projectWork.dependencies") }}
    </n-button>
    <template v-else>
      <span class="mb-1.5 block text-sm">{{ t("page.projectWork.dependencies") }}</span>
      <n-select
        v-model:value="ids" :options="options" :loading="loading" :disabled="disabled"
        :aria-label="t('page.projectWork.dependencies')" :placeholder="t('page.projectWork.dependsPick')"
        multiple filterable clearable remote :max-tag-count="2" :show-checkmark="true"
        @search="query" @update:show="open => open && query()"
      />
      <p v-if="failed" class="text-sm text-red-600" role="alert">
        {{ t("page.meetings.workOptionsError") }}
        <n-button text type="primary" @click="query(search)">{{ t("common.retry") }}</n-button>
      </p>
      <p v-else-if="ids.length" class="mt-1 text-sm text-gray-500">{{ t("page.projectWork.dependsHint") }}</p>
    </template>
  </div>
</template>
