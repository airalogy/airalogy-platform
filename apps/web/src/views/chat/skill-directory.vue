<script setup lang="ts">
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { skillDirectory } from "@airalogy/shared/utils/aira-skills"
import BookIcon from "~icons/tabler/books"
import ChartIcon from "~icons/tabler/chart-bar"
import ChevronIcon from "~icons/tabler/chevron-right"
import DeviceIcon from "~icons/tabler/cpu"
import ProtocolIcon from "~icons/tabler/flask"
import FolderIcon from "~icons/tabler/folder"
import TaskIcon from "~icons/tabler/list-check"
import TeamIcon from "~icons/tabler/users-group"
import { useI18n } from "vue-i18n"

const props = defineProps<{ compact?: boolean, actions: { id: string }[] }>()
const emit = defineEmits<{ open: [id: string] }>()
const features = useOrganizationModules()
const { t, locale } = useI18n()
const skills = computed(() => skillDirectory(locale.value.startsWith("zh") ? "zh" : "en").filter(skill => features.allows(skill.id)))
const groupIcons: Record<string, typeof BookIcon> = {
  team: TeamIcon,
  protocol: ProtocolIcon,
  analysis: ChartIcon,
  knowledge: BookIcon,
  research: TaskIcon,
  instruments: DeviceIcon,
}
const examples: Record<string, string> = {
  team: "meeting-transcript-draft",
  protocol: "record-fill",
  analysis: "analysis-interpretation",
  research: "research-task-draft",
  knowledge: "paper-knowledge-draft",
  instruments: "instrument-integration-draft",
}
const modes = computed(() => ["read", "draft", "run"].map(id => ({
  id,
  count: skills.value.filter(skill => skill.mode === id).length,
})).filter(mode => mode.count))
const groups = computed(() => [...new Set(skills.value.map(skill => skill.group))])
const groupCards = computed(() => groups.value.map((id) => {
  const members = skills.value.filter(skill => skill.group === id)
  return { id, count: members.length, example: (members.find(s => s.id === examples[id]) ?? members[0]).title }
}))
const visible = ref(false)
const selected = ref("")
const filtered = computed(() => selected.value ? skills.value.filter(s => s.group === selected.value) : skills.value)
const options = computed(() => [{ value: "", label: t("airaDirectory.all") }, ...groups.value.map(value => ({ value, label: t(`airaDirectory.group.${value}`) }))])
function openSkill(id: string) {
  visible.value = false
  emit("open", id)
}
function browse(group = "") {
  selected.value = group
  visible.value = true
}
</script>

<template>
  <n-button v-if="props.compact" size="small" quaternary @click="browse()">
    <template #icon>
      <n-icon><icon-tabler-layout-grid /></n-icon>
    </template>{{ t("airaDirectory.title") }}
  </n-button>
  <section v-else class="directory" :aria-label="t('airaDirectory.title')">
    <header class="directory-hero">
      <div class="directory-heading">
        <span class="aira-portrait" aria-hidden="true"><icon-shared-airalogy-chat /></span>
        <div><h2>{{ t("airaDirectory.title") }}</h2><p>{{ t("airaDirectory.intro") }}</p></div>
      </div>
      <div class="directory-stats">
        <dl class="totals">
          <div><dt>{{ t("airaDirectory.registered") }}</dt><dd>{{ skills.length }}</dd></div>
          <div><dt>{{ t("airaDirectory.areas") }}</dt><dd>{{ groups.length }}</dd></div>
        </dl>
        <div class="mode-summary">
          <div class="meter" aria-hidden="true">
            <span v-for="mode in modes" :key="mode.id" :class="mode.id" :style="{ flexGrow: mode.count }" />
          </div>
          <ul class="legend">
            <li v-for="mode in modes" :key="mode.id"><i :class="mode.id" aria-hidden="true" />{{ t(`airaDirectory.mode.${mode.id}`) }} <b>{{ mode.count }}</b></li>
          </ul>
        </div>
      </div>
    </header>
    <div class="directory-subheading">
      <h3>{{ t("airaDirectory.byArea") }}</h3>
      <n-button text type="primary" @click="browse()">{{ t("airaDirectory.browse") }} <chevron-icon aria-hidden="true" /></n-button>
    </div>
    <div class="directory-groups">
      <button v-for="group in groupCards" :key="group.id" type="button" :data-group="group.id" @click="browse(group.id)">
        <span class="group-icon" aria-hidden="true"><component :is="groupIcons[group.id] || FolderIcon" /></span>
        <span class="group-copy"><strong>{{ t(`airaDirectory.group.${group.id}`) }}</strong><small>{{ group.example }}</small></span>
        <span class="group-count"><span class="sr-only">{{ t("airaDirectory.count", { count: group.count }) }}</span><span aria-hidden="true">{{ group.count }}</span></span>
        <chevron-icon class="group-arrow" aria-hidden="true" />
      </button>
    </div>
  </section>
  <n-modal v-model:show="visible" preset="card" closable :title="t('airaDirectory.title')" class="aira-directory-dialog">
    <p class="directory-access">
      {{ t("airaDirectory.access") }}
    </p>
    <n-select v-model:value="selected" :options="options" :aria-label="t('airaDirectory.choose')" />
    <ul class="directory-list">
      <li v-for="skill in filtered" :key="skill.id">
        <details>
          <summary :data-group="skill.group">
            <span class="group-icon" aria-hidden="true"><component :is="groupIcons[skill.group] || FolderIcon" /></span>
            {{ skill.title }}<chevron-icon class="group-arrow" aria-hidden="true" />
          </summary>
          <dl>
            <dt>{{ t("airaDirectory.inputs") }}</dt><dd>{{ skill.inputs }}</dd>
            <dt>{{ t("airaDirectory.result") }}</dt><dd>{{ skill.result }}</dd>
            <dt>{{ t("airaDirectory.location") }}</dt><dd>{{ t(`airaDirectory.place.${skill.location}`) }}</dd>
          </dl>
          <n-button v-if="actions.some(action => action.id === skill.id)" class="mb-3" size="small" @click="openSkill(skill.id)">
            {{ t("airaDirectory.open") }}
          </n-button>
        </details>
      </li>
    </ul>
  </n-modal>
</template>

<style scoped>
.directory { width: min(100%, 44rem); margin-inline: auto; padding: 0 clamp(.25rem, 1.8vw, 1.25rem) 1.15rem; box-sizing: border-box; }
.directory-hero { padding: clamp(1rem, 2.6vw, 1.65rem); border: 1px solid #d8e4f4; border-radius: 1rem; background: linear-gradient(110deg, #f0f6ff, #f8faff 63%, #eef4fa); }
.directory-heading { display: flex; align-items: center; gap: .9rem; }
.aira-portrait { display: grid; flex: none; place-items: center; width: 3.25rem; height: 3.25rem; border-radius: .9rem; background: #fff; border: 1px solid #dce6f1; }
.aira-portrait svg { width: 2.5rem; height: 2.5rem; }
.directory h2 { margin: 0; font-weight: 650; letter-spacing: -.025em; color: #172c48; font-size: clamp(1.45rem, 2.8vw, 1.9rem); line-height: 1.25; }
.directory h3 { margin: 0; color: #243955; font-size: 1rem; }
.directory-heading p { margin: .3rem 0 0; color: #4c5e73; font-size: .87rem; line-height: 1.55; }
.directory-stats { display: flex; align-items: center; flex-wrap: wrap; gap: .85rem 1.5rem; padding-top: .95rem; margin-top: .95rem; border-top: 1px solid #d7e3f1; }
.totals { display: flex; align-items: center; gap: 1.25rem; margin: 0; }
.totals div { display: flex; flex-direction: column-reverse; }
.totals dt, .legend { font-size: .78rem; color: #52637a; }
.totals dd { margin: 0 0 .12rem; color: #1c3d64; font-size: 1.8rem; font-weight: 640; font-variant-numeric: tabular-nums; line-height: 1.05; }
.mode-summary { flex: 1 1 11rem; }
.meter { display: flex; gap: 2px; height: 7px; border-radius: 4px; overflow: hidden; }
.meter span { flex-basis: 0; }
.legend { display: flex; flex-wrap: wrap; gap: .35rem .85rem; margin: .5rem 0 0; padding: 0; list-style: none; }
.legend li { display: inline-flex; align-items: center; gap: .25rem; }
.legend i { width: .46rem; height: .46rem; border-radius: 50%; }
.read { background: #387ea5; } .draft { background: #6d65ad; } .run { background: #348774; }
.directory-subheading { display: flex; align-items: center; justify-content: space-between; gap: .5rem; margin: 1.15rem 0 .65rem; }
.directory-subheading svg, .group-arrow { width: 1rem; height: 1rem; flex: none; }
.directory-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
[data-group] { --ink: #30677e; --tint: #e8f3f6; }
[data-group="team"] { --ink: #365f9a; --tint: #eaf1fc; }
[data-group="research"] { --ink: #8a5a2a; --tint: #faf0e6; }
[data-group="analysis"] { --ink: #147562; --tint: #e6f5ee; }
[data-group="protocol"] { --ink: #5e539b; --tint: #f0edfa; }
[data-group="instruments"] { --ink: #6b5971; --tint: #f3edf4; }
.directory-groups button { display: flex; align-items: center; gap: .65rem; min-width: 0; padding: .75rem; color: #20354d; background: #fff; border: 1px solid #d9e2ec; border-radius: .7rem; text-align: start; cursor: pointer; }
.directory-groups button:hover, .directory-groups button:focus-visible { border-color: var(--ink); background: #f8faff; }
.group-icon { display: inline-grid; flex: none; place-items: center; width: 2.25rem; height: 2.25rem; border-radius: .6rem; color: var(--ink); background: var(--tint); }
.group-icon svg { width: 1.25rem; height: 1.25rem; }
.group-copy { display: grid; gap: .15rem; min-width: 0; }
.group-copy strong { line-height: 1.35; font-size: .95rem; }
.group-copy small { line-height: 1.4; color: #576a80; font-size: .78rem; }
.group-count { margin-inline-start: auto; padding: .1rem .37rem; font-size: .76rem; font-variant-numeric: tabular-nums; color: #455d73; background: #f2f5f8; border-radius: .35rem; }
.group-arrow { color: #667c93; }
.directory-access { margin: 0 0 .9rem; color: #52657c; }
@media (max-width: 560px) {
  .directory-heading { align-items: flex-start; gap: .6rem; }
  .aira-portrait { height: 2.4rem; width: 2.4rem; border-radius: .65rem; }
  .aira-portrait svg { width: 1.9rem; height: 1.9rem; }
  .directory-groups { grid-template-columns: minmax(0, 1fr); gap: .4rem; }
  .directory-groups button { padding: .45rem .65rem; }
  .directory-stats { gap: .7rem 1rem; }
  .legend { gap: .25rem .55rem; }
}
:global(.aira-directory-dialog) { width: min(36rem, calc(100% - 1.5rem)); }
.directory-list { max-height: min(54vh, 30rem); overflow-y: auto; margin: .75rem 0 0; padding: 0 .25rem; list-style: none; }
.directory-list li + li { border-top: 1px solid #dbe4ef; }
.directory-list summary { display: flex; gap: .6rem; align-items: center; padding: .6rem .2rem; list-style: none; color: #243955; font-weight: 600; cursor: pointer; }
.directory-list summary::-webkit-details-marker { display: none; }
.directory-list summary .group-arrow { margin-inline-start: auto; }
.directory-list details[open] summary .group-arrow { transform: rotate(90deg); }
.directory-list summary .group-icon { width: 1.75rem; height: 1.75rem; }
.directory-list summary .group-icon svg { width: 1rem; height: 1rem; }
.directory-list dl { display: grid; grid-template-columns: auto 1fr; gap: .45rem 1rem; margin: 0 0 1rem; font-size: .875rem; }
.directory-list dt { color: #53677d; }
.directory-list dd { margin: 0; overflow-wrap: anywhere; }
</style>
