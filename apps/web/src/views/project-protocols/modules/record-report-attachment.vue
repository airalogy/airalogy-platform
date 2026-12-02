<script setup lang="ts">
import type { ReadonlyRecordAsset } from "@airalogy/aimd-renderer/vue"
import { getReferenceAssets } from "@/service/api/project-protocols"
import { useAuthStore } from "@/store/modules/auth"
import { resourceFailure } from "@/utils/resource-access"
import { $t } from "@airalogy/shared/locales"
import { ref, shallowRef, watch } from "vue"

const props = defineProps<{ uuid: string, reference: string }>()
const auth = useAuthStore()
const asset = shallowRef<ReadonlyRecordAsset>()
const failure = ref<"unavailable" | "temporary">()
const attempt = ref(0)

watch([() => props.uuid, () => auth.token, attempt], async ([uuid], _, onCleanup) => {
  let current = true
  onCleanup(() => {
    current = false
  })
  asset.value = undefined
  failure.value = undefined
  try {
    const { data, error } = await getReferenceAssets(uuid, false)
    if (!current)
      return
    if (error)
      throw error
    if (!data?.url || data.id !== uuid) {
      failure.value = "unavailable"
      return
    }
    const url = new URL(data.url, location.origin)
    if (!["http:", "https:"].includes(url.protocol)) {
      failure.value = "unavailable"
      return
    }
    asset.value = { url: url.href, filename: data.filename, mimeType: data.content_type }
  }
  catch (error) {
    if (current)
      failure.value = resourceFailure(error)
  }
}, { immediate: true })
</script>

<template>
  <span class="record-attachment" @error.capture="failure = 'temporary'">
    <span v-if="failure" class="record-attachment__status" role="status" :title="reference">
      {{ $t(failure === "unavailable" ? "sharing.fileUnavailable" : "sharing.fileFailed") }}
      <button type="button" @click="attempt++">{{ $t("resourceAccess.retry") }}</button>
    </span>
    <slot v-else-if="asset" :asset="asset" />
    <span v-else role="status">{{ $t("sharing.fileLoading") }}</span>
  </span>
</template>

<style scoped>
.record-attachment { display: inline-block; max-width: 100%; vertical-align: middle; }
.record-attachment__status { font-size: .875rem; color: #475569; }
button { margin-inline-start: .35em; color: #235d97; text-decoration: underline; }
</style>
