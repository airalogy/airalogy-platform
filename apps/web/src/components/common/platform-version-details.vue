<template>
  <div class="version-details" data-testid="platform-version-details">
    <dl class="aira-type-body">
      <div>
        <dt>{{ $t("page.about.systemInfo.productVersion") }}</dt>
        <dd>
          <strong>{{ versionLabel }}</strong>
          <span v-if="buildLabel && !error" class="aira-type-meta"> · {{ buildLabel }}</span>
        </dd>
      </div>
      <template v-if="systemInfo && !error">
        <div v-if="systemInfo.commit && systemInfo.commit !== 'unknown'">
          <dt>{{ $t("page.about.systemInfo.sourceRevision") }}</dt>
          <dd class="version-revision">
            {{ systemInfo.commit }}
          </dd>
        </div>
        <div v-if="systemInfo.build_time">
          <dt>{{ $t("page.about.systemInfo.buildTime") }}</dt>
          <dd>{{ systemInfo.build_time }}</dd>
        </div>
      </template>
    </dl>
    <n-button v-if="systemInfo && !error" secondary block type="primary" @click="copyVersion">
      <template #icon>
        <copy-icon aria-hidden="true" />
      </template>
      {{ $t("page.about.systemInfo.copyDiagnostics") }}
    </n-button>
  </div>
</template>

<script setup lang="ts">
import { useSystemVersion } from "@/composables/useSystemVersion"
import { $t } from "@/locales"
import { useClosableMessage } from "@airalogy/composables"
import { copyToClip } from "@airalogy/shared/utils"
import CopyIcon from "~icons/tabler/copy"

const emit = defineEmits<{ copied: [] }>()
const { systemInfo, error, versionLabel, buildLabel } = useSystemVersion()
const message = useClosableMessage()

async function copyVersion() {
  if (!systemInfo.value)
    return
  try {
    await copyToClip(JSON.stringify({ ...systemInfo.value, local_development: import.meta.env.DEV }, null, 2))
    emit("copied")
    message.success($t("page.about.systemInfo.copied"))
  }
  catch {
    message.error($t("common.footer.copyVersionFailed"))
  }
}
</script>

<style scoped>
.version-details { display: grid; gap: 14px; min-width: 0; container-type: inline-size; }
dl { display: grid; margin: 0; gap: 10px; }
dl > div { display: grid; grid-template-columns: 7.5em minmax(0, 1fr); gap: 8px; }
dt, span { color: #536782; }
dd { margin: 0; color: #203753; overflow-wrap: anywhere; }
.version-revision { font: 0.8125rem/1.5 ui-monospace, monospace; }
@container (max-width: 318px) {
  dl > div { grid-template-columns: minmax(0, 1fr); gap: 2px; }
}
@media (max-width: 800px) {
  .version-details :deep(.n-button) { min-height: 44px; }
}
</style>
