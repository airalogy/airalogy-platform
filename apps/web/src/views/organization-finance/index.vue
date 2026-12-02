<script setup lang="ts">
import type { FinanceWorkspace, RunCommand } from "@/service/api/organization-finance"
import { fetchBlobContent } from "@/service/api/common"
import {
  errorDetail,
  financeCommands,
  financeUrl,
  readFinance,
  saveBlob,
  useFinanceText,
} from "@/service/api/organization-finance"
import { useOrProvideLabInfoStore } from "../labs/hooks/useLabsInfoStore"
import ClaimForm from "./claim-form.vue"
import ClaimHistory from "./claim-history.vue"
import Funds from "./funds.vue"
import Overview from "./overview.vue"
import Payments from "./payments.vue"

const { labInfo } = useOrProvideLabInfoStore(null)
const tr = useFinanceText()
const org = computed(() => labInfo.value?.id || "")
const data = ref<FinanceWorkspace>()
const route = useRoute()
const page = ref("claims")
const busy = ref(false)
const message = ref("")
const commands = computed(() => financeCommands(org.value))
let sequence = 0
async function load() {
  const current = ++sequence
  if (!org.value)
    return
  try {
    const result = await readFinance<FinanceWorkspace>(org.value)
    if (current === sequence) {
      data.value = result
      if (page.value === "overview" && !result.overview)
        page.value = "claims"
    }
  }
  catch (error) {
    if (current === sequence) {
      data.value = undefined
      message.value = errorDetail(error, tr("unavailable"))
    }
  }
}
watch(
  org,
  () => {
    data.value = undefined
    message.value = ""
    page.value = route.query.view === "overview" ? "overview" : "claims"
    void load()
  },
  { immediate: true },
)
const run: RunCommand = async (path, payload, files) => {
  if (busy.value)
    return false
  busy.value = true
  message.value = ""
  try {
    await commands.value(path, payload, files)
    message.value = tr("saved")
    await load()
    return true
  }
  catch (error) {
    message.value = errorDetail(error, tr("failedRequest"))
    await load()
    return false
  }
  finally {
    busy.value = false
  }
}
async function download() {
  try {
    saveBlob(await fetchBlobContent(financeUrl(org.value, "/export")), "finance.zip")
  }
  catch (error) {
    message.value = errorDetail(error, tr("failedRequest"))
  }
}
</script>

<template>
  <main class="ops" data-testid="finance-workspace">
    <h2>{{ tr("title") }}</h2>
    <p v-if="message" role="status">
      {{ message }}
    </p>
    <button v-if="!data && message" @click="load">
      {{ tr("retry") }}
    </button>
    <template v-if="data">
      <nav class="ops-actions" :aria-label="tr('title')">
        <button v-if="data.overview" :aria-pressed="page === 'overview'" @click="page = 'overview'">
          {{ tr("overview") }}
        </button>
        <button
          v-for="key in ['claims', 'newClaim', 'payments', 'funds']"
          :key="key"
          :aria-pressed="page === key"
          @click="page = key"
        >
          {{ tr(key === "payments" && !data.role ? "myPayments" : key === "claims" && !data.role ? "myClaims" : key) }}
        </button>
        <button v-if="['finance', 'both'].includes(data.role ?? '')" @click="download">
          {{ tr("export") }}
        </button>
        <button @click="load">
          {{ tr("retry") }}
        </button>
      </nav>
      <fieldset :disabled="busy" class="finance-body">
        <overview v-if="page === 'overview' && data.overview" :overview="data.overview" :can-edit="data.role === 'finance' || data.role === 'both'" :run="run" />
        <claim-form v-if="page === 'newClaim'" :data="data" :run="run" />
        <claim-history v-if="page === 'claims'" :org="org" :data="data" :run="run" />
        <payments v-if="page === 'payments'" :data="data" :run="run" />
        <funds v-if="page === 'funds'" :data="data" :run="run" />
      </fieldset>
    </template>
  </main>
</template>

<style src="../project-operations/operations.css"></style>

<style scoped>
.finance-body {
  min-width: 0;
  border: 0;
  padding: 0;
}
button[aria-pressed="true"] {
  color: #175cd3;
  border-color: currentColor;
}
</style>
