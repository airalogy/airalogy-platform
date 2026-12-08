<template>
  <settings-card
    v-if="state && (recipientOnly ? pending?.is_recipient : state.can_start || pending?.is_recipient)"
    :title="$t('page.labs.settingsPage.dangerTitle')" is-danger class="mt-6"
  >
    <details :open="Boolean(pending)">
      <summary class="cursor-pointer font-semibold">
        {{ $t("page.ownership.title") }}
      </summary>
      <div class="mt-3 max-w-xl flex flex-col gap-3">
        <p>{{ $t("page.ownership.effect") }}</p>
        <template v-if="pending">
          <p>{{ $t("page.ownership.request", { from: pending.previous_owner, to: pending.successor, until: dateTime(pending.expires_at) }) }}</p>
          <p v-if="pending.recovery">
            {{ $t("page.ownership.hostRecovery") }}
          </p>
        </template>
        <template v-else-if="state.can_start">
          <label v-if="options.length">
            {{ $t("page.ownership.successor") }}
            <n-select v-model:value="successor" :options="options" :disabled="busy" filterable data-testid="ownership-successor" />
          </label>
          <p v-else>
            {{ $t("page.ownership.noManager") }}
          </p>
        </template>
        <template v-if="pending?.is_recipient || (!pending && state.can_start && options.length)">
          <label>
            {{ $t("page.ownership.yourPassword") }}
            <n-input v-model:value="password" type="password" autocomplete="current-password" :disabled="busy" data-testid="ownership-password" />
          </label>
          <n-button type="error" secondary :disabled="!password || (!pending && !successor)" :loading="busy" @click="submit">
            {{ pending ? $t("page.ownership.accept") : $t("page.ownership.start") }}
          </n-button>
        </template>
        <n-button v-if="pending" :disabled="busy" @click="cancel">
          {{ pending.is_recipient ? $t("page.ownership.decline") : $t("page.ownership.cancel") }}
        </n-button>
        <template v-if="history.length">
          <h4>{{ $t("page.ownership.history") }}</h4>
          <ul>
            <li v-for="item in history" :key="item.id">
              {{ dateTime(item.closed_at || item.expires_at) }} · {{ item.previous_owner }} → {{ item.successor }} · {{ $t(`page.ownership.${item.status}`) }}
            </li>
          </ul>
        </template>
      </div>
    </details>
  </settings-card>
</template>

<script setup lang="ts">
import { SettingsCard } from "@/components/common/settings"
import { acceptOwnership, cancelOwnership, getOwnership, proposeOwnership } from "@/service/api/organization-ownership"
import { useAuthStore } from "@/store/modules/auth"
import { useMessage } from "naive-ui"
import { useI18n } from "vue-i18n"

defineProps<{ recipientOnly?: boolean }>()

const { t, locale } = useI18n()
const auth = useAuthStore()
const message = useMessage()
const state = ref<NonNullable<Awaited<ReturnType<typeof getOwnership>>["data"]>>()
const successor = ref<string | null>(null)
const password = ref("")
const busy = ref(false)
const pending = computed(() => state.value?.transfers.find(row => row.status === "pending"))
const history = computed(() => state.value?.transfers.filter(row => row.status !== "pending") || [])
const options = computed(() => state.value?.candidates.map(row => ({ value: row.id, label: `${row.name} (@${row.username})` })) || [])

function dateTime(value: string) {
  return new Date(value).toLocaleString(locale.value)
}

async function reload() {
  const { data } = await getOwnership()
  state.value = data || undefined
}

async function submit() {
  if (busy.value)
    return
  const current = pending.value
  if (!current && !successor.value)
    return
  busy.value = true
  try {
    const { error } = current
      ? await acceptOwnership(current.id, password.value)
      : await proposeOwnership(successor.value!, password.value)
    if (!error && current) {
      message.success(t("page.ownership.signInAgain"))
      await auth.resetStore()
    }
    else {
      await reload()
    }
  }
  finally {
    password.value = ""
    busy.value = false
  }
}

async function cancel() {
  if (!pending.value || busy.value)
    return
  busy.value = true
  try {
    await cancelOwnership(pending.value.id)
    password.value = ""
    await reload()
  }
  finally {
    busy.value = false
  }
}

onMounted(reload)
</script>
