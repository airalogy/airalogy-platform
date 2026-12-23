<script setup lang="ts">
import { useOrganizationModules } from "@/store/modules/organizationModules"
import CalendarIcon from "~icons/tabler/calendar-event"
import DateIcon from "~icons/tabler/calendar-month"
import ReviewIcon from "~icons/tabler/chart-bar"
import TodoIcon from "~icons/tabler/checklist"
import ReportIcon from "~icons/tabler/file-text"
import { useI18n } from "vue-i18n"

defineProps<{ active: "calendar" | "todos" | "meetings" | "review" | "reports" }>()
const features = useOrganizationModules()
const { t } = useI18n()
const tabs = computed(() => ([
  { key: "todos", icon: TodoIcon, to: { name: "my-work", query: { view: "todos", scope: "mine", period: "all" } } },
  { key: "calendar", icon: DateIcon, to: { name: "my-work", query: { view: "calendar" } } },
  { key: "meetings", icon: CalendarIcon, to: { name: "my-work", query: { view: "meetings" } } },
  { key: "review", icon: ReviewIcon, to: { name: "activity-review" } },
  { key: "reports", icon: ReportIcon, to: { name: "my-work", query: { view: "reports" } } },
] as const).filter(tab => tab.key === "todos" || tab.key === "calendar" || tab.key === "review" || features.allows(tab.key === "meetings" ? "my-meetings" : "work-reports")))
</script>

<template>
  <header class="work-header">
    <h1 class="aira-type-page-title">
      {{ t("workCenter.title") }}
    </h1>
    <nav :aria-label="t('workCenter.title')" data-testid="work-navigation">
      <router-link v-for="tab in tabs" :key="tab.key" v-slot="{ href, navigate }" custom :to="tab.to">
        <a :href="href" :aria-current="active === tab.key ? 'page' : undefined" :data-testid="`work-tab-${tab.key}`" @click="navigate">
          <component :is="tab.icon" aria-hidden="true" />
          {{ t(`workCenter.${tab.key}`) }}
        </a>
      </router-link>
    </nav>
  </header>
</template>

<style scoped>
.work-header { min-width:0; }
h1 { margin:0 0 .65rem; }
@media(max-width:600px) { h1 { position:absolute; clip-path:inset(50%); width:1px; height:1px; overflow:hidden; } }
nav { display:flex; flex-wrap:wrap; align-items:stretch; gap:0 clamp(.65rem,2vw,1.7rem); border-bottom:1px solid #dee6f0; }
a { white-space:nowrap; position:relative; display:inline-flex; align-items:center; justify-content:center; gap:.45rem; padding:.7rem .1rem; min-height:44px; font-size:1rem; color:#486079; }
a svg { width:1.12rem; height:1.12rem; }
a:hover, a[aria-current] { color:#1262cd; }
a[aria-current] { font-weight:600; }
a[aria-current]::after { content:""; position:absolute; bottom:-1px; inset-inline:0; height:3px; background:#1677ff; border-radius:3px; }
@media(max-width:600px) {
  nav { gap:0 .3rem; justify-content:space-between; }
  a { padding:.5rem .1rem; font-size:clamp(.8125rem,3.4vw,.9375rem); }
  a svg { display:none; }
}
@media(max-width:360px) {
  nav { gap:0 .15rem; }
  a { padding-inline:0; }
}
</style>
