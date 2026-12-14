<script setup lang="ts">
import type { RouteLocationRaw } from "vue-router"
import ChevronRightIcon from "~icons/tabler/chevron-right"
import { RouterLink } from "vue-router"
import { WorkspaceNavIcon } from "./workspace-navigation-icons"

defineProps<{ title: string, to?: RouteLocationRaw | null, icon?: string, category?: string }>()
</script>

<template>
  <component :is="to ? RouterLink : 'div'" :to="to || undefined" :aria-label="to ? title : undefined" :title="title" class="activity-source-row">
    <span v-if="icon" class="source-icon"><workspace-nav-icon :name="icon" /></span>
    <span class="source-body">
      <span v-if="category" class="source-category">{{ category }}</span>
      <strong class="source-title">{{ title }}</strong>
      <span class="source-meta"><slot /></span>
    </span>
    <chevron-right-icon v-if="to" aria-hidden="true" class="source-arrow" />
  </component>
</template>

<style scoped>
.activity-source-row { display: flex; align-items: center; gap: .75rem; padding: .65rem .5rem; min-width: 0; border-radius: .45rem; color: inherit; text-decoration: none; }
a.activity-source-row:hover { background: #f2f6fc; }
a.activity-source-row:focus-visible { outline: 2px solid #226cc1; outline-offset: -2px; }
.source-icon { display: grid; place-items: center; flex: none; width: 2rem; height: 2rem; border-radius: .5rem; color: #3068a7; background: #eaf1fa; }
.source-body { display: grid; gap: .15rem; flex: 1; min-width: 0; }
.source-category, .source-meta { font-size: .78rem; color: var(--aira-text-secondary); }
.source-title { font-size: .93rem; font-weight: 600; overflow-wrap: anywhere; }
.source-meta { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: .65rem; }
.source-arrow { flex: none; width: 1rem; height: 1rem; color: var(--aira-text-muted); }
</style>
