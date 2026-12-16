<script setup lang="ts">
defineProps<{ title: string, count?: number }>()
</script>

<template>
  <header class="collection-heading">
    <div class="collection-title">
      <h1>{{ title }}</h1>
      <span v-if="count !== undefined" class="collection-count" aria-live="polite">{{ count }}</span>
    </div>
    <div class="collection-actions">
      <slot />
    </div>
  </header>
</template>

<style scoped>
.collection-heading, .collection-title, .collection-actions {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}
.collection-heading { flex-wrap: wrap; justify-content: space-between; }
.collection-title h1 { margin: 0; font-size: 1.35rem; font-weight: 650; line-height: 1.4; }
.collection-count { border-radius: 8px; background: #eef3fa; padding: 2px 8px; color: #465971; font-size: .85rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.collection-actions { flex-wrap: wrap; gap: 8px; }
@media (max-width: 480px) {
  .collection-title h1 { font-size: 1.16rem; }
  .collection-actions :deep(.n-button) { padding-inline: 10px; }
}
</style>
