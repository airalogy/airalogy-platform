<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { MemberChoice } from "./people"
import { listProjectPeople } from "@/service/api/project-people"
import { useI18n } from "vue-i18n"
import { contactLabel, memberLabel, usePersonUpdates } from "./people"
import ProjectPersonDialog from "./project-person-dialog.vue"

const props = defineProps<{
  projectId: string
  members: MemberChoice[]
  modelValue: string | string[] | null
  multiple?: boolean
  preferAccount?: boolean
  disabled?: boolean
  label?: string
  exclude?: (string | null)[]
}>()
const emit = defineEmits<{ "update:modelValue": [value: string | string[] | null] }>()
const { t } = useI18n()
const people = ref<ProjectPerson[]>([])
const canManage = ref(false)
const canWrite = ref(false)
const failed = ref(false)
const loading = ref(false)
const search = ref("")
const editor = ref<InstanceType<typeof ProjectPersonDialog>>()
const selected = computed(() => new Set(Array.isArray(props.modelValue) ? props.modelValue : [props.modelValue]))
const contact = computed(() => !props.multiple && people.value.find(p => selected.value.has(`person:${p.id}`)))
const options = computed(() => {
  const linked = new Map(people.value.filter(p => p.user_id).map(p => [p.user_id, p]))
  const available = new Set(props.members.map(m => m.id))
  const excluded = new Set(props.exclude)
  const members = props.members.map((m) => {
    const person = linked.get(m.id)
    const accountKey = `user:${m.id}`
    const personKey = person ? `person:${person.id}` : ""
    return {
      value: personKey && !props.preferAccount && !selected.value.has(accountKey) ? personKey : accountKey,
      label: memberLabel(m, person),
      disabled: excluded.has(accountKey) || excluded.has(personKey),
    }
  })
  const others = people.value.filter(p => !p.user_id || (!available.has(p.user_id) && selected.value.has(`person:${p.id}`)))
    .map(p => ({ value: `person:${p.id}`, label: contactLabel(p, people.value), disabled: excluded.has(`person:${p.id}`) }))
  return [
    { type: "group" as const, key: "members", label: t("page.projectPeople.members"), children: members },
    { type: "group" as const, key: "contacts", label: t("page.projectPeople.others"), children: others },
  ].filter(g => g.children.length)
})
function optionFor(key: string) {
  const member = key.startsWith("person:") && people.value.find(p => p.id === key.slice(7))?.user_id
  return options.value.flatMap(g => g.children).find(option => option.value === key || (member && option.value === `user:${member}`))
}
function canChoose(key: string) {
  const option = optionFor(key)
  return Boolean(option && !option.disabled)
}
function choose(value: string) {
  const choice = optionFor(value)
  if (!choice || choice.disabled)
    return
  const key = choice.value
  const current = Array.isArray(props.modelValue) ? props.modelValue : []
  emit("update:modelValue", props.multiple ? [...new Set([...current, key])] : key)
}
usePersonUpdates(() => props.projectId, people)
watch(() => props.projectId, async (id, _, cleanup) => {
  let active = true
  cleanup(() => {
    active = false
  })
  canManage.value = canWrite.value = failed.value = false
  search.value = ""
  people.value = []
  if (!id)
    return
  loading.value = true
  try {
    const result = await listProjectPeople(id)
    if (!active)
      return
    people.value = [...result.people]
    canManage.value = result.can_manage_accounts
    canWrite.value = result.can_write
  }
  catch {
    if (active)
      failed.value = true
  }
  finally {
    if (active)
      loading.value = false
  }
}, { immediate: true })
</script>

<template>
  <div class="people-field">
    <div v-if="label || (contact && !contact.user_id)" class="heading">
      <span v-if="label">{{ label }}</span>
      <template v-if="contact && !contact.user_id">
        <n-button v-if="canManage && !disabled" text size="tiny" class="link" @click="editor?.open(contact)">
          {{ t("page.projectPeople.link") }}
        </n-button>
        <small v-else>{{ t("page.projectPeople.unlinked") }}</small>
      </template>
    </div>
    <n-select
      :aria-label="label" :value="modelValue" :multiple="multiple" :disabled="disabled"
      :options="options" :loading="loading" filterable clearable :placeholder="t('page.projectPeople.search')"
      @search="search = $event" @update:show="open => { if (open) search = '' }" @update:value="emit('update:modelValue', $event)"
    >
      <template v-if="canWrite && !disabled" #action>
        <button type="button" class="create" data-testid="person-create" @mousedown.prevent @click="editor?.open(undefined, search)">
          <icon-tabler-user-plus aria-hidden="true" />
          <span>{{ search.trim() ? t("page.projectPeople.createNamed", { name: search.trim() }) : t("page.projectPeople.create") }}</span>
        </button>
      </template>
    </n-select>
    <p v-if="failed" role="alert">
      {{ t("page.projectPeople.failed") }}
    </p>
    <project-person-dialog v-if="canWrite && !disabled" ref="editor" picker :can-choose="canChoose" :project-id="projectId" :people="people" :members="members" :can-manage="canManage" @select="choose" />
  </div>
</template>

<style scoped>
.people-field { min-width:0; display:grid; grid-template-columns:minmax(0,1fr); align-content:start; gap:6px; }
.heading { display:flex; align-items:center; flex-wrap:wrap; gap:4px 10px; }
.link, .heading small { margin-inline-start:auto; color:#346399; }
.link:hover { color:#155ec6; }
.create { width:100%; min-height:34px; color:#195ba9; display:flex; align-items:center; gap:8px; text-align:start; border-radius:6px; padding:4px; }
.create svg { flex:none; }
.create span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.create:hover, .create:focus-visible { background:#edf4ff; }
p[role="alert"] { color:#b42318; font-size:.85rem; }
</style>
