<script setup lang="ts">
import type { UnitMetrics, UnitSummary } from "@/service/api/activity-review"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { reviewApi } from "@/service/api/activity-review"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { periodBounds } from "@/utils/activity-review-period"
import { documentTimeZone, localDocumentDate } from "@/utils/documentBrowse"
import { useI18n } from "vue-i18n"

const props = defineProps<{ labId: string }>()
const emit = defineEmits<{ open: [id: number] }>()
const features = useOrganizationModules()
const scope = useUnitWorkspace()
const { t, locale } = useI18n()
const dates = reactive(periodBounds("month", localDocumentDate(new Date())))
const valid = computed(() => !!dates.from && !!dates.to && dates.from <= dates.to)
const retry = ref(0)
const failed = ref(false)
const result = shallowRef<UnitSummary>()
const columns = computed(() => ([
  { key: "projects", label: t("page.labs.access.unitProjects") },
  { key: "records", label: t("page.labs.access.unitRecords") },
  { key: "meetings", label: t("page.labs.access.unitMeetings") },
  { key: "work", label: t("page.labs.access.unitWork") },
] as const).filter(col => col.key === "projects" || col.key === "records" || features.enabled(col.key)))
const cash = computed(() => [
  { key: "inflow", label: t("page.labs.access.unitFlowIn") },
  { key: "outflow", label: t("page.labs.access.unitFlowOut") },
] as const)
function money(row: UnitMetrics, key: "inflow" | "outflow") {
  return row.finance ? new Intl.NumberFormat(locale.value, { style: "currency", currency: "CNY" }).format(row.finance[key] / 100) : "—"
}

watch(() => [props.labId, scope.selected, scope.descendants, dates.from, dates.to, retry.value], async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  result.value = undefined
  failed.value = false
  if (!valid.value)
    return
  try {
    const data = await reviewApi.overview({
      lab_id: props.labId,
      unit_id: scope.selected ?? undefined,
      include_descendants: scope.descendants,
      date_from: dates.from,
      date_to: dates.to,
      project_id: null,
      members: null,
      time_zone: documentTimeZone(),
    }, controller.signal)
    if (!controller.signal.aborted)
      result.value = data
  }
  catch {
    if (!controller.signal.aborted)
      failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <section class="report" data-testid="unit-report-panel">
    <header>
      <h2 class="aira-type-section-title m-0">{{ scope.selected === null ? t('page.labs.access.unitOverview') : scope.label(scope.selected) }}</h2>
      <div class="dates" role="group" :aria-label="t('page.labs.access.unitPeriod')">
        <input v-model="dates.from" type="date" :max="dates.to" :aria-label="t('page.activityReview.from')">
        <span aria-hidden="true">–</span>
        <input v-model="dates.to" type="date" :min="dates.from" :aria-label="t('page.activityReview.to')">
      </div>
    </header>
    <n-alert v-if="!valid" type="warning">{{ t("page.labs.access.unitBadRange") }}</n-alert>
    <n-alert v-else-if="failed" type="error">
      {{ t("page.projectWork.failed") }} <n-button text @click="retry++">{{ t('common.retry') }}</n-button>
    </n-alert>
    <n-skeleton v-else-if="!result" height="100px" />
    <template v-else>
      <div class="metrics">
        <div v-for="column in columns" :key="column.key">
          {{ column.label }}<strong :data-testid="`metric-${column.key}`">{{ result.total[column.key] }}</strong>
        </div>
      </div>
      <p class="aira-type-meta">
        {{ t("page.labs.access.unitActivityNote") }}
        {{ result.team ? "" : t("page.labs.access.unitPersonalNote") }}
        {{ scope.selected === null ? "" : t("page.labs.access.unitReportNote") }}
      </p>
      <div v-if="result.total.finance" data-testid="unit-finance" class="finance">
        <span v-for="c in cash" :key="c.key">{{ c.label }} <strong>{{ money(result.total, c.key) }}</strong></span>
        <span class="aira-type-meta">{{ t("page.labs.access.unitFinanceNote", { count: result.total.finance.books }) }}</span>
      </div>
      <div v-if="result.rows.some(row => row.id)" class="branches">
        <article v-for="row in result.rows" :key="row.id">
          <button v-if="row.id" type="button" class="text-primary" :title="t('page.labs.access.unitDrill')" @click="emit('open', row.id)">
            {{ row.name }} →
          </button>
          <span v-else>{{ t("page.labs.access.unitDirect") }}</span>
          <dl>
            <div v-for="c in columns" :key="c.key">
              <dt>{{ c.label }}</dt><dd>{{ row[c.key] }}</dd>
            </div>
            <template v-if="result.total.finance">
              <div v-for="c in cash" :key="c.key">
                <dt>{{ c.label }}</dt><dd>{{ money(row, c.key) }}</dd>
              </div>
            </template>
          </dl>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.report { padding-top: 6px; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
header, .dates, .finance { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
header { justify-content: space-between; margin: 0 0 16px; }
.dates { max-width: 100%; }
input { min-width: 0; min-height: 40px; border: 1px solid #d7e0ec; border-radius: 8px; padding: 6px; }
.metrics { display: grid; gap: 10px; grid-template-columns: repeat(4, minmax(0,1fr)); }
.metrics > div { padding: 14px 16px; border-radius: 12px; background: #f3f7fd; color: #405a79; }
.metrics strong { display: block; font-size: 1.6rem; color: #193d6c; margin-top: 6px; }
.finance { gap: 10px 22px; padding-bottom: 16px; }
.branches { border-top: 1px solid #dce6f2; }
article { display: grid; grid-template-columns: minmax(120px,1fr) 3fr; align-items: center; gap: 10px; border-bottom: 1px solid #e6edf7; padding: 12px 0; }
button { text-align: left; font-weight: 600; min-height: 40px; }
button:hover { text-decoration: underline; }
dl { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,96px),1fr)); gap: 10px; margin: 0; }
dt { font-size: .8125rem; color: #596d86; }
dd { margin: 3px 0 0; font-weight: 600; }
@media (max-width: 760px) {
  .metrics { grid-template-columns: repeat(2, minmax(0,1fr)); }
  article { grid-template-columns: 1fr; }
  .dates { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); gap: 4px; }
  dl { grid-template-columns: repeat(2,1fr); }
}
</style>
