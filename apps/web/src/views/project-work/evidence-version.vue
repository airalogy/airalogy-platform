<script setup lang="ts">
import type { WorkEvidence } from "@/service/api/project-work"
import { workDocumentSnapshot, workProtocolSnapshot } from "@/service/api/project-work"
import SnapshotPreview from "@/views/research-documents/snapshot-preview.vue"
import { useI18n } from "vue-i18n"

defineOptions({ inheritAttrs: false })
const props = defineProps<{ projectId: string, item: WorkEvidence }>()
const { t } = useI18n()
const snapshot = ref<Record<string, unknown>>()
const loading = ref(false)
const failed = ref(false)
const title = computed(() => snapshot.value?.kind === "meeting"
  ? t("page.projectWork.linkedMeeting", { version: props.item.version })
  : t("page.projectWork.exactSnapshot"))

async function open() {
  const { kind, id, version } = props.item
  if (!id || !version || loading.value)
    return
  loading.value = true
  failed.value = false
  try {
    const fetchSnapshot = kind === "protocol" ? workProtocolSnapshot : workDocumentSnapshot
    snapshot.value = (await fetchSnapshot(props.projectId, id, version)).snapshot
  }
  catch {
    failed.value = true
  }
  finally {
    loading.value = false
  }
}
</script>

<template>
  <button v-bind="$attrs" type="button" :disabled="loading" aria-haspopup="dialog" @click="open">
    {{ item.label || item.id }} · v{{ item.version }}
  </button>
  <span v-if="failed" class="text-sm text-red-600" role="alert">{{ t("page.projectWork.sourceUnavailable") }}</span>
  <n-modal
    :show="Boolean(snapshot)"
    preset="card"
    class="aira-dialog max-w-3xl"
    :title="title"
    :aria-label="title"
    @update:show="snapshot = undefined"
  >
    <snapshot-preview :snapshot="snapshot" />
    <p v-if="snapshot?.kind === 'meeting' && !String(snapshot.body ?? '').trim()" class="mt-3 text-sm text-gray-500">
      {{ t("page.meetings.emptyMinutes") }}
    </p>
  </n-modal>
</template>
