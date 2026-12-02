<script setup lang="ts">
import type {
  ResearchActivityFilters,
  ResearchLogManualEntry,
  ResearchLogScopeParams,
  ResearchLogSource,
  ResearchLogTimelineItem,
} from "@/service/api/research-log"
import { fetchResearchActivitySummary, fetchResearchLogEntry, fetchResearchLogTimeline } from "@/service/api/research-log"
import { documentTimeZone, localDocumentDate } from "@/utils/documentBrowse"
import ResearchLogEntryModal from "@/views/record-diary/modules/research-log-entry-modal.vue"
import ResearchLogList from "@/views/record-diary/modules/research-log-list.vue"
import { useI18n } from "vue-i18n"
import ActivityHeatmap from "./activity-heatmap.vue"

const props = withDefaults(defineProps<{ scope: ResearchLogScopeParams, filters?: ResearchActivityFilters, heading?: string, title?: string, scopeLabel?: string, compact?: boolean, organizationOverview?: boolean }>(), {
  compact: false,
})
const { t } = useI18n()
const route = useRoute()
const linkedEntry = ref<ResearchLogManualEntry>()
const linkedEntryError = ref(false)
watch([() => route.query.entry, () => props.scope.project_id, () => props.compact], async ([id, project, compact], _, cleanup) => {
  let active = true
  cleanup(() => {
    active = false
  })
  linkedEntry.value = undefined
  linkedEntryError.value = false
  if (compact || !project || typeof id !== "string" || !/^[0-9a-f-]{36}$/i.test(id))
    return
  try {
    const entry = await fetchResearchLogEntry(id)
    if (entry.project_id !== project)
      throw new Error("Entry unavailable")
    if (active)
      linkedEntry.value = entry
  }
  catch {
    if (active)
      linkedEntryError.value = true
  }
}, { immediate: true })
const year = ref(new Date().getFullYear())
const source = ref<ResearchLogSource>("all")
const selected = ref("")
const days = ref<{ date: string, count: number }[]>([])
const items = ref<ResearchLogTimelineItem[]>([])
const total = ref(0)
const page = ref(1)
const busy = ref(false)
const error = ref("")
const canWrite = ref(false)
const logModal = ref<InstanceType<typeof ResearchLogEntryModal>>()
const pageSize = computed(() => props.compact && !(props.organizationOverview && selected.value) ? 3 : 20)
let requestId = 0
const bounds = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  if (props.compact) {
    const start = new Date(today)
    start.setDate(start.getDate() - 89)
    return { start, end: today }
  }
  return {
    start: new Date(year.value || today.getFullYear(), 0, 1),
    end:
      year.value === today.getFullYear()
        ? today
        : new Date(year.value || today.getFullYear(), 11, 31),
  }
})
const options = computed(() =>
  ["all", "meeting", "document", "record", "research", "protocol", "knowledge"].map(value => ({
    value,
    label: t(`page.researchActivity.types.${value}`),
  })),
)
const rangeLabel = computed(
  () => `${localDocumentDate(bounds.value.start)} — ${localDocumentDate(bounds.value.end)}`,
)
async function load() {
  const id = ++requestId
  busy.value = true
  error.value = ""
  items.value = []
  total.value = 0
  const params = { ...props.scope, ...props.filters, organization_overview: props.organizationOverview || undefined, group_meeting_actions: true, source: source.value, time_zone: documentTimeZone() }
  try {
    const [summary, timeline] = await Promise.all([
      fetchResearchActivitySummary({
        ...params,
        date_from: localDocumentDate(bounds.value.start),
        date_to: localDocumentDate(bounds.value.end),
      }),
      fetchResearchLogTimeline({
        ...params,
        date_from: selected.value || localDocumentDate(bounds.value.start),
        date_to: selected.value || localDocumentDate(bounds.value.end),
        page: page.value,
        page_size: pageSize.value,
      }),
    ])
    if (id !== requestId)
      return
    days.value = summary.summary
    items.value = timeline.items
    total.value = timeline.total_count
    canWrite.value = timeline.can_write
  }
  catch (e) {
    if (id === requestId) {
      days.value = []
      canWrite.value = false
      error.value = (e as Error).message || t("page.researchActivity.failed")
    }
  }
  finally {
    if (id === requestId)
      busy.value = false
  }
}
function selectDay(day: string) {
  selected.value = selected.value === day ? "" : day
  page.value = 1
}
function reset() {
  selected.value = ""
  page.value = 1
}
watch(
  [() => JSON.stringify(props.scope), () => route.query.day, () => route.query.source],
  () => {
    const day = route.query.day
    const validDay = !props.compact && typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day) && !Number.isNaN(Date.parse(day))
    selected.value = validDay ? day : ""
    year.value = validDay ? Number(day.slice(0, 4)) : new Date().getFullYear()
    source.value = (options.value.find(option => option.value === route.query.source)?.value ?? "all") as ResearchLogSource
    page.value = 1
  },
  { immediate: true },
)
watch(() => props.filters, () => {
  page.value = 1
})
watch([() => JSON.stringify(props.scope), () => props.filters, selected, source, year, page], load, { immediate: true })
onBeforeUnmount(() => requestId++)
</script>

<template>
  <section
    class="research-activity min-w-0 border rounded-xl bg-white p-4 space-y-4 sm:p-5"
    data-testid="research-activity"
  >
    <research-log-list v-if="linkedEntry" :items="[linkedEntry]" @edit="logModal?.open($event)" />
    <p v-if="linkedEntryError" role="alert">{{ t("page.meetings.unavailable") }}</p>
    <header class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="m-0 text-xl font-semibold">
          {{ heading || title || t("page.researchActivity.title") }}
        </h2><p v-if="!compact" class="mb-0 mt-1 text-sm text-gray-500">
          {{ t("page.researchActivity.hint") }}
        </p>
      </div>
      <router-link
        v-if="compact && scope.scope_type === 'project'"
        class="text-primary"
        :to="{ name: 'project-records', params: route.params }"
      >
        {{ t("page.researchActivity.viewAll") }} →
      </router-link>
      <div v-if="!compact && (canWrite || $slots.actions)" class="flex flex-wrap items-center gap-2">
        <slot name="actions" :day="selected || undefined" />
        <research-log-entry-modal
          v-if="canWrite"
          ref="logModal"
          :scope="scope"
          :scope-label="scopeLabel || heading || title || t('page.researchActivity.title')"
          @saved="load"
        />
      </div>
    </header>
    <div class="activity-filters flex flex-wrap items-center gap-2 text-sm">
      <n-select
        v-model:value="source"
        :options="options"
        size="small"
        class="!w-32"
        data-testid="activity-type"
        @update:value="reset"
      />
      <label v-if="!compact" class="flex items-center gap-2">{{ t("page.researchActivity.year")
      }}<n-input-number
        v-model:value="year"
        :min="1900"
        :max="new Date().getFullYear()"
        :show-button="false"
        size="small"
        class="!w-20"
        @update:value="reset"
      /></label>
      <div class="flex items-center gap-1 text-xs text-gray-500">
        <span>{{ rangeLabel }}</span>
        <n-popover trigger="click" placement="bottom">
          <template #trigger>
            <n-button quaternary circle size="tiny" :aria-label="t('page.researchActivity.timeZoneDetails')" data-testid="activity-timezone-info">
              <template #icon>
                <n-icon :size="15">
                  <icon-tabler-info-circle />
                </n-icon>
              </template>
            </n-button>
          </template>
          <span data-testid="activity-timezone-details">{{ t('page.researchActivity.timeZoneHint', { timeZone: documentTimeZone() }) }}</span>
        </n-popover>
      </div>
    </div>
    <n-alert v-if="error" type="error" role="alert">
      {{ error }}
      <n-button size="small" @click="load">
        {{ t("page.researchActivity.retry") }}
      </n-button>
    </n-alert>
    <n-spin :show="busy">
      <div :class="{ 'overview-activity-grid': compact }">
        <activity-heatmap :start="bounds.start" :end="bounds.end" :days="days" :selected="selected" :busy="busy" @select="selectDay" />
        <div class="min-w-0">
          <div :class="compact ? 'mb-1' : 'mb-3 mt-5'" class="flex flex-wrap items-center justify-between gap-3">
            <h3 class="m-0 text-base font-medium" data-testid="activity-list-title">
              {{
                selected
                  ? `${selected} · ${t("page.researchActivity.dayEvents")}`
                  : t("page.researchActivity.recent")
              }}
              <span v-if="!busy" class="text-gray-500">({{ total }})</span>
            </h3>
            <n-button v-if="selected" size="small" data-testid="activity-clear-date" @click="reset">
              {{ t("page.researchActivity.clearDate") }}
            </n-button>
          </div>
          <p
            v-if="!busy && !error && !items.length"
            class="py-6 text-center text-gray-500"
            data-testid="activity-empty"
          >
            {{ selected ? t("page.researchActivity.emptyDay") : t("page.researchActivity.empty") }}
          </p>
          <research-log-list v-else-if="!error && !busy" :items="items" :compact="compact" :show-project="organizationOverview" @edit="logModal?.open($event)" />
          <n-pagination
            v-if="(!compact || (organizationOverview && selected)) && total > pageSize"
            v-model:page="page"
            :item-count="total"
            :page-size="pageSize"
            class="mt-4"
          />
          <router-link
            v-if="compact && !organizationOverview && selected && total > pageSize" class="text-sm text-primary" data-testid="view-day"
            :to="{ name: 'project-records', params: route.params, query: { day: selected, source } }"
          >
            {{ t('page.researchActivity.viewDay', { count: total }) }} →
          </router-link>
        </div>
      </div>
    </n-spin>
  </section>
</template>

<style scoped>
.overview-activity-grid { display: grid; gap: 14px 24px; align-items: start; }
@media (min-width: 700px) {
  .overview-activity-grid { grid-template-columns: max-content minmax(0, 1fr); }
}
</style>
