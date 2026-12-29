<script setup lang="ts">
import type { ContextUsage } from "./context-window"
import { useI18n } from "vue-i18n"

const props = defineProps<{ usage?: ContextUsage, model?: string }>()
const { locale } = useI18n()
const say = (zh: string, en: string) => locale.value.startsWith("zh") ? zh : en
const trigger = ref<HTMLButtonElement>()
const pinned = ref(false)
const hover = ref(false)
const focused = ref(false)
const open = computed(() => pinned.value || hover.value || focused.value)
const ratio = computed(() => {
  const { input, capacity } = props.usage ?? {}
  return input != null && input >= 0 && capacity && capacity > 0 ? input / capacity : null
})
const percent = computed(() => {
  const n = ratio.value
  if (n == null)
    return ""
  if (n > 0 && n < 0.0001)
    return "<0.01%"
  return n.toLocaleString(locale.value, { style: "percent", maximumFractionDigits: n < 0.01 ? 2 : 1 })
})
const label = computed(() => say("上下文使用情况", "Context usage"))
const number = (n: number) => n.toLocaleString(locale.value)
function close() {
  focused.value = hover.value = pinned.value = false
}
function outside(event: Event) {
  if (!(event.target instanceof Node && trigger.value?.contains(event.target)))
    close()
}
function focus(event: FocusEvent) {
  focused.value = (event.currentTarget as HTMLElement).matches(":focus-visible")
}
watch(() => props.model, close)
</script>

<template>
  <n-popover
    :show="open" trigger="manual" placement="top" :width="266"
    :style="{ maxWidth: 'calc(100vw - 24px)', borderRadius: '12px', pointerEvents: pinned ? 'auto' : 'none' }"
    :on-clickoutside="outside" @keydown.esc.stop="close"
  >
    <template #trigger>
      <button
        ref="trigger" type="button" data-testid="aira-context" class="meter"
        :class="{ warn: (ratio ?? 0) >= 0.85, critical: (ratio ?? 0) >= 0.95 }"
        :aria-label="[label, percent].filter(Boolean).join(' ')" :aria-expanded="open"
        @pointerenter="hover = $event.pointerType === 'mouse'" @pointerleave="hover = false"
        @focus="focus" @keydown.esc.stop="close" @blur="close" @click.stop="pinned ? close() : pinned = true"
      >
        <svg viewBox="0 0 36 36" aria-hidden="true">
          <circle class="track" cx="18" cy="18" r="15.5" />
          <circle v-if="ratio" class="used" cx="18" cy="18" r="15.5" transform="rotate(-90 18 18)" pathLength="100" :stroke-dasharray="`${Math.min(100, ratio * 100)} 100`" />
        </svg>
      </button>
    </template>
    <section class="context-details" data-testid="context-details">
      <strong>{{ label }}<span v-if="ratio !== null">{{ percent }}</span></strong>
      <small v-if="usage?.model || model">{{ usage?.model || model }}</small>
      <div v-if="usage?.input != null">{{ say("上次模型输入", "Last model input") }} <b>{{ number(usage.input) }} tokens</b></div>
      <div v-if="usage?.capacity">{{ say("可用输入上限", "Input budget") }} <b>{{ number(usage.capacity) }} tokens</b></div>
      <small v-if="usage?.reserve">{{ say("已为回答预留", "Reserved for output") }} {{ number(usage.reserve) }} tokens</small>
      <small v-if="usage?.input == null">{{ say("等待模型返回实际输入量。", "Waiting for reported input usage.") }}</small>
      <small v-else-if="!usage.capacity">{{ say("此模型未配置窗口上限，无法计算占比。", "No window limit is configured for this model.") }}</small>
      <small v-else>{{ say("按最近一次模型调用计算，含传入的历史和参考资料。", "Based on the last call, including supplied history and sources.") }}</small>
      <strong v-if="usage?.compacted">{{ say("已整理较早的对话。", "Earlier messages summarized.") }}</strong>
      <strong v-if="(ratio ?? 0) >= 0.85">{{ say("接近输入上限，建议减少附件或开启新对话。", "Near the limit. Reduce attachments or start a new chat.") }}</strong>
    </section>
  </n-popover>
</template>

<style scoped>
.meter {
  display: inline-grid;
  place-items: center;
  flex: 0 0 32px;
  width: 32px;
  height: 32px;
  padding: 0;
  color: #656b73;
  background: transparent;
  border: 0;
  border-radius: 50%;
  cursor: pointer;
}
.meter svg { width: 20px; height: 20px; fill: none }
.track { stroke: #d9dce1; stroke-width: 3 }
.used { stroke: currentColor; stroke-width: 4.5; stroke-linecap: round }
.meter:hover,.meter:focus-visible { background:#f2f3f5; color:#23272e }
.meter:focus-visible { outline:2px solid #83aae1 }
.meter.warn { color:#965413 }
.meter.critical { color:#b4322e }
.context-details { display:grid; gap:6px; font-size:13px; padding:3px; color:#343940; overflow-wrap:anywhere }
.context-details div,.context-details strong { display:flex; justify-content:space-between; flex-wrap:wrap; gap:4px }
.context-details div:first-of-type { border-top:1px solid #eee; padding-top:9px }
.context-details small { font-size:12px; color:#626975; line-height:1.55 }
@media (pointer: coarse) { .meter { width: 44px; height: 44px; flex-basis: 44px } }
</style>
