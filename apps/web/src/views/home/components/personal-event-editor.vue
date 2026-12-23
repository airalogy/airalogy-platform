<script setup lang="ts">
import { deletePersonalEvent, type PersonalEvent, savePersonalEvent } from "@/service/api/my-work"
import dayjs from "dayjs"
import { useI18n } from "vue-i18n"

const props = defineProps<{ date: string, event?: PersonalEvent, allDay?: boolean }>()
const emit = defineEmits<{ close: [], saved: [day?: string] }>()
const { t } = useI18n()
const datePattern = "YYYY-MM-DD"
const localPattern = "YYYY-MM-DDTHH:mm"
const original = props.event
const allDay = ref(original?.all_day ?? Boolean(props.allDay))
const start = ref(original?.all_day ? original.starts_at.slice(0, 10) : dayjs(original?.starts_at ?? props.date).format(allDay.value ? datePattern : localPattern))
const end = ref(original?.all_day
  ? dayjs(original.ends_at.slice(0, 10)).subtract(1, "day").format(datePattern)
  : allDay.value ? start.value : (original ? dayjs(original.ends_at) : dayjs(start.value).add(1, "hour")).format(localPattern))
const title = ref(original?.title ?? "")
const note = ref(original?.note ?? "")
const busy = ref(false)
const error = ref("")
const valid = computed(() => start.value && end.value && (allDay.value ? end.value >= start.value : end.value > start.value))
function changeAllDay(value: boolean) {
  const base = dayjs(start.value || props.date)
  start.value = base.format(datePattern) + (value ? "" : "T09:00")
  const last = dayjs(end.value || start.value)
  end.value = (value && last.format("HH:mm") === "00:00" && last.isAfter(base, "day")
    ? last.subtract(1, "day")
    : last).format(datePattern) + (value ? "" : "T10:00")
  allDay.value = value
}
async function submit(remove = false) {
  if (busy.value || (!remove && (!title.value.trim() || !valid.value)))
    return
  error.value = ""
  busy.value = true
  try {
    if (remove && original) {
      await deletePersonalEvent(original)
      emit("saved")
      return
    }
    if (!allDay.value && [start.value, end.value].some(text => dayjs(text).format(localPattern) !== text)) {
      error.value = t("workCalendar.invalid")
      return
    }
    await savePersonalEvent({
      title: title.value.trim(),
      note: note.value,
      all_day: allDay.value,
      starts_at: allDay.value ? `${start.value}T00:00:00Z` : new Date(start.value).toISOString(),
      ends_at: allDay.value ? `${dayjs(end.value).add(1, "day").format(datePattern)}T00:00:00Z` : new Date(end.value).toISOString(),
    }, original)
    emit("saved", start.value.slice(0, 10))
  }
  catch (e) {
    const status = (e as { response?: { status: number } }).response?.status
    error.value = t(status === 409 || status === 404 ? "workCalendar.conflict" : "workCalendar.failed")
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <n-modal :show="true" preset="card" class="event-editor" :title="t(original ? 'workCalendar.edit' : 'workCalendar.create')" :mask-closable="false" :closable="!busy" :close-on-esc="!busy" @update:show="emit('close')">
    <form class="event-form" data-testid="personal-form" @submit.prevent="submit()">
      <label>{{ t('workCalendar.title') }}<n-input v-model:value="title" autofocus maxlength="255" /></label>
      <n-checkbox :checked="allDay" @update:checked="changeAllDay">
        {{ t("workCalendar.allDay") }}
      </n-checkbox>
      <div :key="String(allDay)" class="dates">
        <label>{{ t("workCalendar.start") }}<input v-model="start" :type="allDay ? 'date' : 'datetime-local'" required></label>
        <label>{{ t("workCalendar.end") }}<input v-model="end" :type="allDay ? 'date' : 'datetime-local'" required></label>
      </div>
      <label>{{ t('workCalendar.note') }}<n-input v-model:value="note" type="textarea" :rows="3" maxlength="4000" /></label>
      <p v-if="!valid || error" role="alert">
        {{ error || t("workCalendar.invalid") }}
      </p>
      <small>{{ t("workCalendar.private") }}</small>
      <div class="buttons">
        <n-popconfirm v-if="original" @positive-click="submit(true)">
          <template #trigger>
            <n-button text type="error" :disabled="busy">
              {{ t("common.delete") }}
            </n-button>
          </template>
          {{ t("workCalendar.confirm") }}
        </n-popconfirm>
        <n-button class="ml-auto" :disabled="busy" @click="emit('close')">
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" attr-type="submit" :loading="busy" :disabled="!valid || !title.trim()">
          {{ t("common.save") }}
        </n-button>
      </div>
    </form>
  </n-modal>
</template>

<style scoped>
:global(.event-editor.n-card) { width:min(34rem,calc(100vw - 1.5rem)); max-height:92dvh; overflow:auto; }
.event-form, label { display:grid; min-width:0; gap:.4rem; }
.event-form { gap:1rem; }
.dates { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(13rem,100%),1fr)); gap:.65rem; }
input { min-width:0; width:100%; height:2.5rem; padding:.4rem; border:1px solid #ccd8e6; border-radius:.5rem; background:white; }
small { color:var(--aira-text-secondary); }
[role=alert] { color:#bf3838; }
.buttons { display:flex; gap:.65rem; align-items:center; }
</style>
