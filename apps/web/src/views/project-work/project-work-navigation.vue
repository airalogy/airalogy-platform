<script setup lang="ts">
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
</script>

<template>
  <nav :aria-label="$t('page.project.tab.work')" class="flex flex-wrap gap-1" data-testid="project-work-navigation">
    <router-link :to="{ name: 'project-work' }">
      <workspace-nav-icon name="project-work" />{{ $t("page.projectWork.title") }}
    </router-link>
    <router-link :to="{ name: 'project-research' }">
      <workspace-nav-icon name="project-research" />{{ $t("page.research.projectTitle") }}
    </router-link>
  </nav>
</template>

<style scoped>
a { display: inline-flex; align-items: center; gap: 0.375rem; padding: 0.5rem 0.75rem; border-radius: 0.375rem; color: inherit; }
a:hover, a[aria-current="page"] { background: #edf5ff; color: #165bb7; }
a[aria-current="page"] { font-weight: 600; }
a:focus-visible { outline: 2px solid #165bb7; outline-offset: 2px; }
</style>
