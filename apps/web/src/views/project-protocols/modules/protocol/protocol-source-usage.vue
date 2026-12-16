<script setup lang="ts">
import type { SourceUsage } from "@/service/api/protocol-releases"
import { getSourceUsage } from "@/service/api/protocol-releases"
import { formatBytes } from "@airalogy/shared/utils"
import { ref, watch } from "vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ id: string }>()
const { t } = useI18n()
const usage = ref<SourceUsage>()
const failed = ref(false)
const refresh = ref(0)
const limit = ref(10)

watch(refresh, async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  failed.value = false
  try {
    const { data, error } = await getSourceUsage(props.id, controller.signal)
    if (controller.signal.aborted)
      return
    if (!data || error)
      throw new Error("Could not load Protocol file usage")
    usage.value = data
  }
  catch {
    if (!controller.signal.aborted)
      failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <section class="usage" data-testid="protocol-storage">
    <template v-if="usage">
      <template v-if="usage.versions">
        <div class="overview">
          <p>{{ t("protocolReleases.usage", { releases: usage.versions, files: usage.files.length }) }}</p>
          <strong>{{ formatBytes(usage.unique_bytes) }}</strong>
          <span v-if="usage.logical_bytes > usage.unique_bytes">{{ t("protocolReleases.reused", { size: formatBytes(usage.logical_bytes - usage.unique_bytes) }) }}</span>
        </div>
      </template>
      <p v-if="usage.versions" class="note">{{ t("protocolReleases.usageHint") }}</p>
      <details v-for="file in usage.files.slice(0, limit)" :key="file.sha256">
        <summary>
          <strong>{{ file.uses[0].path }}</strong>
          <span>{{ formatBytes(file.size) }} · {{ file.uses.length > 1 ? t("protocolReleases.uses", { count: file.uses.length }) : `v${file.uses[0].version}` }}</span>
        </summary>
        <ul v-if="file.uses.length > 1">
          <li v-for="use in file.uses" :key="`${use.version}/${use.path}`">v{{ use.version }} · {{ use.path }}</li>
        </ul>
        <details class="checksum">
          <summary>{{ t("protocolReleases.checksum") }}</summary>
          <code>{{ file.sha256 }}</code>
        </details>
      </details>
      <n-button v-if="usage.files.length > limit" text type="primary" class="mt-3" @click="limit += 10">{{ t("protocolReleases.more") }}</n-button>
    </template>
    <div v-else-if="failed" role="alert">
      {{ t("protocolReleases.loadFailed") }}
      <n-button text type="primary" @click="refresh++">{{ t("protocolReleases.retry") }}</n-button>
    </div>
    <n-skeleton v-else text :repeat="3" />
  </section>
</template>

<style scoped>
.usage { overflow-wrap: anywhere; max-height: 70dvh; overflow-y: auto; font-size: 13px; color: #1d304c; }
.overview { padding: 12px 14px; border-radius: 8px; background: #f5f8fc; }
.overview p { margin: 0; color: #536881; }
.overview strong { font-weight: 600; font-size: 22px; margin-right: 10px; }
.overview span { color: #08755f; }
p, ul { margin: 5px 0; }
.note, .checksum { color: #536881; font-size: 12px; border: 0; padding: 4px 0; }
details { border-top: 1px solid #dce5ef; padding: 9px 0; }
summary { cursor: pointer; }
summary strong { font-weight: 500; }
summary span { margin-left: 10px; color: #52657b; display: inline-block; }
code { display: block; margin-top: 6px; }
</style>
