<script setup lang="ts">
import type { RouteLocationRaw } from "vue-router"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { shortcutKey, workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import { resumeRecording } from "@/utils/recordDrafts"
import Arrow from "~icons/tabler/arrow-right"
import { useI18n } from "vue-i18n"

const props = defineProps<{ documents: { id: string, title: string, updated_at: string }[] }>()
const { t } = useI18n()
const { projects, drafts, work } = inject(workspaceShortcutsKey)!
const units = useUnitWorkspace()
type Kind = "draft" | "doc" | "work" | "project" | "record" | "protocol"
interface Entry {
  key: string
  kind: Kind
  label: string
  title: string
  caption: string
  action: string
  to: RouteLocationRaw
  time: number
}
const icons = { draft: "profile-records", doc: "research-documents", work: "project-work", project: "project-dashboard", record: "project-records", protocol: "protocols-my" }
const entries = computed(() => {
  const list: Entry[] = []
  if (!units.filter) {
    for (const item of drafts.value) {
      list.push({
        key: shortcutKey(item),
        kind: "draft",
        label: t("page.home.desk.draft"),
        title: item.title,
        caption: [item.project, item.local ? t("page.home.workbench.savedOnDevice") : t("page.home.desk.sync"), item.draft ? `#${item.draft.slice(-5)}` : ""].filter(Boolean).join(" · "),
        action: t("page.home.workspace.resumeDraft"),
        to: item.to,
        time: item.time!,
      })
    }
    for (const item of work.value) {
      list.push({
        key: `work:${item.id}`,
        kind: "work",
        label: t("page.projectWork.title"),
        title: item.title,
        caption: item.project || "",
        action: t("page.home.desk.follow"),
        to: item.to,
        time: item.time!,
      })
    }
  }
  for (const doc of props.documents) {
    list.push({
      key: `doc:${doc.id}`,
      kind: "doc",
      label: t("page.home.workspace.section.documents"),
      title: doc.title || t("page.home.desk.untitled"),
      caption: t("page.home.workspace.personalDocuments"),
      action: t("page.home.desk.edit"),
      to: { name: "research-document-detail", params: { documentId: doc.id } },
      time: Date.parse(doc.updated_at),
    })
  }
  const visits: Entry[] = []
  for (const card of projects.value) {
    const target = card.target
    if (!card.lastUsed || !target || target.finished || (card.draft && !units.filter))
      continue
    const { route, section } = target
    if (card.draft) {
      list.push({
        key: `draft:${card.draft.draftId}`,
        kind: "draft",
        label: t("page.home.desk.draft"),
        title: target.title || card.name,
        caption: [card.name, t(card.draft.revision ? "page.home.desk.sync" : "page.home.workbench.savedOnDevice")].join(" · "),
        action: t("page.home.workspace.resumeDraft"),
        to: resumeRecording(route.params, card.draft),
        time: card.draft.timestamp,
      })
      continue
    }
    const item = route.query?.item
    const kind = item ? "work" : target.kind === "document" ? "doc" : target.kind === "record" ? "record" : target.protocol_id ? "protocol" : "project"
    const entry: Entry = {
      key: item ? `work:${item}` : kind === "doc" ? `doc:${route.params.documentId}` : `project:${card.id}`,
      kind,
      to: route,
      time: card.lastUsed,
      label: item ? t("page.projectWork.title") : target.kind === "project" ? t(`page.home.workspace.section.${section || "overview"}`) : t(`page.home.workspace.target.${target.kind}`),
      title: target.kind === "record" ? t("page.home.workspace.recordTitle", { name: target.title, number: target.record_number }) : target.title || card.name,
      caption: target.title ? card.name : "",
      action: item ? t("page.home.desk.follow") : t("page.home.desk.again"),
    }
    if (target.kind === "editor" || target.kind === "document" || item)
      list.push(entry)
    else
      visits.push(entry)
  }
  const ordered = (items: Entry[]) => items.sort((a, b) => b.time - a.time)
  const unique = new Map<string, Entry>()
  for (const entry of list.length ? ordered(list) : ordered(visits).slice(0, 1)) {
    if (!unique.has(entry.key))
      unique.set(entry.key, entry)
  }
  return [...unique.values()].slice(0, 3)
})
</script>

<template>
  <section v-if="entries.length" data-testid="home-continue">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 class="aira-type-section-title m-0">{{ t('page.home.desk.resume') }}</h2>
      <router-link :to="{ name: 'research-documents', query: { create: 'document' } }" class="text-sm text-primary hover:underline">
        + {{ t('page.home.desk.note') }}
      </router-link>
    </div>
    <div class="resume-grid" :class="{ solo: entries.length === 1 }">
      <router-link v-for="entry in entries" :key="entry.key" :to="entry.to" class="resume-card" :class="entry.kind" :aria-label="entry.title" data-testid="home-continue-item">
        <span class="resume-kicker"><workspace-nav-icon :name="icons[entry.kind]" />{{ entry.label }}</span>
        <span class="copy"><strong>{{ entry.title }}</strong><span v-if="entry.caption">{{ entry.caption }}</span></span>
        <span class="resume-bottom">
          <n-time :time="entry.time" type="relative" />
          <span>{{ entry.action }} <arrow aria-hidden="true" /></span>
        </span>
      </router-link>
    </div>
  </section>
</template>

<style scoped>
.resume-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr)); gap:12px; }
.resume-card { --ink:#155bc3; display:flex; flex-direction:column; padding:16px 18px; gap:10px; border:1px solid #dce5f1; border-radius:13px; min-width:0; overflow-wrap:anywhere; background:white; transition:border-color .15s,box-shadow .15s; }
.resume-card.doc { --ink:#087869; }
.resume-card.work { --ink:#7253b7; }
.resume-card:first-child { background:linear-gradient(115deg,#eff6ff,#f8fbff); border-color:#c6dcfe; }
.resume-card:hover, .resume-card:focus-visible { border-color:#77aff9; box-shadow:0 3px 10px #3158910d; }
.resume-kicker, .resume-bottom,.resume-bottom span:last-child { display:flex; gap:6px; align-items:center; }
.resume-kicker { color:var(--ink); font-size:13px; font-weight:600; }
.copy { min-width:0;display:grid;gap:4px; }
.copy strong { line-height:1.45; font-size:16px; color:#182e4d; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.copy span, .resume-bottom { color:#596f8b; font-size:13px; }
.resume-bottom { margin-top:auto; padding-top:5px; justify-content:space-between; flex-wrap:wrap; }
.resume-bottom span:last-child { color:#155dc0; font-weight:500; }
@container workbench (min-width:610px) {
  .solo .resume-card { flex-direction:row; align-items:center; gap:20px; }
  .solo .copy { flex:1; }
  .solo .resume-bottom { margin:0; padding:0; gap:18px; }
}
@container workbench (max-width:680px) {
  .resume-grid { grid-template-columns:1fr; gap:8px; }
  .resume-card { gap:6px; padding:12px 14px; }
  .resume-card:not(:first-child) { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; }
  .resume-card:not(:first-child) .resume-bottom { grid-column:2;grid-row:1 / 3;flex-direction:column;align-items:end;margin:auto 0;padding:0; }
}
</style>
