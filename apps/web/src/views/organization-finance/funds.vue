<script setup lang="ts">
import type { FinanceWorkspace, RunCommand } from "@/service/api/organization-finance"
import { useFinanceText } from "@/service/api/organization-finance"
import { money, toFen } from "@/service/api/project-operations"
import { localDocumentDate } from "@/utils/documentBrowse"

const props = defineProps<{ data: FinanceWorkspace, run: RunCommand }>()
const tr = useFinanceText()
const finance = computed(() => ["finance", "both"].includes(props.data.role ?? ""))
const name = ref("")
const budget = ref("")
const manager = ref("")
const deadline = ref("")
const active = ref("")
const amount = ref("")
const day = ref(localDocumentDate())
const reference = ref("")
const error = ref("")
async function create() {
  try {
    if (
      await props.run("/funds", {
        name: name.value,
        budget: toFen(budget.value),
        deadline: deadline.value || null,
        manager_id: manager.value || null,
      })
    ) {
      name.value = ""
      budget.value = ""
      deadline.value = ""
      manager.value = ""
    }
  }
  catch {
    error.value = tr("amountError")
  }
}
async function receive(id: string) {
  try {
    if (
      await props.run(`/funds/${id}/receipts`, {
        amount: toFen(amount.value),
        day: day.value,
        reference: reference.value,
      })
    ) {
      active.value = ""
    }
  }
  catch {
    error.value = tr("amountError")
  }
}
function startReceipt(id: string) {
  active.value = id
  reference.value = ""
  amount.value = ""
}
</script>

<template>
  <section class="ops-panel">
    <h3>{{ tr("funds") }}</h3>
    <details v-if="finance">
      <summary>{{ tr("newFund") }}</summary>
      <form class="ops-grid" @submit.prevent="create">
        <label>{{ tr("fund") }}<input v-model.trim="name" required></label>
        <label>{{ tr("budget") }}<input v-model="budget" type="number" required min="0" step=".01"></label>
        <label>{{ tr("deadline") }}<input v-model="deadline" type="date"></label>
        <label>{{ tr("fundManager")
        }}<select v-model="manager"><option value="">{{ tr("none") }}</option><option v-for="m in data.members" :key="m.id" :value="m.id">{{
          m.name
        }}</option></select></label>
        <button>{{ tr("save") }}</button>
      </form>
    </details>
    <p v-if="!data.funds.length">
      {{ tr("empty") }}
    </p>
    <article v-for="f in data.funds" :key="f.id" class="ops-panel">
      <h4>{{ f.name }}</h4>
      <template v-if="f.budget != null">
        <p v-if="f.deadline">
          {{ tr("deadline") }} {{ f.deadline }}
        </p>
        <dl class="ops-grid">
          <div
            v-for="k in [
              'budget',
              'received',
              'paid',
              'committed',
              'available_budget',
              'available_cash',
            ] as const"
            :key="k"
          >
            <dt>{{ tr(k) }}</dt><dd>{{ money(f[k] ?? 0) }}</dd>
          </div>
        </dl>
        <details v-if="f.receipts?.length">
          <summary>{{ tr("receipts") }}</summary><p v-for="r in f.receipts" :key="r.reference">
            {{ r.day }} · {{ money(r.amount) }} · {{ r.reference }}
          </p>
        </details>
        <button
          v-if="finance && active !== f.id"
          @click="startReceipt(f.id)"
        >
          {{ tr("receipt") }}
        </button>
        <form v-if="finance && active === f.id" class="ops-grid" @submit.prevent="receive(f.id)">
          <label>{{ tr("amount") }}<input v-model="amount" type="number" min=".01" step=".01" required></label>
          <label>{{ tr("bankDate") }}<input v-model="day" required type="date"></label>
          <label>{{ tr("bankRef") }}<input v-model.trim="reference" required></label>
          <button>{{ tr("confirm") }}</button>
        </form>
      </template>
    </article>
    <p v-if="error" role="alert">
      {{ error }}
    </p>
  </section>
</template>
