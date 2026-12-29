<template>
  <n-button text icon-placement="right" type="default" :aria-label="label" :title="label" v-bind="buttonProps" @click="handleCopy">
    <span v-if="props.showText" class="whitespace-pre-wrap text-left">
      {{ props.text }}
    </span>
    <template #icon>
      <n-icon v-bind="iconProps">
        <icon-tabler-check v-if="isCopied" />
        <icon-tabler-copy v-else />
      </n-icon>
    </template>
    <slot />
  </n-button>
</template>

<script setup lang="ts">
import type { ButtonProps, IconProps } from "naive-ui"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import { copyToClip } from "@airalogy/shared/utils"
import { useTimeout } from "@vueuse/core"
import { computed } from "vue"

interface IProps {
  text: string
  showSuccess?: boolean
  showText?: boolean
  iconProps?: IconProps
  buttonProps?: ButtonProps
}

interface IEmits {
  (e: "copy"): void
}

const props = withDefaults(defineProps<IProps>(), {
  showText: true,
  buttonProps: () => ({}),
})

const emit = defineEmits<IEmits>()
const message = useClosableMessage()
const { isPending: isCopied, start, stop } = useTimeout(1500, { controls: true, immediate: false })
const label = computed(() => props.showText ? undefined : $t(isCopied.value ? "chat.copied" : "chat.copy"))

async function handleCopy() {
  try {
    await copyToClip(props.text)
  }
  catch {
    stop()
    message.error($t("chat.copyFailed"))
    return
  }
  start()
  emit("copy")
  if (props.showSuccess)
    message.success($t("chat.copied"))
}
</script>
