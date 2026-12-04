<script setup lang="ts">
import { skillDirectory } from "@airalogy/shared/utils/aira-skills"
import { useI18n } from "vue-i18n"

const props = defineProps<{ compact?: boolean, actions: { id: string }[] }>()
const emit = defineEmits<{ open: [id: string] }>()
const { t, locale } = useI18n()
const skills = computed(() => skillDirectory(locale.value.startsWith("zh") ? "zh" : "en"))
const groups = computed(() => [...new Set(skills.value.map(skill => skill.group))])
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
    <h2>{{ t("airaDirectory.title") }}</h2>
    <p>{{ t("airaDirectory.intro") }}</p>
    <div class="directory-summary">
      <span>{{ t("airaDirectory.stats", { skills: skills.length, groups: groups.length }) }}</span>
      <n-button text type="primary" @click="browse()">
        {{ t("airaDirectory.browse") }}
      </n-button>
    </div>
    <div class="directory-groups">
      <button v-for="group in groups" :key="group" type="button" @click="browse(group)">
        <strong>{{ t(`airaDirectory.group.${group}`) }}</strong>
        <span>{{ t("airaDirectory.count", { count: skills.filter(s => s.group === group).length }) }} <span aria-hidden="true">›</span></span>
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
          <summary>{{ skill.title }}</summary>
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
.directory { margin: 0 auto; width: min(100%, 42rem); padding: clamp(.75rem, 3vw, 2rem); box-sizing: border-box; }
.directory h2 { margin: 0; color: #172c48; font-size: clamp(1.4rem, 3vw, 1.9rem); line-height: 1.25; }
.directory p, .directory-access { margin: .6rem 0 1rem; color: #52657c; }
.directory-summary, .directory-groups button { display: flex; align-items: center; justify-content: space-between; gap: .5rem; }
.directory-summary { flex-wrap: wrap; margin-bottom: .75rem; color: #52657c; font-size: .875rem; }
.directory-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: .5rem; }
.directory-groups button { min-height: 2.8rem; padding: .6rem .85rem; color: #1e3859; background: #f5f8fc; border: 1px solid #dbe4ef; border-radius: .5rem; text-align: start; cursor: pointer; }
.directory-groups button:hover, .directory-groups button:focus-visible { background: #eaf4ff; border-color: #4085ce; }
.directory-groups button span { color: #52657c; white-space: nowrap; font-size: .8rem; }
:global(.aira-directory-dialog) { width: min(36rem, calc(100% - 1.5rem)); }
.directory-list { max-height: min(54vh, 30rem); overflow-y: auto; margin: .75rem 0 0; padding: 0 .25rem; list-style: none; }
.directory-list li + li { border-top: 1px solid #dbe4ef; }
.directory-list summary { padding: .8rem .2rem; color: #243955; font-weight: 600; cursor: pointer; }
.directory-list dl { display: grid; grid-template-columns: auto 1fr; gap: .45rem 1rem; margin: 0 0 1rem; font-size: .875rem; }
.directory-list dt { color: #53677d; }
.directory-list dd { margin: 0; overflow-wrap: anywhere; }
</style>
