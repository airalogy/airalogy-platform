<script setup lang="ts">
import { type DocumentSummary, listResearchDocuments } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import MonthIcon from "~icons/tabler/calendar-month"
import WeekIcon from "~icons/tabler/calendar-week"
import ArrowIcon from "~icons/tabler/chevron-right"
import SummaryIcon from "~icons/tabler/file-pencil"
import FileIcon from "~icons/tabler/file-text"
import { useI18n } from "vue-i18n"

const { t, locale } = useI18n()
const auth = useAuthStore()
const cards = [
  { period: "week", icon: WeekIcon },
  { period: "month", icon: MonthIcon },
  { period: "custom", icon: SummaryIcon },
] as const
const pageSize = 10
const page = ref(1)
const retry = ref(0)
const result = shallowRef<{ items: DocumentSummary[], total_count: number }>()
const failed = ref(false)
const stamp = computed(() => new Intl.DateTimeFormat(locale.value, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }))
watch(() => auth.userInfo.id, () => {
  page.value = 1
})
watch([() => auth.userInfo.id, page, retry], async ([user], _, onCleanup) => {
  let stale = false
  onCleanup(() => {
    stale = true
  })
  result.value = undefined
  failed.value = false
  if (!user)
    return
  try {
    const rows = await listResearchDocuments({ scope_type: "personal" }, { work_reports: true, page: page.value, page_size: pageSize })
    if (!stale)
      result.value = rows
  }
  catch {
    if (!stale)
      failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <section class="reports" data-testid="work-reports" :aria-label="t('writing.reportCollection')">
    <div class="templates">
      <router-link
        v-for="{ period, icon } in cards" :key="period" class="template-card" :class="period"
        :data-testid="`write-${period}`" :to="{ name: 'activity-review', query: { report: period } }"
      >
        <span class="mark"><component :is="icon" aria-hidden="true" /></span>
        <span><strong>{{ t(`workCenter.${period}`) }}</strong><small>{{ t(`workCenter.${period}Range`) }}</small></span>
        <arrow-icon class="arrow" aria-hidden="true" />
      </router-link>
    </div>
    <p class="hint">{{ t("workCenter.reportsHint") }}</p>
    <h2>{{ t("workCenter.recent") }}</h2>
    <n-alert v-if="failed" type="error">
      {{ t("workCenter.reportsError") }} <n-button text @click="retry++">{{ t("common.retry") }}</n-button>
    </n-alert>
    <n-skeleton v-else-if="!result" text :repeat="3" />
    <template v-else>
      <p v-if="!result.items.length" class="empty">{{ t("workCenter.noReports") }}</p>
      <ul v-else>
        <li v-for="doc in result.items" :key="doc.id">
          <router-link
            class="report-row" data-testid="work-report-link"
            :to="{ name: 'research-document-detail', params: { documentId: doc.id }, query: { from: 'work-reports' } }"
          >
            <file-icon class="file" aria-hidden="true" />
            <span class="title">{{ doc.title }}</span>
            <span class="state" :class="doc.state">{{ t(`workCenter.${doc.state}`) }}</span>
            <time :datetime="doc.updated_at">{{ t("workCenter.updated", { date: stamp.format(new Date(doc.updated_at)) }) }}</time>
            <arrow-icon class="arrow" aria-hidden="true" />
          </router-link>
        </li>
      </ul>
      <n-pagination v-if="result.total_count > pageSize" v-model:page="page" :item-count="result.total_count" :page-size="pageSize" :page-slot="5" class="mt-4" />
    </template>
  </section>
</template>

<style scoped>
.reports { color:#1b2e47; min-width:0; }
.templates { display:grid; gap:12px; grid-template-columns:repeat(3,minmax(0,1fr)); }
.template-card { --ink:#2168d7; --wash:#eaf2ff; padding:1.1rem; display:flex; gap:.8rem; align-items:center; color:inherit; border:1px solid #dce5ef; border-radius:12px; }
.month { --ink:#087867; --wash:#e3f7f2; }
.custom { --ink:#7054b6; --wash:#f2edff; }
.mark { display:grid; place-items:center; background:var(--wash); color:var(--ink); width:42px; height:42px; border-radius:11px; flex:none; font-size:22px; }
.template-card:hover, .template-card:focus-visible { border-color:var(--ink); color:var(--ink); }
.template-card strong { font-size:1rem; font-weight:600; }
small, .hint, time { color:#596c84; font-size:.8125rem; }
small { display:block; margin-top:2px; }
.hint { margin:.8rem 0 1.8rem; }
.arrow { margin-left:auto; color:#8495ab; flex:none; }
h2 { font-size:1.1rem; margin:0 0 .75rem; }
.empty, ul { list-style:none; border:1px solid #dee6f0; border-radius:12px; padding:0; margin:0; overflow:hidden; }
.empty { padding:2rem 1rem; color:#596c84; text-align:center; }
li + li { border-top:1px solid #e7edf5; }
.report-row { display:grid; align-items:center; gap:.8rem; grid-template-columns:auto minmax(0,1fr) auto auto auto; padding:1rem; color:inherit; }
.report-row:hover, .report-row:focus-visible { background:#f7faff; color:#155bc3; }
.file { color:#5480b4; font-size:1.2rem; }
.title { font-weight:550; overflow-wrap:anywhere; }
.state { color:#496281; background:#f0f4fa; padding:.15rem .5rem; border-radius:6px; font-size:.75rem; }
.submitted { color:#08695c; background:#e1f7f0; }
time { font-variant-numeric:tabular-nums; }
@media(max-width:760px) {
  .templates { grid-template-columns:minmax(0,1fr); gap:8px; }
  .template-card, .report-row { padding:.75rem; }
  .template-card { gap:.65rem; }
  .mark { width:36px; height:36px; font-size:20px; }
  .report-row { grid-template-columns:minmax(0,1fr) auto; gap:.3rem; }
  time { grid-column:1/-1; }
  .file, .report-row .arrow { display:none; }
  .hint { margin-bottom:1.25rem; }
}
</style>
