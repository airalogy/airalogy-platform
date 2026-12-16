<script setup lang="ts">
defineProps<{ placeholder: string, loading: boolean, filtered: boolean, maxlength: number, clearId: string }>()
const emit = defineEmits<{ search: [], clear: [] }>()
const query = defineModel<string>({ required: true })
function clearQuery() {
  query.value = ""
  emit("search")
}
</script>

<template>
  <form class="collection-filters" role="search" @submit.prevent="emit('search')">
    <div class="collection-search">
      <n-input v-model:value="query" :maxlength="maxlength" :aria-label="placeholder" :placeholder="placeholder" clearable @clear="clearQuery">
        <template #prefix>
          <n-icon aria-hidden="true"><icon-tabler-search /></n-icon>
        </template>
      </n-input>
      <n-button attr-type="submit" :loading="loading">{{ $t("common.search") }}</n-button>
    </div>
    <div class="collection-selects"><slot /></div>
    <slot name="extra" />
    <n-button v-if="filtered" text type="primary" :data-testid="clearId" @click="emit('clear')">
      {{ $t("page.projectWork.clearFilters") }}
    </n-button>
  </form>
</template>

<style scoped>
.collection-filters, .collection-search, .collection-selects {
  display: flex;
  gap: 10px;
  align-items: center;
  min-width: 0;
}
.collection-filters { flex-wrap: wrap; gap: 10px 14px; }
.collection-search { flex: 1 1 305px; }
.collection-search :deep(.n-input) { min-width: 0; flex: 1; }
.collection-search :deep(.n-icon) { color: #8491a5; }
.collection-selects { flex: 1 1 160px; max-width: 220px; }
.collection-selects:has(> :nth-child(2)) { flex-basis: 286px; max-width: 360px; }
.collection-selects :deep(.n-select) { min-width: 0; flex: 1; }
@media (max-width: 680px) {
  .collection-search { flex-basis: 100%; }
  .collection-selects, .collection-selects:has(> :nth-child(2)) { max-width: none; }
  .collection-search, .collection-selects { gap: 8px; }
}
</style>
