<script setup lang="ts">
import type { ReviewSource, ReviewWindow } from "@/service/api/activity-review"
import type { ActivityTurn, Tools } from "./tools"
import { reviewApi } from "@/service/api/activity-review"
import { createResearchDocument } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import { createResearchDocumentId } from "@/utils/research-document-id"
import ReviewSourceList from "@/views/home/components/review-source-list.vue"
import { calendarGrid, shiftDay } from "./activity-window"

const props = defineProps<{ turn: ActivityTurn, tools: Tools }>()
const { zh } = props.tools
const auth = useAuthStore()
const context = shallowRef<Awaited<ReturnType<typeof reviewApi.scope>>>()
const points = shallowRef<Awaited<ReturnType<typeof reviewApi.heatmap>>>([])
const filter = computed(() => props.turn.window)
const days = computed(() => calendarGrid(filter.value, points.value))
const metrics = computed(() => {
  const counts = props.turn.report?.counts
  if (!counts)
    return []
  return [
    { label: zh("事项动态", "Work updates"), count: counts.work || 0 },
    { label: zh("会议活动", "Meeting activity"), count: (counts.meeting || 0) + (counts.organization_meeting || 0) },
    { label: zh("实验记录", "Records"), count: counts.record || 0 },
  ]
})
const total = computed(() => props.turn.report?.total ?? days.value.reduce((n, day) => n + day.count, 0))
const failure = ref(false)
const expanded = ref(false)
const day = ref("")
const details = ref<ReviewSource[]>([])
const loading = ref(false)
const detailError = ref(false)
const more = ref(false)
const saved = ref("")
const saving = ref(false)
const copied = ref(false)
const actionError = ref("")
const creationId = createResearchDocumentId()
const period = computed(() => `${filter.value.date_from} – ${filter.value.date_to}`)
const headline = computed(() => props.turn.period_only ? zh("工作周报", "Weekly report") : props.tools.label(props.turn.kind))
const summary = computed(() => [`${headline.value} · ${period.value}`, ...props.turn.report?.findings.map(f =>
  `${f.text}\n${zh("来源", "Sources")} · ${f.sources.map(s => `${s.day} ${s.title}`).join(" / ")}`) || []].join("\n\n"))
const memberLabel = computed(() => filter.value.members?.map((id) => {
  if (id === String(auth.userInfo.id))
    return zh("我的活动", "My activity")
  const item = context.value?.members.find(m => m.id === id)
  return item?.name || item?.username
}).join(", ") || zh("团队活动", "Team activity"))
const projectLabel = computed(() => context.value?.projects.find(p => p.id === filter.value.project_id)?.name)
const controller = new AbortController()
let detailRequest: AbortController | undefined
onScopeDispose(() => {
  controller.abort()
  detailRequest?.abort()
})
async function load() {
  failure.value = false
  const { signal } = controller
  try {
    const { lab_id, project_id } = filter.value
    const scope = await reviewApi.scope({ lab_id, project_id }, signal)
    if (props.turn.kind === "activity-heatmap")
      points.value = await reviewApi.heatmap(filter.value, signal)
    context.value = scope
  }
  catch { failure.value = true }
}
onMounted(load)

async function showDetails(date = "", append = false) {
  detailRequest?.abort()
  if (!append && expanded.value && date === day.value) {
    expanded.value = loading.value = false
    return
  }
  detailRequest = new AbortController()
  const { signal } = detailRequest
  if (!append)
    details.value = []
  day.value = date
  expanded.value = loading.value = true
  detailError.value = false
  try {
    const result = await reviewApi.detail(date ? { ...filter.value, date_from: date, date_to: date } : filter.value, details.value.length, signal)
    if (!signal.aborted) {
      details.value.push(...result.items)
      more.value = result.has_more
    }
  }
  catch {
    if (!signal.aborted)
      detailError.value = true
  }
  finally {
    if (!signal.aborted)
      loading.value = false
  }
}
function update(change: Partial<ReviewWindow>) {
  return props.tools.start("activity-heatmap", "", { ...filter.value, ...change })
}
function range(event: Event) {
  const count = Number((event.target as HTMLSelectElement).value)
  if (count > 0)
    update({ date_from: shiftDay(filter.value.date_to, 1 - count) })
}
function member(event: Event) {
  const id = (event.target as HTMLSelectElement).value
  update({ members: id ? [id] : null })
}
async function copy() {
  try {
    await navigator.clipboard.writeText(summary.value)
    copied.value = true
    setTimeout(() => copied.value = false, 2000)
  }
  catch { actionError.value = zh("无法复制，请手动选择文字。", "Select the text to copy manually.") }
}
async function save() {
  if (saving.value || saved.value)
    return
  saving.value = true
  actionError.value = ""
  try {
    const doc = await createResearchDocument({ id: creationId, scope_type: "personal", kind: "document", title: `${headline.value} · ${period.value}`, body_format: "aimd", body: summary.value })
    saved.value = doc.id
  }
  catch { actionError.value = zh("保存失败，请重试。", "Could not save. Try again.") }
  finally { saving.value = false }
}
</script>

<template>
  <section class="tool-card" :data-testid="`aira-card-${turn.kind}`">
    <h4>
      <icon-tabler-calendar-stats v-if="turn.report" /><icon-tabler-grid-dots v-else />
      {{ headline }} <small>{{ period }}</small>
    </h4>
    <p v-if="failure" role="alert">
      {{ zh("活动暂不可用。", "Activity unavailable.") }}
      <button type="button" @click="load">
        {{ zh("重试", "Retry") }}
      </button>
    </p>
    <p v-else-if="!context" role="status">
      {{ zh("正在读取活动记录…", "Loading activity…") }}
    </p>
    <template v-else>
      <p v-if="projectLabel">
        {{ projectLabel }}
      </p>
      <div v-if="!turn.report" class="filters">
        <select :value="filter.members?.join(',') || ''" :aria-label="zh('成员', 'Member')" :disabled="tools.busy || !context.can_review_team" @change="member">
          <option v-if="context.can_review_team" value="">
            {{ zh("团队活动", "Team activity") }}
          </option>
          <option v-if="filter.members && filter.members.length > 1" :value="filter.members.join(',')">
            {{ memberLabel }}
          </option>
          <option v-for="m in context.members" :key="m.id" :value="m.id">
            {{ m.id === String(auth.userInfo.id) ? zh("我的活动", "My activity") : m.name ? `${m.name} · @${m.username}` : m.username }}
          </option>
        </select>
        <select :value="days.length" :aria-label="zh('时间范围', 'Period')" :disabled="tools.busy" @change="range">
          <option v-if="![7, 28, 84].includes(days.length)" :value="days.length">
            {{ days.length }} {{ zh("天", "days") }}
          </option>
          <option v-for="n in [1, 4, 12]" :key="n" :value="n * 7">
            {{ n }} {{ zh("周", n === 1 ? "week" : "weeks") }}
          </option>
        </select>
      </div>
      <div class="counts">
        <span v-if="turn.report">{{ memberLabel }}</span>
        <strong>{{ total }} {{ zh("条活动", "activities") }}</strong>
        <span v-if="!turn.report">{{ days.filter(d => d.count).length }} {{ zh("个活跃日", "active days") }}</span>
      </div>
      <div v-if="metrics.length" class="metrics">
        <div v-for="m in metrics" :key="m.label">
          <strong>{{ m.count }}</strong><small>{{ m.label }}</small>
        </div>
      </div>
      <div v-if="!turn.report" class="days" data-testid="aira-days">
        <span v-for="d in zh('一 二 三 四 五 六 日', 'Mo Tu We Th Fr Sa Su').split(' ')" :key="d">{{ d }}</span>
        <button
          v-for="d in days" :key="d.day" type="button" :style="{ gridColumn: d.weekday }" :data-level="d.level"
          :aria-pressed="expanded && day === d.day" :title="`${d.day} · ${d.count}`"
          :aria-label="`${d.day} · ${d.count}${zh(' 条活动', ' activities')}`" @click="showDetails(d.day)"
        >
          {{ Number(d.day.slice(-2)) }}
        </button>
      </div>
      <div v-else>
        <p v-if="!total">
          {{ zh("这段时间没有可见活动。", "No visible activity in this period.") }}
        </p>
        <div v-for="(finding, i) in turn.report.findings" :key="i" class="finding">
          {{ finding.text }}
          <details>
            <summary>{{ zh("来源", "Sources") }} · {{ finding.sources.length }}</summary>
            <review-source-list :sources="finding.sources" show-date show-member />
          </details>
        </div>
      </div>
      <div class="tool-actions">
        <button type="button" @click="showDetails()">
          {{ expanded && !day ? zh("收起明细", "Hide details") : zh("查看活动明细", "View activities") }}
        </button>
        <router-link v-if="!turn.report" :to="tools.fullCalendar(filter)">
          {{ zh("完整热力图", "Full calendar") }} →
        </router-link>
      </div>
      <div v-if="expanded" class="details">
        <strong v-if="day">{{ day }}</strong>
        <review-source-list v-if="details.length" :sources="details" show-member :show-date="!day" />
        <p v-if="loading" role="status">
          {{ zh("加载中…", "Loading…") }}
        </p>
        <button v-else-if="more || detailError" @click="showDetails(day, true)">
          {{ detailError ? zh("重试", "Retry") : zh("查看更多", "Load more") }}
        </button>
        <p v-else-if="!details.length">
          {{ zh("没有活动记录。", "No activities.") }}
        </p>
      </div>
      <div v-if="turn.report?.findings.length" class="tool-actions">
        <button type="button" :aria-label="zh('复制', 'Copy')" :title="zh('复制', 'Copy')" @click="copy">
          <icon-tabler-check v-if="copied" /><icon-tabler-copy v-else />
        </button>
        <button v-if="!turn.period_only" type="button" :disabled="tools.busy" @click="tools.start('activity-review', zh('根据本期记录整理为面向团队的工作周报', 'Write a weekly report for the team using this period only'), filter, true)">
          {{ zh("整理为周报", "Weekly report") }}
        </button>
        <router-link v-if="saved" :to="{ name: 'research-documents', query: { read: saved, standalone: '1' } }">
          {{ zh("打开个人文档", "Open personal document") }} →
        </router-link>
        <button v-else type="button" :disabled="saving" @click="save">
          {{ zh("保存为个人文档", "Save personal document") }}
        </button>
      </div>
      <p v-if="actionError" role="alert">
        {{ actionError }}
      </p>
    </template>
  </section>
</template>

<style scoped>
.metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px }
.metrics div { display: grid; align-content: start; background: #f1f6fc; color: #224877; border-radius: 8px; padding: 7px 9px }
.metrics strong { font-size: 18px; font-variant-numeric: tabular-nums }
.counts, .filters { display: flex; gap: 8px; align-items: center; flex-wrap: wrap }
.counts { font-size: 12px; color: #556b87 }
.counts strong { color: #194571 }
.filters { display: grid; grid-template-columns: minmax(0, 1fr) minmax(76px, auto) }
.filters select { min-width: 0; color: inherit; background: transparent; border: 1px solid #d9e2f1; border-radius: 8px; padding: 6px }
.days { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); text-align: center; font-size: 12px; gap: 4px; color: #596f8a }
.days button { height: 32px; background: #eef3f9; border-radius: 6px; color: #395776; padding: 0 }
.days button[data-level="1"] { background: #cfe4ff }
.days button[data-level="2"] { background: #8dbfff; color: #102f53 }
.days button[data-level="3"] { background: #2f72ce; color: white }
.days button[data-level="4"] { background: #184caa; color: white }
.days button[aria-pressed="true"], .days button:hover { outline: 2px solid #185cc8; outline-offset: 1px }
.finding { margin-block: 10px; white-space: pre-line }
.finding summary { font-size: 12px; color: #4b6690 }
.details { border-top: 1px solid #dedfec; padding-top: 10px }
</style>
