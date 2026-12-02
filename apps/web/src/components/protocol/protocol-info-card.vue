<template>
  <n-card size="small" class="protocol-info-card">
    <!-- Basic Information Section -->
    <h3 class="mb-3 text-base font-medium">
      {{ title }}
    </h3>
    <n-grid :cols="4" :x-gap="8" :y-gap="8">
      <n-grid-item :span="1">
        <div class="text-gray-600">
          {{ $t("page.protocol.protocolName") }}
        </div>
      </n-grid-item>
      <n-grid-item :span="3">
        <div class="text-right">
          {{ protocolInfo.name }}
        </div>
      </n-grid-item>

      <n-grid-item :span="1">
        <div class="text-gray-600">
          {{ $t("sharing.protocolLink") }}
        </div>
      </n-grid-item>
      <n-grid-item :span="3">
        <div v-if="protocolUrl" class="identifier-row">
          <a :href="protocolUrl" class="text-primary">{{ protocolUrl }}</a>
          <n-button text :aria-label="$t('sharing.copy')" :title="$t('sharing.copy')" @click.stop="copyValue(protocolUrl, 'link')">
            <n-icon :component="copied === 'link' ? IconTablerCheck : IconIonCopyOutline" />
          </n-button>
        </div>
        <p class="text-right text-xs text-gray-500">{{ $t("sharing.protocolLinkAudience") }}</p>
      </n-grid-item>
      <n-grid-item :span="1">
        <div class="text-gray-600">Airalogy ID</div>
      </n-grid-item>
      <n-grid-item :span="3">
        <div v-if="airalogyId" class="identifier-row">
          <span class="font-mono">{{ airalogyId }}</span>
          <n-button text :aria-label="$t('sharing.copyId')" :title="$t('sharing.copyId')" @click.stop="copyValue(airalogyId, 'id')">
            <n-icon :component="copied === 'id' ? IconTablerCheck : IconIonCopyOutline" />
          </n-button>
        </div>
        <p v-if="airalogyId?.startsWith('airalogy.id.lab.')" class="text-right text-xs text-gray-500">{{ $t("sharing.idNamespace") }}</p>
      </n-grid-item>

      <n-grid-item v-if="protocolInfo.metadata.version" :span="1">
        <div class="text-gray-600">
          {{ $t("common.version") }}
        </div>
      </n-grid-item>
      <n-grid-item v-if="protocolInfo.metadata.version" :span="3">
        <div class="text-right">
          v{{ version }}
        </div>
      </n-grid-item>

      <n-grid-item v-if="protocolInfo.metadata.license" :span="1">
        <div class="text-gray-600">
          {{ $t("common.license") }}
        </div>
      </n-grid-item>
      <n-grid-item v-if="protocolInfo.metadata.license" :span="3">
        <div class="text-right">
          {{ protocolInfo.metadata.license }}
        </div>
      </n-grid-item>

      <n-grid-item v-if="protocolInfo.created_at" :span="1">
        <div class="text-gray-600">
          {{ $t("common.created") }}
        </div>
      </n-grid-item>
      <n-grid-item v-if="protocolInfo.created_at" :span="3">
        <div class="text-right">
          {{ formatDate(protocolInfo.created_at) }}
        </div>
      </n-grid-item>

      <n-grid-item v-if="protocolInfo.updated_at" :span="1">
        <div class="text-gray-600">
          {{ $t("common.updated") }}
        </div>
      </n-grid-item>
      <n-grid-item v-if="protocolInfo.updated_at" :span="3">
        <div class="text-right">
          {{ formatDate(protocolInfo.updated_at) }}
        </div>
      </n-grid-item>
    </n-grid>

    <!-- Protocol Metadata -->
    <protocol-metadata-display v-if="protocolInfo.metadata" :metadata="protocolInfo.metadata" :exclude-fields="['keywords', 'disciplines']" class="mt-4" />
  </n-card>
</template>

<script setup lang="ts">
import type { ProtocolModels } from "@airalogy/shared/types"
import { useClosableMessage } from "@airalogy/composables"
import { copyToClip, getRealAiralogyId } from "@airalogy/shared"
import { $t } from "@airalogy/shared/locales"
import { formatDate as formatDateBase } from "@airalogy/shared/utils"
import IconIonCopyOutline from "~icons/ion/copy-outline"
import IconTablerCheck from "~icons/tabler/check"
import { NButton, NCard, NGrid, NGridItem, NIcon } from "naive-ui"
import ProtocolMetadataDisplay from "./protocol-metadata-display.vue"

interface Props {
  protocolInfo: ProtocolModels.ProjectProtocolInfo
  title?: string
}

const props = withDefaults(defineProps<Props>(), {
  title: $t("page.protocol.protocolDetails"),
})

const message = useClosableMessage()

const router = useRouter()
const version = computed(() => props.protocolInfo.metadata?.version || props.protocolInfo.latest_version)
const protocolUrl = computed(() => {
  const { uid: protocolUid, lab, project, lab_uid, project_uid } = props.protocolInfo
  const labUid = lab?.uid || lab_uid
  const projectUid = project?.uid || project_uid
  if (!protocolUid || !labUid || !projectUid)
    return ""
  const { href } = router.resolve({ name: "protocol-detail", params: { labUid, projectUid, protocolUid }, query: { version: version.value } })
  return new URL(href, window.location.origin).href
})
const copied = ref<"id" | "link">()
let timeout: ReturnType<typeof setTimeout>
onScopeDispose(() => clearTimeout(timeout))
async function copyValue(value: string, kind: "id" | "link") {
  try {
    await copyToClip(value)
    message.success($t(kind === "id" ? "page.protocol.protocolIdCopied" : "sharing.copied"))
    copied.value = kind
    clearTimeout(timeout)
    timeout = setTimeout(() => {
      copied.value = undefined
    }, 2000)
  }
  catch {
    message.error($t("chat.copyFailed"))
  }
}

function formatDate(date: string) {
  return formatDateBase(date, "date")
}

const airalogyId = computed(() => {
  if (!props.protocolInfo.airalogy_id) {
    return
  }

  return getRealAiralogyId(props.protocolInfo)
})
</script>

<style scoped>
.identifier-row { display: flex; align-items: center; justify-content: flex-end; gap: .45rem; text-align: end; }
.identifier-row > :first-child { min-width: 0; overflow-wrap: anywhere; }
.identifier-row button { flex: none; min-width: 2rem; min-height: 2rem; }
</style>
