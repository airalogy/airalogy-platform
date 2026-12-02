<script setup lang="ts">
import type { FinanceWorkspace, RunCommand } from "@/service/api/organization-finance"
import { remaining, useFinanceText } from "@/service/api/organization-finance"
import { money, toFen } from "@/service/api/project-operations"
import { localDocumentDate } from "@/utils/documentBrowse"

const props = defineProps<{ data: FinanceWorkspace, run: RunCommand }>()
const tr = useFinanceText()
const csvInput = ref<HTMLInputElement>()
const bookingFile = ref<File>()
async function importBookings() {
  if (bookingFile.value && await props.run("/bookings/import", {}, [bookingFile.value])) {
    bookingFile.value = undefined
    if (csvInput.value)
      csvInput.value.value = ""
  }
}
const cashier = computed(() => ["finance", "both"].includes(props.data.role ?? ""))
const due = computed(() =>
  props.data.claims
    .filter(c => c.status === "approved")
    .flatMap(c =>
      c.lines
        .filter(l => remaining(l) > 0 && !l.processing)
        .map(l => ({
          line: l,
          claim: c,
          payee: c.supplier ? `s:${c.supplier}` : `u:${c.applicant}`,
          name: c.supplier || c.applicant_name,
        })),
    ),
)
const totals = computed(() => {
  const balance = { due: 0, processing: 0, paid: 0 }
  for (const claim of props.data.claims) {
    for (const line of claim.lines) {
      balance.due += remaining(line)
      balance.processing += line.processing
      balance.paid += line.paid
    }
  }
  return balance
})
const payees = computed(() => new Map(due.value.map(d => [d.payee, d.name])))
const payee = ref("")
const chosen = ref<Record<string, string>>({})
watch(payee, () => {
  chosen.value = {}
})
const lines = computed(() => due.value.filter(d => d.payee === payee.value))
const total = computed(() =>
  Object.values(chosen.value).reduce((sum, value) => {
    try {
      return sum + toFen(value)
    }
    catch {
      return sum
    }
  }, 0),
)
const reference = ref("")
const day = ref(localDocumentDate())
const paymentId = ref("")
const outcome = ref("paid")
const error = ref("")
const claimNames = computed(() => new Map(props.data.claims.map(c => [c.id, c])))
function select(id: string, amount: number, checked: boolean) {
  if (checked)
    chosen.value[id] = (amount / 100).toFixed(2)
  else delete chosen.value[id]
}
async function prepare() {
  try {
    const amounts = Object.fromEntries(
      Object.entries(chosen.value).map(([id, n]) => [id, toFen(n)]),
    )
    if (await props.run("/payments", { amounts }))
      chosen.value = {}
  }
  catch {
    error.value = tr("amountError")
  }
}
async function settle(id: string) {
  if (
    await props.run(`/payments/${id}/result`, {
      reference: reference.value,
      day: day.value,
      status: outcome.value,
    })
  ) {
    paymentId.value = ""
  }
}
function startReconciliation(id: string) {
  paymentId.value = id
  reference.value = ""
  outcome.value = "paid"
}
</script>

<template>
  <dl class="ops-grid">
    <div v-for="(value, key) in totals" :key="key">
      <dt>{{ tr(key) }}</dt><dd>{{ money(value) }}</dd>
    </div>
  </dl>
  <section v-if="cashier" class="ops-panel">
    <h3>{{ tr("dueQueue") }}</h3>
    <p v-if="!due.length">
      {{ tr("noDue") }}
    </p>
    <form v-else @submit.prevent="prepare">
      <label>{{ tr("payee") }}
        <select v-model="payee" required><option value="">{{ tr("choose") }}</option><option v-for="[id, name] in payees" :key="id" :value="id">{{ name }}</option></select></label>
      <div v-for="{ line, claim } in lines" :key="line.id" class="ops-line">
        <label><input
                 type="checkbox"
                 :checked="line.id in chosen"
                 @change="select(line.id, remaining(line), ($event.target as HTMLInputElement).checked)"
               >
          {{ claim.title }} / {{ line.title }} · {{ money(remaining(line)) }}</label>
        <label v-if="line.id in chosen">{{ tr("thisPayment") }}
          <input
            v-model="chosen[line.id]"
            required
            type="number"
            min=".01"
            step=".01"
            :max="remaining(line) / 100"
          ></label>
      </div>
      <button :disabled="!total">
        {{ tr("prepare") }} · {{ money(total) }}
      </button>
      <p v-if="error" role="alert">
        {{ error }}
      </p>
    </form>
  </section>
  <section class="ops-panel">
    <h3>{{ tr("payments") }}</h3>
    <p v-if="!data.payments.length">
      {{ tr("empty") }}
    </p>
    <details v-for="p in data.payments" :key="p.id">
      <summary>
        {{ tr(p.status) }} ·
        {{
          claimNames.get(p.allocations[0]?.claim_id)?.supplier
            || claimNames.get(p.allocations[0]?.claim_id)?.applicant_name
        }}
        · {{ money(p.allocations.reduce((n, a) => n + a.amount, 0)) }} ·
        {{ p.day || p.id.slice(0, 8) }}
      </summary>
      <p>
        {{ tr("paymentNumber") }} {{ p.number }}
        <span v-if="p.reference"> · {{ tr("bankRef") }} {{ p.reference }}</span>
      </p>
      <p v-for="a in p.allocations" :key="a.line_id">
        {{ claimNames.get(a.claim_id)?.title }} ·
        {{ claimNames.get(a.claim_id)?.lines.find(l => l.id === a.line_id)?.title }} ·
        {{ claimNames.get(a.claim_id)?.number }} · {{ money(a.amount) }}
      </p>
      <p v-for="e in p.history" :key="e.at + e.action">
        {{ new Date(e.at).toLocaleString() }} · {{ e.actor }} · {{ tr(e.action) }} {{ e.reason }}
      </p>
      <button
        v-if="cashier && p.status === 'processing' && paymentId !== p.id"
        @click="startReconciliation(p.id)"
      >
        {{ tr("reconcile") }}
      </button>
      <form
        v-if="cashier && p.status === 'processing' && paymentId === p.id"
        class="ops-grid"
        @submit.prevent="settle(p.id)"
      >
        <label>{{ tr("result")
        }}<select v-model="outcome"><option value="paid">{{ tr("bankSuccess") }}</option><option value="failed">{{ tr("bankFailed") }}</option></select></label>
        <label>{{ tr("bankDate") }}<input v-model="day" required type="date"></label>
        <label>{{ tr(outcome === "paid" ? "bankRef" : "reason")
        }}<input v-model.trim="reference" required></label>
        <button>{{ tr("confirm") }}</button>
      </form>
    </details>
  </section>
  <details v-if="cashier" class="ops-panel">
    <summary>{{ tr("importBookings") }}</summary>
    <form class="ops-line" @submit.prevent="importBookings">
      <label>{{ tr("returnCsv") }} <input ref="csvInput" type="file" accept=".csv" required @change="bookingFile = ($event.target as HTMLInputElement).files?.[0]"></label>
      <button :disabled="!bookingFile">
        {{ tr("confirm") }}
      </button>
    </form>
  </details>
</template>
