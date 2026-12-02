<script setup lang="ts">
import type { Claim, FinanceWorkspace, RunCommand } from "@/service/api/organization-finance"
import { fetchBlobContent } from "@/service/api/common"
import {
  financeUrl,
  paymentState,
  saveBlob,
  useFinanceText,
} from "@/service/api/organization-finance"
import { money, toFen } from "@/service/api/project-operations"
import { localDocumentDate } from "@/utils/documentBrowse"

const props = defineProps<{ org: string, data: FinanceWorkspace, run: RunCommand }>()
const tr = useFinanceText()
const filter = ref("")
const search = ref("")
const selected = ref("")
const reason = ref("")
const voucher = ref("")
const day = ref(localDocumentDate())
const amounts = ref<Record<string, string>>({})
const status = ref("")
const claims = computed(() =>
  props.data.claims.filter(
    c =>
      (!filter.value || [c.status, paymentState(c)].includes(filter.value))
      && [c.title, c.applicant_name, c.supplier, c.id, c.number, ...c.lines.map(l => l.invoice)].some(v =>
        v?.toLowerCase().includes(search.value.toLowerCase()),
      ),
  ),
)
const current = computed(() => claims.value.find(c => c.id === selected.value))
watch(current, (c) => {
  reason.value = ""
  voucher.value = ""
  status.value = ""
  amounts.value = Object.fromEntries(
    (c?.lines ?? []).map(l => [l.id, (l.requested / 100).toFixed(2)]),
  )
})
const finance = computed(() => ["finance", "both"].includes(props.data.role ?? ""))
function canReview(c: Claim) {
  if (c.applicant === props.data.user_id)
    return false
  return c.status === "submitted"
    ? ["approver", "both"].includes(props.data.role ?? "")
    : c.status === "review" && finance.value
}
async function review(action: string) {
  if (!current.value)
    return
  try {
    const approved
      = action === "verify"
        ? Object.fromEntries(Object.entries(amounts.value).map(([id, n]) => [id, toFen(n)]))
        : null
    await props.run(`/claims/${current.value.id}/review`, {
      action,
      reason: reason.value,
      amounts: approved,
    })
  }
  catch {
    status.value = tr("amountError")
  }
}
async function download(id: string, name: string) {
  try {
    saveBlob(await fetchBlobContent(financeUrl(props.org, `/files/${id}`)), name)
  }
  catch {
    status.value = tr("failedRequest")
  }
}
</script>

<template>
  <section class="ops-panel">
    <h3>{{ tr("claims") }}</h3>
    <div class="ops-grid">
      <label>{{ tr("search") }}<input v-model.trim="search" type="search"></label>
      <label>{{ tr("state")
      }}<select v-model="filter"><option value="">{{ tr("all") }}</option><option
        v-for="s in [
          'submitted',
          'review',
          'due',
          'processing',
          'partial',
          'paid',
          'rejected',
          'withdrawn',
          'archived',
        ]"
        :key="s"
        :value="s"
      >{{ tr(s) }}</option></select></label>
    </div>
    <p v-if="!claims.length">
      {{ tr("empty") }}
    </p>
    <div v-for="c in claims" :key="c.id" class="ops-line">
      <button type="button" @click="selected = selected === c.id ? '' : c.id">
        {{ c.title }}
      </button>
      {{ c.supplier || c.applicant_name }} ·
      {{ money(c.lines.reduce((n, l) => n + l.requested, 0)) }} · {{ tr(paymentState(c)) }}
      <span v-if="c.voucher">{{ tr("booked") }}</span><span v-if="c.status === 'archived'">{{ tr("archived") }}</span>
    </div>
    <article v-if="current" class="ops-panel">
      <h3>{{ current.title }}</h3>
      <p>
        {{ tr("claimNumber") }} {{ current.number }} · {{ current.applicant_name }} ·
        {{ new Date(current.created_at).toLocaleDateString() }}
      </p>
      <p v-if="current.voucher">
        {{ tr("voucher") }} {{ current.voucher }} · {{ current.booked_on }}
      </p>
      <div v-for="l in current.lines" :key="l.id" class="ops-panel">
        <strong>{{ l.title }}</strong> · {{ l.day }} · {{ tr(l.category) }} ·
        {{ l.project || tr("orgExpense") }}
        <span v-if="l.fund_id"> · {{ data.funds.find(f => f.id === l.fund_id)?.name }}</span>
        <p>
          {{ tr("requested") }} {{ money(l.requested) }} · {{ tr("approved") }}
          {{ money(l.approved) }} · {{ tr("paid") }} {{ money(l.paid) }}
        </p>
        <p v-if="l.invoice">
          {{ tr("invoice") }} {{ l.invoice }}
        </p>
        <label v-if="current.status === 'review' && canReview(current)">{{ tr("approved") }}
          <input v-model="amounts[l.id]" type="number" min="0" step=".01" :max="l.requested / 100"></label>
      </div>
      <button v-for="f in current.files" :key="f.id" type="button" @click="download(f.id, f.name)">
        {{ f.name }}
      </button>
      <ol>
        <li v-for="e in current.history" :key="e.at + e.action">
          {{ new Date(e.at).toLocaleString() }} · {{ e.actor }} · {{ tr(e.action) }} {{ e.reason }}
        </li>
      </ol>
      <div v-if="canReview(current)" class="ops-line">
        <label>{{ tr("reason") }} <input v-model.trim="reason"></label>
        <button @click="review(current.status === 'submitted' ? 'approve' : 'verify')">
          {{ tr(current.status === "submitted" ? "approve" : "verify") }}
        </button>
        <button :disabled="!reason" @click="review('reject')">
          {{ tr("reject") }}
        </button>
      </div>
      <button
        v-if="
          current.applicant === data.user_id && ['submitted', 'review'].includes(current.status)
        "
        @click="review('withdraw')"
      >
        {{ tr("withdraw") }}
      </button>
      <form
        v-if="finance && current.status === 'approved' && !current.voucher"
        class="ops-line"
        @submit.prevent="run(`/claims/${current.id}/booking`, { day, voucher })"
      >
        <label>{{ tr("bookDate") }} <input v-model="day" required type="date"></label><label>{{ tr("voucher") }} <input v-model.trim="voucher" required></label>
        <button>{{ tr("book") }}</button>
      </form>
      <button
        v-if="
          finance
            && current.voucher
            && current.status === 'approved'
            && paymentState(current) === 'paid'
        "
        @click="run(`/claims/${current.id}/archive`, {})"
      >
        {{ tr("archive") }}
      </button>
      <p v-if="status" role="alert">
        {{ status }}
      </p>
    </article>
  </section>
</template>
