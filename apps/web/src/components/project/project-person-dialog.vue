<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { MemberChoice } from "./people"
import { meetingMembers } from "@/service/api/meetings"
import { createProjectPerson, updateProjectPerson } from "@/service/api/project-people"
import { useDialog } from "naive-ui"
import { useI18n } from "vue-i18n"
import { contactLabel, memberLabel, nameKey } from "./people"

const props = defineProps<{
  projectId: string
  people: ProjectPerson[]
  members?: MemberChoice[]
  canManage: boolean
  picker?: boolean
  canChoose?: (key: string) => boolean
}>()
const emit = defineEmits<{ saved: [person: ProjectPerson], select: [key: string] }>()
const { t } = useI18n()
const dialog = useDialog()
const visible = ref(false)
const saving = ref(false)
const loading = ref(false)
const original = ref<ProjectPerson>()
const accounts = ref<MemberChoice[]>([])
const name = ref("")
const organization = ref("")
const account = ref<string | null>(null)
const error = ref("")
const loadFailed = ref(false)
const sameName = ref(false)
let requestId = crypto.randomUUID()
let sequence = 0

const matches = computed(() => {
  const target = nameKey(name.value)
  if (!target || original.value)
    return []
  const members = props.members || accounts.value
  const entries = members.flatMap((m) => {
    const contact = props.people.find(p => p.user_id === m.id)
    if (![m.name, m.username, contact?.name].some(n => n && nameKey(n) === target))
      return []
    return [{ key: contact ? `person:${contact.id}` : `user:${m.id}`, label: memberLabel(m, contact) }]
  })
  return [...entries, ...props.people.filter(p => (!p.user_id || !members.some(m => m.id === p.user_id))
    && [p.name, p.display_name].some(n => n && nameKey(n) === target))
    .map(p => ({ key: `person:${p.id}`, label: contactLabel(p, props.people) }))]
})
const choices = computed(() => {
  const existing = new Set(props.people.filter(p => p.id !== original.value?.id && p.user_id).map(p => p.user_id))
  const options = accounts.value.map((m) => {
    const disabled = existing.has(m.id)
    return { value: m.id, label: memberLabel(m) + (disabled ? ` · ${t("page.projectPeople.occupied")}` : ""), disabled }
  })
  if (original.value?.user_id && !accounts.value.some(m => m.id === original.value?.user_id))
    options.unshift({ value: original.value.user_id, label: t("page.projectWork.formerMember"), disabled: true })
  return options
})
const changed = computed(() => !original.value || name.value.trim() !== original.value.name
  || organization.value.trim() !== original.value.organization || account.value !== original.value.user_id)
const enabled = computed(() => !loading.value && !saving.value && name.value.trim() && !loadFailed.value && changed.value
  && (!matches.value.length || sameName.value))
watch(name, () => {
  sameName.value = false
})
watch(() => props.projectId, () => {
  visible.value = false
  sequence++
})

async function open(person?: ProjectPerson, initial = "") {
  if (saving.value)
    return
  const current = ++sequence
  requestId = crypto.randomUUID()
  original.value = person
  name.value = person?.name ?? initial.trim().slice(0, 255)
  organization.value = person?.organization || ""
  account.value = person?.user_id ?? null
  sameName.value = false
  accounts.value = []
  error.value = ""
  loadFailed.value = false
  visible.value = true
  loading.value = !props.members || Boolean(person && props.canManage)
  if (!loading.value)
    return
  try {
    const response = await meetingMembers(props.projectId)
    if (current === sequence)
      accounts.value = response.members
  }
  catch {
    if (current === sequence) {
      loadFailed.value = true
      error.value = t("page.projectPeople.failed")
    }
  }
  finally {
    if (current === sequence)
      loading.value = false
  }
}
defineExpose({ open })

function save() {
  if (!enabled.value)
    return
  const person = original.value
  if (!person || person.user_id === account.value)
    return persist()
  const chosen = accounts.value.find(m => m.id === account.value)
  const ticket = sequence
  dialog.warning({
    title: t("page.projectPeople.associate"),
    content: t(chosen ? "page.projectPeople.confirm" : "page.projectPeople.disconnectConfirm", {
      name: person.name,
      account: chosen ? memberLabel(chosen) : "",
      count: person.assigned_count || 0,
      collaborations: person.collaboration_count || 0,
    }),
    positiveText: t("common.confirm"),
    negativeText: t("common.cancel"),
    onPositiveClick: () => ticket === sequence && visible.value ? persist() : undefined,
  })
}
async function persist() {
  if (!enabled.value)
    return
  error.value = ""
  saving.value = true
  const ticket = sequence
  const info = { name: name.value.trim(), organization: organization.value.trim() }
  try {
    const saved = original.value
      ? await updateProjectPerson({ ...original.value, ...info }, account.value)
      : await createProjectPerson(props.projectId, requestId, info.name, info.organization)
    if (ticket !== sequence)
      return
    const person = {
      ...original.value,
      ...saved,
      can_edit: props.canManage || !saved.user_id,
      display_name: accounts.value.find(m => m.id === saved.user_id)?.name || saved.name,
    }
    window.dispatchEvent(new CustomEvent("airalogy:project-person-saved", { detail: person }))
    visible.value = false
    emit("saved", person)
    if (!original.value && props.picker)
      emit("select", `person:${saved.id}`)
  }
  catch {
    error.value = t("page.projectPeople.failed")
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <n-modal v-model:show="visible" preset="card" :title="t(original ? 'page.projectPeople.edit' : 'page.projectPeople.create')" :mask-closable="!saving" :close-on-esc="!saving" :closable="!saving" style="width:min(28rem,calc(100vw - 2rem))">
    <div class="person-form">
      <p>{{ t("page.projectPeople.hint") }}</p>
      <label>{{ t("page.projectPeople.name") }}
        <n-input v-model:value="name" autofocus :disabled="saving" :maxlength="255" :placeholder="t('page.projectPeople.name')" data-testid="project-person-name" @keydown.enter.prevent="save" />
      </label>
      <div v-if="matches.length" class="matches" data-testid="person-matches">
        <strong>{{ t("page.projectPeople.matches") }}</strong>
        <div v-for="match in matches" :key="match.key" class="match">
          <span>{{ match.label }}</span>
          <n-button v-if="picker" :disabled="!canChoose?.(match.key) || saving" text type="primary" @click="visible = false; emit('select', match.key)">
            {{ t("page.projectPeople.reuse") }}
          </n-button>
        </div>
        <n-checkbox v-model:checked="sameName" data-testid="person-distinct">
          {{ t("page.projectPeople.distinct") }}
        </n-checkbox>
      </div>
      <label>{{ t("page.projectPeople.organizationLabel") }}
        <n-input v-model:value="organization" :disabled="saving" :maxlength="255" :placeholder="t('page.projectPeople.organization')" data-testid="project-person-org" />
      </label>
      <div v-if="original && canManage" class="account">
        <label>{{ t("page.projectPeople.account") }}
          <n-select v-model:value="account" data-testid="project-person-account" :loading="loading" :disabled="saving || loading" :placeholder="t('page.projectPeople.unlinked')" :options="choices" filterable clearable />
        </label>
        <p>{{ t("page.projectPeople.linkHint") }}</p>
      </div>
      <p v-if="error" role="alert">
        {{ error }}
      </p>
      <div class="actions">
        <n-button :disabled="saving" @click="visible = false">
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="saving" :disabled="!enabled" data-testid="project-person-add" @click="save">
          {{ t(original ? "common.save" : picker ? "page.projectPeople.add" : "page.projectPeople.create") }}
        </n-button>
      </div>
    </div>
  </n-modal>
</template>

<style scoped>
.person-form, .account, label, .matches { display:grid; gap:6px; min-width:0; }
.person-form { gap:16px; }
p { margin:0; color:var(--aira-text-secondary); font-size:.85rem; line-height:1.6; }
p[role="alert"] { color:#b42318; }
.account { padding-top:14px; border-top:1px solid #e4eaf3; }
.matches { background:#f3f7fc; border-radius:9px; padding:12px; gap:10px; }
.match, .actions { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; overflow-wrap:anywhere; }
.actions { justify-content:flex-end; }
</style>
