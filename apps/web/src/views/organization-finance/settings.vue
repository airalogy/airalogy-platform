<script setup lang="ts">
import type { FinanceSettings } from "@/service/api/organization-finance"
import {
  errorDetail,
  financeCommands,
  readFinance,
  useFinanceText,
} from "@/service/api/organization-finance"

const props = defineProps<{ orgId: string }>()
const tr = useFinanceText()
const config = ref<FinanceSettings>()
const busy = ref(false)
const message = ref("")
const commands = computed(() => financeCommands(props.orgId))
async function load() {
  const org = props.orgId
  try {
    const data = await readFinance<FinanceSettings>(org, "/settings")
    if (org === props.orgId)
      config.value = data
  }
  catch (error) {
    message.value = errorDetail(error, tr("failedRequest"))
  }
}
watch(
  () => props.orgId,
  () => {
    config.value = undefined
    message.value = ""
    void load()
  },
  { immediate: true },
)
async function save() {
  if (busy.value || !config.value)
    return
  busy.value = true
  try {
    const { enabled, roles, revision } = config.value
    const current = config.value.people
    await commands.value(
      "/settings",
      {
        enabled,
        revision,
        overview_viewers: config.value.overview_viewers,
        roles: config.value.can_manage_grants
          ? Object.fromEntries(
            Object.entries(roles).filter(([id, role]) => role && current.some(p => p.id === id)),
          )
          : roles,
      },
      undefined,
      "PUT",
    )
    await load()
    window.dispatchEvent(new Event("operations-settings-changed"))
    message.value = tr("saved")
  }
  catch (error) {
    message.value = errorDetail(error, tr("failedRequest"))
    await load()
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="ops ops-panel" data-testid="finance-settings">
    <h2>{{ tr("title") }}</h2>
    <form v-if="config" @submit.prevent="save">
      <label><input v-model="config.enabled" type="checkbox"> {{ tr("enable") }}</label>
      <template v-if="config.enabled">
        <p>{{ tr("roleHelp") }}</p>
        <p>{{ tr("grantsHelp") }}</p>
        <div v-for="person in config.people" :key="person.id" class="ops-line">
          <label>{{ person.name }}
            <select v-model="config.roles[person.id]" :disabled="!config.can_manage_grants">
              <option :value="undefined">{{ tr("member") }}</option>
              <option v-for="role in ['approver', 'finance', 'both']" :key="role" :value="role">{{
                tr(role)
              }}</option>
            </select></label>
          <label>
            <input v-model="config.overview_viewers" :aria-label="[person.name, tr('delegateOverview')].join(' · ')" :disabled="!config.can_manage_grants" type="checkbox" :value="person.id">
            {{ tr("delegateOverview") }}
          </label>
          <span v-if="config.owner_ids.includes(person.id) || ['finance', 'both'].includes(config.roles[person.id])">
            {{ tr("inheritedOverview") }}
          </span>
        </div>
      </template>
      <button type="submit" :disabled="busy">
        {{ tr("save") }}
      </button>
    </form>
    <p role="status">
      {{ message }}
    </p>
  </section>
</template>

<style src="../project-operations/operations.css"></style>
