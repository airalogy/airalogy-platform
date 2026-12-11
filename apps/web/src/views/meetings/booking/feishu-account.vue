<script setup lang="ts">
import { useI18n } from "vue-i18n"
import { account, connect, disconnect, type FeishuAccount } from "./feishu"

const props = defineProps<{ lab: string, locked?: boolean }>()
const emit = defineEmits<{ available: [value: boolean], ready: [value: boolean] }>()
const status = ref<FeishuAccount>()
const pending = ref(false)
const error = ref("")
let controller: AbortController | undefined
const { t } = useI18n()
let generation = 0
async function load() {
  const n = ++generation
  status.value = undefined
  emit("available", false)
  emit("ready", false)
  if (!props.lab)
    return
  try {
    const result = await account(props.lab)
    if (n === generation) {
      status.value = result
      emit("available", result.enabled)
      emit("ready", result.enabled && result.connected)
    }
  }
  catch { /* Guests and disabled installations can still use manual bookings. */ }
}
watch(() => props.lab, () => {
  controller?.abort()
  void load()
}, { immediate: true })
onBeforeUnmount(() => {
  generation++
  controller?.abort()
})
async function update(remove: boolean) {
  if (pending.value)
    return
  error.value = ""
  pending.value = true
  controller = new AbortController()
  try {
    if (remove)
      await disconnect(props.lab)
    else await connect(props.lab, controller.signal)
    await load()
  }
  catch (e) {
    error.value = (e as Error).message === "popup" ? "popup" : "connectionError"
  }
  finally { pending.value = false }
}
</script>

<template>
  <div v-if="status?.enabled" class="account" data-testid="feishu-account">
    <span>{{ status.connected ? t("page.booking.account", { name: status.name }) : t("page.booking.connectHint") }}</span>
    <button type="button" :disabled="pending || locked" @click="update(!!status.connected)">
      {{ t(status.connected ? "page.booking.disconnect" : "page.booking.connect") }}
    </button>
    <button v-if="pending" type="button" @click="controller?.abort()">
      {{ t("common.cancel") }}
    </button>
    <small v-if="pending" role="status">{{ t("page.booking.waitAuth") }}</small>
    <small v-if="error" role="alert">{{ t(`page.booking.${error}`) }}</small>
  </div>
</template>

<style scoped>
.account{display:flex;align-items:center;flex-wrap:wrap;gap:.6rem;color:#314866}.account button{background:white;color:#164c92;border:1px solid #95b4da;border-radius:6px;padding:.45rem .7rem}.account small{flex-basis:100%}
</style>
