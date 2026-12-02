<script setup lang="ts">
import type { FinanceOverview, RunCommand } from "@/service/api/organization-finance"
import { useFinanceText } from "@/service/api/organization-finance"
import { money, toFen } from "@/service/api/project-operations"
import { localDocumentDate } from "@/utils/documentBrowse"

const props = defineProps<{ overview: FinanceOverview, canEdit: boolean, run: RunCommand }>()
const tr = useFinanceText()
const amount = ref("")
const day = ref(localDocumentDate())
const error = ref("")
const editing = ref(false)
const revision = ref(0)
function start() {
  revision.value = props.overview.revision
  amount.value = ""
  day.value = localDocumentDate()
  error.value = ""
  editing.value = true
}
async function save() {
  try {
    const raw = String(amount.value)
    const balance = raw.startsWith("-") ? -toFen(raw.slice(1)) : toFen(raw)
    if (await props.run("/bank-balance", { amount: balance, day: day.value, revision: revision.value }))
      editing.value = false
    else if (revision.value !== props.overview.revision)
      editing.value = false
  }
  catch {
    error.value = tr("amountError")
  }
}
</script>

<template>
  <section class="ops-panel" data-testid="finance-overview">
    <h3>{{ tr("overview") }}</h3>
    <dl class="ops-grid">
      <div><dt>{{ tr("bankBalance") }}</dt><dd>{{ money(overview.bank_balance) }}</dd></div>
      <div><dt>{{ tr("outstanding") }}</dt><dd>{{ money(overview.outstanding) }}</dd></div>
      <div><dt>{{ tr("estimatedAvailable") }}</dt><dd>{{ money(overview.available) }}</dd></div>
    </dl>
    <p v-if="overview.day">
      {{ tr("asOf") }} {{ overview.day }}
    </p>
    <p v-else>
      {{ tr("noBalance") }}
    </p>
    <p v-if="overview.day">
      {{ tr("laterReceipts") }} {{ money(overview.inflow_since) }} · {{ tr("laterPayments") }} {{ money(overview.outflow_since) }}
    </p>
    <p>{{ tr("balanceHelp") }}</p>
    <button v-if="canEdit && !editing" type="button" @click="start">
      {{ tr("recordBalance") }}
    </button>
    <form v-if="canEdit && editing" class="ops-grid" @submit.prevent="save">
      <label>{{ tr("asOf") }}<input v-model="day" required type="date" :min="overview.day || undefined" :max="localDocumentDate()"></label>
      <label>{{ tr("bankBalance") }}<input v-model="amount" required type="number" step=".01"></label>
      <button>{{ tr("save") }}</button>
      <button type="button" @click="editing = false">
        {{ tr("cancelEdit") }}
      </button>
      <p v-if="error" role="alert">
        {{ error }}
      </p>
    </form>
  </section>
</template>
