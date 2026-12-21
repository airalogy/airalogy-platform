<template>
  <div v-if="scope.units.length" class="unit-filter">
    <n-select
      :value="scope.selected" clearable filterable :render-label="scope.renderLabel" :options="scope.options"
      :placeholder="$t('page.labs.access.unitAll')" :aria-label="$t('page.labs.access.unitOwner')"
      data-testid="unit-filter" @update:value="change"
    />
    <template v-if="scope.selected">
      <n-checkbox v-model:checked="scope.descendants">{{ $t("page.labs.access.unitChildren") }}</n-checkbox>
      <n-checkbox v-if="!ownedOnly" v-model:checked="scope.shared">{{ $t("page.labs.access.unitShared") }}</n-checkbox>
    </template>
  </div>
</template>

<script setup lang="ts">
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"

defineProps<{ ownedOnly?: boolean }>()
const scope = useUnitWorkspace()
const route = useRoute()
const router = useRouter()
function change(id: number | null) {
  scope.select(id)
  void router.replace({ name: "project-dashboard", query: { ...route.query, unit: id ?? undefined } })
}
watch([() => route.name, () => route.query.unit, () => scope.units], ([name, unit]) => {
  if (name !== "project-dashboard")
    return
  // History can restore the unfiltered URL without remounting this view.
  if (unit === undefined) {
    if (scope.selected !== null)
      scope.select(null)
    return
  }
  if (typeof unit === "string" && (unit === "0" || scope.directory.has(Number(unit))) && scope.selected !== Number(unit))
    scope.select(Number(unit))
}, { immediate: true })
</script>

<style scoped>
.unit-filter { display: flex; flex-wrap: wrap; align-items: center; margin: 12px 0; gap: 10px 18px; }
.unit-filter .n-select { width: min(100%, 360px); }
</style>
