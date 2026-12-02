<script setup lang="ts">
import type { PageProtocol } from "../../utils/answer-sources"
import { $t } from "@airalogy/shared/locales"
import { computed } from "vue"
import { answerSources } from "../../utils/answer-sources"

const props = defineProps<{ content?: string | null, pageProtocol?: PageProtocol }>()
const sources = computed(() => answerSources(props.content, props.pageProtocol))
const others = computed(() => sources.value.filter(source => !source.current))
const usesPage = computed(() => sources.value.some(source => source.current))
</script>

<template>
  <aside v-if="sources.length" class="answer-sources" :aria-label="$t('chat.answerSources')">
    <span v-if="usesPage">{{ $t("chat.currentProtocolSource") }}</span>
    <details v-if="others.length">
      <summary>{{ $t("chat.additionalSources", { count: others.length }) }}</summary>
      <ul>
        <li v-for="(source, index) in others" :key="source.key">
          <router-link v-if="source.protocol" :to="{ name: 'protocol-detail', params: { labUid: source.protocol.labUid, projectUid: source.protocol.projectUid, protocolUid: source.protocol.protocolUid }, query: { version: source.protocol.version } }" target="_blank" rel="noopener noreferrer">
            {{ source.title }} · v{{ source.protocol.version }} ↗
          </router-link>
          <a v-else-if="source.url" :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }} ↗</a>
          <details v-else-if="source.text">
            <summary>{{ source.title || $t("chat.sourceExcerpt", { number: index + 1 }) }}</summary>
            <p>{{ source.text }}</p>
          </details>
          <span v-else>{{ source.title || source.key }}</span>
        </li>
      </ul>
    </details>
  </aside>
</template>

<style scoped>
.answer-sources { margin-block-start: .7rem; color: #475569; font-size: .8125rem; }
summary { cursor: pointer; padding-block: .25rem; }
ul { margin: .25rem 0 0; padding-inline-start: 1.2rem; max-height: min(12rem, 30dvh); overflow: auto; overscroll-behavior: contain; }
li { padding-block: .2rem; overflow-wrap: anywhere; }
a { color: #235d97; text-decoration: underline; }
p { white-space: pre-wrap; }
</style>
