<script setup lang="ts">
import { localDocumentDate } from "@/utils/documentBrowse"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  start: Date
  end: Date
  days: { date: string, count: number }[]
  selected?: string
  busy?: boolean
}>()
const emit = defineEmits<{ select: [day: string] }>()
const { t, locale } = useI18n()
const scrollArea = ref<HTMLElement>()

const cells = computed(() => {
  const counts = new Map(props.days.map(d => [d.date, d.count]))
  const start = new Date(props.start)
  start.setDate(start.getDate() - ((start.getDay() + 6) % 7))
  const result: { date: string, count: number, disabled: boolean }[] = []
  for (const day = new Date(start); day <= props.end; day.setDate(day.getDate() + 1)) {
    const key = localDocumentDate(day)
    result.push({ date: key, count: counts.get(key) || 0, disabled: day < props.start })
  }
  return result
})
const monthLabels = computed(() => {
  let previous = ""
  return cells.value.flatMap((cell, index) => {
    if (cell.disabled)
      return []
    const month = cell.date.slice(0, 7)
    if (month === previous)
      return []
    previous = month
    return [{ column: Math.floor(index / 7) + 1, label: new Intl.DateTimeFormat(locale.value, { month: "short" }).format(new Date(`${cell.date}T12:00:00`)) }]
  })
})
const weekdays = computed(() => [0, 2, 4].map(day => ({
  row: day + 1,
  label: new Intl.DateTimeFormat(locale.value, { weekday: "short" }).format(new Date(2026, 0, 5 + day)),
})))
function showActiveDate() {
  const area = scrollArea.value
  const target = props.selected || localDocumentDate(props.end)
  const cell = area?.querySelector<HTMLElement>(`[data-date="${target}"]`)
  if (!area || !cell)
    return
  const frame = area.getBoundingClientRect()
  const day = cell.getBoundingClientRect()
  if (day.right > frame.right)
    area.scrollLeft += day.right - frame.right + 3
  else if (day.left < frame.left)
    area.scrollLeft += day.left - frame.left - 3
}
onMounted(showActiveDate)
watch([() => props.selected, () => props.end], showActiveDate, { flush: "post" })

function color(count: number) {
  return count === 0
    ? "#edf0f3"
    : count < 3
      ? "#9be9a8"
      : count < 6
        ? "#40c463"
        : count < 10
          ? "#30a14e"
          : "#216e39"
}
</script>

<template>
  <div class="activity-calendar-frame">
    <div ref="scrollArea" class="activity-calendar-scroll" :aria-label="t('page.researchActivity.calendar')">
      <div class="activity-months" :style="{ gridTemplateColumns: `repeat(${Math.ceil(cells.length / 7)}, 13px)` }" aria-hidden="true">
        <span v-for="month in monthLabels" :key="month.column" :style="{ gridColumn: month.column }">{{ month.label }}</span>
      </div>
      <div class="flex gap-2">
        <div class="activity-weekdays" aria-hidden="true">
          <span v-for="day in weekdays" :key="day.row" :style="{ gridRow: day.row }">{{ day.label }}</span>
        </div>
        <div class="activity-calendar" data-testid="activity-heatmap">
          <button
            v-for="cell in cells"
            :key="cell.date"
            type="button"
            class="activity-day"
            :class="{ selected: selected === cell.date }"
            :style="{
              background: color(cell.count),
              visibility: cell.disabled ? 'hidden' : 'visible',
            }"
            :disabled="cell.disabled || busy"
            :title="`${cell.date} · ${cell.count} ${t('page.researchActivity.events')}`"
            :aria-label="`${cell.date}: ${cell.count} ${t('page.researchActivity.events')}`"
            :aria-pressed="selected === cell.date"
            :data-date="cell.date"
            :data-count="cell.count"
            @click="emit('select', cell.date)"
          />
        </div>
      </div>
    </div>
    <div class="mt-2 flex items-center justify-end gap-1 text-xs text-gray-500">
      <span>{{ t("page.researchActivity.less") }}</span><i
        v-for="count in [0, 1, 3, 6, 10]"
        :key="count"
        class="h-3 w-3 rounded-sm"
        :style="{ background: color(count) }"
      /><span>{{ t("page.researchActivity.more") }}</span>
    </div>
  </div>
</template>

<style scoped>
.activity-calendar-scroll {
  overflow-x: auto;
  padding: 5px 3px;
}
.activity-calendar-frame { width: max-content; max-width: 100%; }
.activity-months { display: grid; gap: 4px; margin: 0 0 6px 38px; font-size: 11px; color: #64748b; }
.activity-months span { white-space: nowrap; }
.activity-weekdays { flex: 0 0 30px; white-space: nowrap; display: grid; grid-template-rows: repeat(7, 13px); gap: 4px; width: 30px; font-size: 10px; line-height: 13px; color: #64748b; }
.activity-calendar {
  display: grid;
  grid-template-rows: repeat(7, 13px);
  grid-auto-flow: column;
  grid-auto-columns: 13px;
  gap: 4px;
  width: max-content;
}
.activity-day {
  width: 13px;
  height: 13px;
  padding: 0;
  border: 1px solid #172b4d0d;
  border-radius: 3px;
  cursor: pointer;
}
.activity-day.selected,
.activity-day:focus-visible {
  outline: 2px solid #1677ff;
  outline-offset: 1px;
}
</style>
