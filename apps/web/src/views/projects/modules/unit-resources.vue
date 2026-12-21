<script setup lang="ts">
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { loadWorkPage } from "@/service/api/my-work"
import { documentRequest } from "@/service/api/research-documents"
import { useInstanceStore } from "@/store/modules/instance"
import InventoryBalances from "@/views/resources/components/inventory-balances.vue"
import OrganizationProcurement from "@/views/resources/components/organization-procurement.vue"

const props = defineProps<{ section: "meetings" | "knowledge" | "inventory" | "purchase" }>()
const scope = useUnitWorkspace()
const lab = useInstanceStore().lab
const filter = scope.filter!
const params = scope.params!
interface Item { id: string, title: string, project: string, href?: string, day?: string | null, project_uid?: string, updated_at?: string }
const rows = ref<Item[]>([])
const page = ref(1)
const more = ref(false)
const busy = ref(false)
const failed = ref(false)

async function load(target: number) {
  if (busy.value || !["knowledge", "meetings"].includes(props.section))
    return
  busy.value = true
  failed.value = false
  try {
    const result = props.section === "meetings"
      ? await loadWorkPage("meetings", { ...params, unit_lab_id: filter.labId, scope: "visible", period: "all", page: target })
      : await documentRequest<{ items: Item[], has_more: boolean }>({
        url: `/access/labs/${filter.labId}/unit-knowledge`,
        params: { ...params, page: target },
      })
    rows.value = result.items
    more.value = result.has_more
    page.value = target
  }
  catch {
    failed.value = true
  }
  finally {
    busy.value = false
  }
}
onMounted(() => load(1))
</script>

<template>
  <section class="min-w-0">
    <p class="aira-type-meta mb-4">{{ $t(section === 'purchase' ? 'page.labs.access.unitOrderNote' : 'page.labs.access.unitRelated') }}</p>
    <organization-procurement v-if="section === 'purchase'" :lab-id="filter.labId" :unit-id="filter.unitId" :descendants="filter.includeDescendants" />
    <inventory-balances v-else-if="section === 'inventory'" :lab-id="filter.labId" :scope="params" :revision="0" />
    <template v-else>
      <n-alert v-if="failed" type="error">
        {{ $t("page.projectWork.failed") }} <n-button text @click="load(page)">{{ $t("common.retry") }}</n-button>
      </n-alert>
      <n-skeleton v-else-if="busy" height="42px" :repeat="3" />
      <n-empty v-else-if="!rows.length" class="py-8" :description="$t('page.labs.access.unitNoRows')" />
      <router-link
        v-for="row in rows" :key="row.id" class="resource"
        :to="row.href || { name: 'project-knowledge', params: { labUid: lab?.uid, projectUid: row.project_uid }, query: { find: row.title } }"
      >
        <span>
          <strong>{{ row.title }}</strong>
          <span class="aira-type-meta block">{{ row.project }}</span>
        </span>
        <time>{{ row.updated_at ? new Date(row.updated_at).toLocaleDateString() : row.day }}</time>
      </router-link>
      <div v-if="page > 1 || more" class="mt-3 flex items-center justify-end gap-3">
        <n-button :disabled="busy || page === 1" @click="load(page - 1)">{{ $t("page.labs.access.unitPrev") }}</n-button>
        {{ page }}
        <n-button :disabled="busy || !more" @click="load(page + 1)">{{ $t("page.labs.access.unitNext") }}</n-button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.resource { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px 12px; padding: 14px 8px; border-bottom: 1px solid #e3eaf3; overflow-wrap: anywhere; }
.resource:hover, .resource:focus-visible { color: #1259b8; background: #f4f8ff; }
.resource time { font-size: .875rem; color: #566a85; }
</style>
