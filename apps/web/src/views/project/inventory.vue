<script setup lang="ts">
import type { ProjectInventoryUsage } from "@/service/api/resources"
import { fetchProjectInventoryUsage } from "@/service/api/resources"
import { useProjectInfoStore } from "@/views/project-protocols/hooks/useProjectInfoStore"
import { useI18n } from "vue-i18n"

const { projectInfo } = useProjectInfoStore()
const { t, locale } = useI18n()
const page = ref(1)
const revision = ref(0)
const loading = ref(true)
const failed = ref(false)
const usage = ref<ProjectInventoryUsage>()
watch(() => projectInfo.value?.id, () => {
  page.value = 1
}, { flush: "sync" })
watch(() => [projectInfo.value?.lab_id, projectInfo.value?.id, page.value, revision.value] as const, async ([lab, id, current], _, onCleanup) => {
  let active = true
  onCleanup(() => {
    active = false
  })
  usage.value = undefined
  failed.value = false
  loading.value = true
  if (!id || !lab)
    return
  try {
    const result = await fetchProjectInventoryUsage(lab, id, current)
    if (active)
      usage.value = result
  }
  catch {
    if (active)
      failed.value = true
  }
  finally {
    if (active)
      loading.value = false
  }
}, { immediate: true })
</script>

<template>
  <section class="min-w-0 space-y-4" data-testid="project-inventory">
    <h2>{{ t('page.stock.projectUsage') }}</h2>
    <n-alert v-if="failed" type="error">
      {{ t('page.stock.loadFailed') }} <n-button text @click="revision++">
        {{ t('page.stock.retry') }}
      </n-button>
    </n-alert>
    <n-spin :show="loading">
      <template v-if="usage">
        <n-empty v-if="!usage.summary.length" :description="t('page.stock.emptyUsage')" />
        <div v-else class="overflow-auto">
          <n-table>
            <thead><tr><th>{{ t('page.stock.material') }}</th><th>{{ t('page.stock.reserved') }}</th><th>{{ t('page.stock.consumed') }}</th></tr></thead>
            <tbody>
              <tr v-for="row in usage.summary" :key="row.resource_id + row.unit">
                <td>{{ row.name }}</td><td>{{ row.reserved }} {{ row.unit }}</td><td>{{ row.consumed }} {{ row.unit }}</td>
              </tr>
            </tbody>
          </n-table>
        </div>
        <template v-if="usage.items.length">
          <h3 class="my-3">
            {{ t('page.stock.usageHistory') }}
          </h3>
          <div class="overflow-auto">
            <n-table>
              <thead><tr><th>{{ t('common.time') }}</th><th>{{ t('page.stock.material') }}</th><th>{{ t('page.resourceLibrary.quantity') }}</th><th>{{ t('page.stock.record') }}</th></tr></thead>
              <tbody>
                <tr v-for="row in usage.items" :key="row.id">
                  <td>{{ new Date(row.created_at).toLocaleString(locale) }}</td><td>{{ row.name }}</td><td>{{ row.quantity }} {{ row.unit }}</td>
                  <td>
                    <router-link v-if="row.record && projectInfo" class="text-primary" :to="{ name: 'protocol-record-report', params: { labUid: projectInfo.lab_uid, projectUid: projectInfo.uid, protocolUid: row.record.protocol_uid, protocolVersion: row.record.protocol_version, recordId: row.record.id, recordVersion: String(row.record.version) } }">
                      {{ t('page.stock.record') }} · v{{ row.record.version }}
                    </router-link><span v-else>—</span>
                  </td>
                </tr>
              </tbody>
            </n-table>
          </div>
          <n-pagination v-if="usage.total > 25" v-model:page="page" class="mt-3" :page-size="25" :item-count="usage.total" />
        </template>
      </template>
    </n-spin>
  </section>
</template>
