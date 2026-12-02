<script setup lang="ts">
import type { FinanceWorkspace, RunCommand } from "@/service/api/organization-finance"
import { useFinanceText } from "@/service/api/organization-finance"
import { toFen } from "@/service/api/project-operations"
import { localDocumentDate } from "@/utils/documentBrowse"

const props = defineProps<{ data: FinanceWorkspace, run: RunCommand }>()
const tr = useFinanceText()
const title = ref("")
const kind = ref("employee")
const supplier = ref("")
const files = ref<File[]>([])
const fileInput = ref<HTMLInputElement>()
function expense() {
  return {
    title: "",
    day: localDocumentDate(),
    category: "other",
    amount: "",
    project_id: "",
    fund_id: "",
    invoice: "",
  }
}
const lines = ref([expense()])
const error = ref("")
async function submit() {
  error.value = ""
  try {
    const ok = await props.run(
      "/claims",
      {
        title: title.value,
        supplier: kind.value === "employee" ? null : supplier.value,
        lines: lines.value.map(l => ({
          ...l,
          amount: toFen(l.amount),
          project_id: l.project_id || null,
          fund_id: l.fund_id || null,
        })),
      },
      files.value,
    )
    if (ok) {
      title.value = ""
      supplier.value = ""
      lines.value = [expense()]
      files.value = []
      if (fileInput.value)
        fileInput.value.value = ""
    }
  }
  catch {
    error.value = tr("amountError")
  }
}
</script>

<template>
  <form class="ops-panel" @submit.prevent="submit">
    <h3>{{ tr("newClaim") }}</h3>
    <div class="ops-grid">
      <label>{{ tr("kind")
      }}<select v-model="kind"><option value="employee">{{ tr("employee") }}</option><option value="supplier">{{ tr("supplier") }}</option></select></label>
      <label v-if="kind === 'supplier'">{{ tr("payee") }}<input v-model.trim="supplier" required maxlength="255"></label>
      <label>{{ tr("purpose") }}<input v-model.trim="title" required maxlength="255"></label>
    </div>
    <fieldset v-for="(line, i) in lines" :key="i" class="ops-panel">
      <legend>{{ tr("expense") }} {{ i + 1 }}</legend>
      <div class="ops-grid">
        <label>{{ tr("description") }}<input v-model.trim="line.title" required maxlength="255"></label>
        <label>{{ tr("day") }}<input v-model="line.day" required type="date"></label>
        <label>{{ tr("amount")
        }}<input v-model="line.amount" required type="number" step=".01" min=".01"></label>
        <label>{{ tr("category")
        }}<select v-model="line.category"><option
          v-for="c in ['material', 'travel', 'subcontract', 'labor', 'cloud', 'other']"
          :key="c"
          :value="c"
        >{{ tr(c) }}</option></select></label>
        <label>{{ tr("project")
        }}<select v-model="line.project_id"><option value="">{{ tr("orgExpense") }}</option><option v-for="p in data.projects" :key="p.id" :value="p.id">{{
          p.name
        }}</option></select></label>
        <label>{{ tr("fund")
        }}<select v-model="line.fund_id"><option value="">{{ tr("none") }}</option><option v-for="f in data.funds" :key="f.id" :value="f.id">{{ f.name }}</option></select></label>
        <label>{{ tr("invoice") }}<input v-model.trim="line.invoice" maxlength="120"></label>
      </div>
      <button v-if="lines.length > 1" type="button" @click="lines.splice(i, 1)">
        {{ tr("remove") }}
      </button>
    </fieldset>
    <button type="button" @click="lines.push(expense())">
      {{ tr("addLine") }}
    </button>
    <label class="ops-line">{{ tr("files") }}
      <input
        ref="fileInput"
        type="file"
        multiple
        @change="files = Array.from(($event.target as HTMLInputElement).files ?? [])"
      ></label>
    <button type="submit">
      {{ tr("submit") }}
    </button>
    <p v-if="error" role="alert">
      {{ error }}
    </p>
  </form>
</template>
