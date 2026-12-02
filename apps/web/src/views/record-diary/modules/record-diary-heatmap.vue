<template>
  <section class="record-diary-heatmap">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 class="m-0 text-base font-semibold">
          {{ $t("page.recordDiary.heatmapTitle") }}
        </h3>
        <p class="m-0 mt-1 text-sm text-gray-500">
          {{ $t("page.recordDiary.heatmapHint") }}
        </p>
      </div>
      <n-spin
        v-if="loading"
        size="small"
        data-testid="record-diary-heatmap-loading"
      />
    </div>
    <span class="text-sm">{{ heatmapStart.getFullYear() }}</span>
    <n-alert v-if="failed" type="error" role="alert">
      {{ $t("page.researchActivity.failed") }}
      <n-button size="small" @click="loadSummary">{{ $t("page.researchActivity.retry") }}</n-button>
    </n-alert>
    <activity-heatmap v-else :start="heatmapStart" :end="heatmapEnd" :days="summary" :selected="selectedDate" :busy="loading" @select="emit('update:selectedDate', $event)" />
  </section>
</template>

<script setup lang="ts">
import type { RecordDiarySubmitter, RecordDiarySummaryItem } from "@/service/api/users"
import {
  fetchAccessibleRecordDiarySummary,
  fetchUserRecordDiarySummary,
} from "@/service/api/users"
import { localDocumentDate } from "@/utils/documentBrowse"
import ActivityHeatmap from "@/views/research-activity/activity-heatmap.vue"
import { $t } from "@airalogy/shared/locales"

interface Props {
  targetUserId?: string | number
  profileScope?: boolean
  labUid?: string
  projectUid?: string
  submitter?: RecordDiarySubmitter
  selectedDate?: string
}

defineOptions({ name: "RecordDiaryHeatmap" })

const props = withDefaults(defineProps<Props>(), {
  targetUserId: "",
  profileScope: false,
  labUid: undefined,
  projectUid: undefined,
  submitter: "all",
  selectedDate: undefined,
})

const emit = defineEmits<{
  "update:selectedDate": [value?: string]
}>()

const loading = ref(false)
const failed = ref(false)
const summary = shallowRef<RecordDiarySummaryItem[]>([])
let requestSerial = 0

const today = computed(() => new Date())
const heatmapStart = computed(() => new Date(today.value.getFullYear(), 0, 1))
const heatmapEnd = computed(() => today.value)

const queryKey = computed(() => [
  props.profileScope ? "profile" : "accessible",
  props.targetUserId || "anonymous",
  props.labUid || "all-labs",
  props.projectUid || "all-projects",
  props.submitter,
].join(":"))

async function loadSummary() {
  const serial = ++requestSerial
  failed.value = false
  summary.value = []
  if (props.profileScope && !props.targetUserId) {
    loading.value = false
    return
  }

  loading.value = true
  try {
    const payload = {
      labUid: props.labUid,
      projectUid: props.projectUid,
      dateFrom: localDocumentDate(heatmapStart.value),
      dateTo: localDocumentDate(heatmapEnd.value),
      submitter: props.submitter,
    }
    const data = props.profileScope
      ? await fetchUserRecordDiarySummary(props.targetUserId, payload, `record-diary-heatmap:${serial}`)
      : await fetchAccessibleRecordDiarySummary(payload, `record-diary-heatmap:${serial}`)

    if (serial !== requestSerial) {
      return
    }

    failed.value = !data
    summary.value = data?.summary || []
  }
  catch {
    if (serial === requestSerial)
      failed.value = true
  }
  finally {
    if (serial === requestSerial) {
      loading.value = false
    }
  }
}

watch(queryKey, () => {
  void loadSummary()
}, { immediate: true })

onBeforeUnmount(() => requestSerial++)
</script>

<style scoped lang="sass">
.record-diary-heatmap
  min-width: 0
  max-width: 100%
  border: 1px solid #E5E7EB
  border-radius: 8px
  background: #FFFFFF
  padding: 16px
</style>
