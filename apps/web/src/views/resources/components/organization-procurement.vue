<script setup lang="ts">
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { templateError } from "@/service/api/document-templates"
import { documentRequest } from "@/service/api/research-documents"
import { useI18n } from "vue-i18n"

interface Purchase {
  id: string
  responsible_unit_id?: number | null
  applicant: string
  handler?: string
  applicant_name?: string
  handler_name?: string
  state: "requested" | "claimed" | "ordered" | "received" | "cancelled"
  revision: number
  item: string
  quantity: string
  purpose: string
  needed_on?: string
}
const props = defineProps<{ labId: string, unitId?: number, descendants?: boolean }>()
const units = useUnitWorkspace()
const canApply = computed(() => !props.unitId || units.directory.get(props.unitId)?.assignable)
const { t } = useI18n()
const endpoint = computed(() => `/organization-procurement/${props.labId}`)
const ledger = ref<{ manager: boolean, user_id: string, items: Purchase[] }>()
const expanded = ref(props.unitId !== undefined)
const showForm = ref(false)
const busy = ref(false)
const error = ref("")
const emptyForm = () => ({ id: crypto.randomUUID(), responsible_unit_id: props.unitId || null as number | null, item: "", quantity: "", purpose: "", needed_on: "" })
const form = ref(emptyForm())
let loadId = 0
async function load() {
  const ticket = ++loadId
  try {
    const result = await documentRequest<NonNullable<typeof ledger.value>>({ url: endpoint.value, params: { unit_id: props.unitId, include_descendants: props.descendants } })
    if (ticket === loadId) {
      ledger.value = result
      error.value = ""
    }
  }
  catch (e) {
    if (ticket === loadId)
      error.value = templateError(e, t("page.projectWork.failed"))
  }
}
watch(
  [() => props.labId, expanded],
  () => {
    ledger.value = undefined
    if (expanded.value)
      void load()
  },
  { immediate: true },
)
async function update(row?: Purchase, action?: string) {
  if (busy.value)
    return
  busy.value = true
  try {
    await documentRequest({
      url: row ? `${endpoint.value}/${row.id}` : endpoint.value,
      method: "POST",
      data: row
        ? { action, revision: row.revision, request_id: crypto.randomUUID() }
        : { ...form.value, needed_on: form.value.needed_on || null },
    })
    if (!row) {
      form.value = emptyForm()
      showForm.value = false
    }
    await load()
  }
  catch (e) {
    const detail = templateError(e, t("page.projectWork.failed"))
    await load()
    error.value = detail
  }
  finally {
    busy.value = false
  }
}
function actions(row: Purchase) {
  if (row.state === "requested")
    return row.applicant === ledger.value?.user_id || ledger.value?.manager ? ["claim", "cancel"] : ["claim"]
  if (row.handler !== ledger.value?.user_id && !ledger.value?.manager)
    return []
  if (row.state === "claimed")
    return ["order", "release"]
  return row.state === "ordered" ? ["receive"] : []
}
</script>

<template>
  <section class="mb-4 border border-gray-200 rounded-lg p-4" data-testid="procurement">
    <button
      class="text-lg text-primary font-semibold"
      type="button"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      {{ t("page.workPlanning.purchase") }} {{ expanded ? "▴" : "▾" }}
    </button>
    <div v-if="expanded">
      <p>{{ t("page.workPlanning.purchaseHint") }}</p>
      <n-alert v-if="error" type="error">
        {{ error }} <button @click="load">
          {{ t("page.projectWork.reload") }}
        </button>
      </n-alert>
      <n-button v-if="canApply" size="small" @click="showForm = !showForm">
        {{ t("page.workPlanning.purchaseNew") }}
      </n-button>
      <form v-if="showForm" class="grid my-3 gap-3 sm:grid-cols-2" @submit.prevent="update()">
        <label v-if="units.labId === labId && units.units.length && unitId === undefined">{{ t("page.labs.access.unitOwner") }}
          <n-select v-model:value="form.responsible_unit_id" :options="units.choices" clearable filterable :placeholder="units.label(0)" />
        </label>
        <label>{{ t("page.workPlanning.item") }}<n-input v-model:value="form.item" :maxlength="200" /></label>
        <label>{{ t("page.workPlanning.quantity") }}<n-input v-model:value="form.quantity" :maxlength="100" /></label>
        <label>{{ t("page.workPlanning.purpose") }}<n-input v-model:value="form.purpose" :maxlength="2000" /></label>
        <label>{{ t("page.workPlanning.needed") }} <input v-model="form.needed_on" type="date"></label>
        <n-button
          attr-type="submit"
          type="primary"
          :loading="busy"
          :disabled="!form.item.trim() || !form.quantity.trim()"
        >
          {{ t("page.workPlanning.apply") }}
        </n-button>
      </form>
      <p v-if="ledger && !ledger.items.length">
        {{ t("page.workPlanning.empty") }}
      </p>
      <article
        v-for="row in ledger?.items"
        :key="row.id"
        class="mt-3 flex flex-wrap items-center justify-between gap-3 border-t pt-3"
      >
        <div>
          <div v-if="row.responsible_unit_id" class="aira-type-meta">{{ units.label(row.responsible_unit_id) }}</div>
          <strong>{{ row.item }} · {{ row.quantity }}</strong>
          <n-tag size="small">
            {{ t(`page.workPlanning.${row.state}`) }}
          </n-tag>
          <p class="m-0">
            {{ t("page.workPlanning.requester") }} · {{ row.applicant_name }}
            <span v-if="row.handler_name">
              / {{ t("page.workPlanning.handler") }} · {{ row.handler_name }}</span>
            <time>{{ row.needed_on }}</time>
          </p>
          <p v-if="row.purpose" class="m-0">
            {{ row.purpose }}
          </p>
        </div>
        <div class="flex gap-2">
          <n-button
            v-for="action in actions(row)"
            :key="action"
            size="small"
            :disabled="busy"
            @click="update(row, action)"
          >
            {{ t(`page.workPlanning.${action}`) }}
          </n-button>
        </div>
      </article>
    </div>
  </section>
</template>
