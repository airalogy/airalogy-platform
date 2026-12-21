<script setup lang="ts">
import type { InventoryBalanceRow } from "@/service/api/resources"
import type { DataTableColumns } from "naive-ui"
import { fetchInventoryBalances } from "@/service/api/resources"
import { NButton } from "naive-ui"
import { useI18n } from "vue-i18n"

const props = defineProps<{ labId: string, revision: number, scope?: Parameters<typeof fetchInventoryBalances>[3] }>()
const emit = defineEmits<{ open: [id: string] }>()
const { t, locale } = useI18n()
const query = ref("")
const page = ref(1)
const rows = ref<InventoryBalanceRow[]>([])
const total = ref(0)
const loading = ref(false)
const failed = ref(false)
const retry = ref(0)
watch(query, () => {
  page.value = 1
}, { flush: "sync" })
watch(() => [props.labId, props.revision, query.value, page.value, retry.value, props.scope] as const, ([labId, , q, current], _, onCleanup) => {
  let active = true
  loading.value = true
  failed.value = false
  rows.value = []
  total.value = 0
  const timer = setTimeout(async () => {
    try {
      const result = await fetchInventoryBalances(labId, q, current, props.scope)
      if (active) {
        rows.value = result.items
        total.value = result.total
      }
    }
    catch {
      if (active)
        failed.value = true
    }
    finally {
      if (active)
        loading.value = false
    }
  }, q ? 160 : 0)
  onCleanup(() => {
    active = false
    clearTimeout(timer)
  })
}, { immediate: true })

const columns = computed<DataTableColumns<InventoryBalanceRow>>(() => [
  { title: t("page.stock.material"), key: "name", minWidth: 140, render: row => props.scope ? row.name : h(NButton, { text: true, type: "primary", onClick: () => emit("open", row.resource_id) }, () => row.name) },
  { title: t("page.resourceLibrary.location"), key: "location", minWidth: 130 },
  { title: t("page.resourceLibrary.available"), key: "available", render: row => `${row.available} ${row.unit}` },
  { title: t("page.stock.onHand"), key: "on_hand", render: row => `${row.on_hand} ${row.unit}` },
  { title: t("page.stock.reserved"), key: "reserved", render: row => `${row.reserved} ${row.unit}` },
  { title: t("page.resourceLibrary.lot"), key: "lot" },
  { title: t("page.resourceLibrary.container"), key: "container" },
  { title: t("page.stock.stockScope"), key: "project", render: row => row.project || t("page.stock.shared") },
  { title: t("page.resourceLibrary.expiresAt"), key: "expires_at", render: row => row.expires_at ? new Date(row.expires_at).toLocaleDateString(locale.value) : "—" },
])
</script>

<template>
  <section class="mb-6 space-y-3" data-testid="inventory-balances">
    <n-input v-model:value="query" clearable :placeholder="t('page.stock.search')" :aria-label="t('page.stock.search')" />
    <n-alert v-if="failed" type="error">
      {{ t('page.stock.loadFailed') }} <n-button text @click="retry++">
        {{ t('page.stock.retry') }}
      </n-button>
    </n-alert>
    <n-data-table v-else :columns="columns" :data="rows" :loading="loading" :scroll-x="1120" :row-key="row => row.container_id" />
    <n-pagination v-if="total > 25" v-model:page="page" :page-size="25" :item-count="total" />
  </section>
</template>
