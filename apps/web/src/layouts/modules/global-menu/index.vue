<template>
  <nav :aria-label="$t('common.workspaceNavigation')" :class="{ 'workspace-nav--wide': wide }" class="workspace-nav" data-testid="workspace-navigation">
    <div v-if="props.vertical" class="workspace-nav__stack" :class="{ 'workspace-nav__stack--rail': props.rail }">
      <router-link
        v-for="item in verticalItems" :key="item.key" :to="item.to"
        class="workspace-nav__menu-link" :data-testid="`nav-entry-${item.key}`"
        :aria-label="item.label" :aria-current="(activeExtra || activeName) === item.key ? 'page' : undefined"
        @click="$emit('navigate')"
      >
        <workspace-nav-icon :name="item.key" />
        <span v-if="!props.rail">{{ item.label }}</span>
        <span v-if="item.key === 'my-work' && count && !props.rail" class="todo-count">{{ count > 99 ? '99+' : count }}</span>
      </router-link>
      <slot name="extra" />
    </div>
    <div v-else-if="wide" class="workspace-nav__links">
      <router-link
        v-for="item in primaryItems" :key="item.name" :to="destination(item.name)"
        class="workspace-nav__link" :class="{ 'workspace-nav__link--active': activeName === item.name }"
        :aria-current="activeName === item.name ? 'page' : undefined"
      >
        <workspace-nav-icon :name="item.name" />
        {{ item.label }}
      </router-link>
    </div>
    <n-popover v-else v-model:show="expanded" trigger="click" placement="bottom-start" :show-arrow="false">
      <template #trigger>
        <n-button
          :theme-overrides="props.buttonThemeOverrides ?? buttonThemeOverrides"
          :class="{ 'workspace-nav__trigger--current': !props.compact && (activeItem || props.label) }"
          icon-placement="right"
          class="workspace-nav__trigger h-9 max-w-full w-full rounded-2 px-3"
          :aria-expanded="expanded" :aria-label="$t('common.workspaceNavigation')" data-testid="workspace-menu-trigger"
          :title="props.label || activeLabel"
        >
          <span class="min-w-0 truncate">{{ props.label || activeLabel }}</span>
          <template #icon>
            <dropdown-icon :expended="expanded" />
          </template>
        </n-button>
      </template>
      <div class="workspace-nav__menu">
        <router-link
          v-for="item in items" :key="item.name" :to="destination(item.name)"
          class="workspace-nav__menu-link" :aria-current="activeName === item.name ? 'page' : undefined"
          @click="expanded = false"
        >
          <workspace-nav-icon :name="item.name" />
          {{ item.label }}
        </router-link>
        <slot name="extra" />
      </div>
    </n-popover>
  </nav>
</template>

<script setup lang="ts">
import type { NavigationEntry } from "@/composables/useNavigationPins"
import type { ButtonProps } from "naive-ui"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import { useInstanceStore } from "@/store/modules/instance"
import { workspaceDestination } from "@/utils/workspaceNavigation"
import { $t } from "@airalogy/shared/locales"
import { useMediaQuery } from "@vueuse/core"
import { buttonThemeOverrides } from "../global-header/constants"

const props = defineProps<{ pinned?: NavigationEntry[], activeExtra?: string, vertical?: boolean, rail?: boolean, compact?: boolean, label?: string, buttonThemeOverrides?: ButtonProps["themeOverrides"] }>()
defineEmits<{ navigate: [] }>()
const route = useRoute()
const shortcuts = inject(workspaceShortcutsKey, null)
const count = computed(() => shortcuts?.todoCount.value || 0)
const instance = useInstanceStore()
const desktop = useMediaQuery("(min-width: 1280px)")
const wide = computed(() => desktop.value && !props.compact)
const expanded = ref(false)
const primaryItems = computed<Array<{ name: App.Global.RouteNameKey, label: string }>>(() => [
  { name: "home", label: $t("route.home") },
  { name: "my-work", label: $t("workCenter.title") },
  { name: "project-dashboard", label: $t("common.projectsLabel") },
  { name: "protocols-my", label: $t("common.protocolsLabel") },
  { name: "research-documents", label: $t("page.documentUx.documents") },
])
const items = computed<Array<{ name: App.Global.RouteNameKey, label: string }>>(() => [
  ...primaryItems.value,
  ...(!instance.isSingleLab ? [{ name: "labs-my" as const, label: $t("common.labsLabel") }] : []),
])
const verticalItems = computed<NavigationEntry[]>(() => [
  ...items.value.map(item => ({ key: item.name, label: item.label, to: destination(item.name) })),
  ...(props.pinned ?? []),
])
const activeName = computed(() => workspaceDestination(String(route.name || "")))
const activeItem = computed(() => items.value.find(item => item.name === activeName.value))
const activeLabel = computed(() => activeItem.value?.label || $t("common.workspace"))

function destination(name: App.Global.RouteNameKey) {
  if (name === "research-documents")
    return { name, query: { tab: "documents", range: "all" } }
  return name === "my-work"
    ? { name, query: { view: "todos", scope: "mine", period: "all" } }
    : { name }
}
watch(() => route.fullPath, () => {
  expanded.value = false
})
</script>

<style scoped>
.workspace-nav { min-width: 0; }
@media (min-width: 1280px) {
  .workspace-nav--wide { flex: none; }
}
.workspace-nav__trigger :deep(.n-button__content) { min-width: 0; overflow: hidden; }
.workspace-nav__links { display: flex; align-items: center; gap: 0.125rem; }
@media (max-width: 1279px) {
  .workspace-nav__links { display: none; }
}
.workspace-nav__link, .workspace-nav__menu-link { display: inline-flex; align-items: center; gap: 0.375rem; }
.workspace-nav__link {
  border-radius: 0.5rem;
  padding: 0.625rem 0.75rem;
  color: #354962;
  white-space: nowrap;
  text-decoration: none;
}
@media (min-width: 1280px) and (max-width: 1439px) {
  .workspace-nav__link { padding-inline: 0.375rem; }
}
.workspace-nav__link:hover { color: #165bb7; background: #e6effc; }
.workspace-nav__link--active, .workspace-nav__trigger--current { color: #165bb7; box-shadow: inset 0 -2px #165bb7; border-radius: 0; font-weight: 600; }
.workspace-nav__menu { display: grid; min-width: 12rem; gap: 0.25rem; }
.workspace-nav__menu-link { padding: 0.625rem 0.75rem; border-radius: 0.375rem; color: inherit; text-decoration: none; }
.workspace-nav__menu-link:hover, .workspace-nav__menu-link[aria-current] { background: #edf5ff; color: #0067b3; }
.workspace-nav a:focus-visible { outline: 2px solid #165bb7; outline-offset: 2px; }
.todo-count { margin-left:auto; padding:1px 7px; border-radius:7px; font-size:12px; background:#e1ebfe; color:#195cba; }
.workspace-nav__stack { display: grid; gap: 2px; }
.workspace-nav__stack .workspace-nav__menu-link {
  padding: 0 12px; min-height: 38px; gap: 11px; border-radius: 8px; font-weight: 500; color: #354962;
}
.workspace-nav__stack .workspace-nav__menu-link:hover { background: #eaf0f9; }
.workspace-nav__stack .workspace-nav__menu-link[aria-current] { color: #115ed2; background: #e2edff; font-weight: 600; }
.workspace-nav__stack--rail .workspace-nav__menu-link { justify-content: center; padding: 0; height: 42px; }
@media (max-width: 800px) {
  .workspace-nav__stack .workspace-nav__menu-link { min-height: 44px; }
}
@media (min-width: 801px) and (max-height: 900px) {
  .workspace-nav__stack:not(.workspace-nav__stack--rail) .workspace-nav__menu-link { min-height: 33px; }
}
</style>
