<template>
  <div class="h-full flex flex-col items-center px-4" :class="{ 'workspace-welcome': $slots.shortcuts }">
    <slot name="introduction">
      <div class="mb-4 flex items-center gap-3">
        <n-icon :size="40" class="shrink-0 text-primary">
          <icon-shared-airalogy-logo />
        </n-icon>
        <h2 class="text-left text-xl font-medium">
          {{ $t($slots.shortcuts ? "chat.workspaceGreeting" : "chat.airaIntroTitle") }}
        </h2>
      </div>

    </slot>
    <slot name="shortcuts" />
    <div class="space-y-4">
      <div class="text-left">
        <p class="text-sm text-neutral-600">
          {{ $t($slots.shortcuts ? "chat.workspaceGuides" : "chat.airaIntroSubtitle") }}
        </p>
      </div>
      <div class="grid grid-cols-1 gap-1.5">
        <template v-for="example in examples" :key="typeof example === 'string' ? example : example.text">
          <details v-if="typeof example !== 'string'" class="guide-question">
            <summary>{{ example.text }}</summary>
            <div class="guide-links">
              <a v-for="guide in example.links" :key="guide.link" :href="guide.link" target="_blank" rel="noopener noreferrer">
                <strong>{{ guide.title }}</strong>
                <span>{{ guide.description }}</span>
              </a>
            </div>
          </details>
          <n-button
            v-else text size="small" class="group justify-start transition-colors duration-200 hover:bg-primary/5 !text-left"
            @click="emit('exampleClick', example)"
          >
            <template #icon>
              <n-icon class="text-primary/70 transition-colors group-hover:text-primary"><message-circle-icon /></n-icon>
            </template>
            <span class="text-neutral-600 group-hover:text-primary">{{ example }}</span>
          </n-button>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"
import MessageCircleIcon from "~icons/lucide/message-circle"
import { NButton, NIcon } from "naive-ui"

defineProps<{
  examples: Chat.Example[]
}>()

const emit = defineEmits<{
  (e: "exampleClick", example: string): void
}>()
</script>

<style lang="sass" scoped>
.n-button
  &.n-button--text-type
    padding: 0.375rem 0.75rem
    border-radius: 0.5rem

    .n-button__icon
      margin-right: 0.5rem
      font-size: 1rem

    &:hover
      background-color: var(--n-color-hover)

.workspace-welcome
  align-items: stretch
  max-width: 36rem
  margin: clamp(1rem, 4vh, 3rem) auto 0
  padding: 0 clamp(1rem, 4%, 2rem)
  & > div:first-child
    margin-bottom: 0
  & > :deep(.chat-shortcuts)
    margin: 1.1rem 0 1.75rem
  & .space-y-4
    padding-top: 1rem
    border-top: 1px solid #e5eaf0
  & .n-button
    align-self: start
    width: fit-content
    max-width: 100%
    min-height: 32px
    height: auto
  & :deep(.n-button__content)
    white-space: normal

.guide-question
  padding: 0 .5rem
  border-radius: .5rem
  summary
    padding: .45rem 0
    cursor: pointer
    font-size: .875rem
  summary::marker
    color: #5981ac
  summary:focus-visible, a:focus-visible
    outline: 2px solid #2563bf
  &[open]
    background: #f4f7fb
.guide-links
  display: grid
  gap: .6rem
  padding: .2rem .25rem .75rem 1.1rem
  a
    display: grid
    gap: .2rem
  strong
    color: #245c9e
  span
    color: var(--aira-text-secondary)
    font-size: .8125rem
</style>
