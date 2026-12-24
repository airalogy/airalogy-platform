<script setup lang="ts">
const props = defineProps<{ name: string, src?: string | null, unassigned?: boolean }>()
const failed = ref(false)
watch(() => props.src, () => {
  failed.value = false
})
const initials = computed(() => {
  const parts = props.name.trim().split(/\s+/)
  return [parts[0], ...(parts.length > 1 ? [parts[parts.length - 1]] : [])]
    .map(part => Array.from(part || "")[0])
    .join("")
    .toLocaleUpperCase()
})
const hue = computed(() => Array.from(props.name).reduce((n, c) => (n * 31 + c.codePointAt(0)!) % 360, 210))
</script>

<template>
  <span :title="name" class="person-avatar" :class="{ unassigned }" :style="{ '--hue': hue }" aria-hidden="true">
    <img v-if="src && !failed && !unassigned" :src="src" alt="" loading="lazy" @error="failed = true">
    <template v-else-if="!unassigned">{{ initials }}</template>
  </span>
</template>

<style scoped>
.person-avatar { display: inline-flex; flex: none; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: 50%; background: hsl(var(--hue) 65% 94%); color: hsl(var(--hue) 58% 31%); font-size: 12px; font-weight: 600; line-height: 1; overflow: hidden; }
.person-avatar img { width: 100%; height: 100%; object-fit: cover; }
.person-avatar.unassigned { background: #f8fafc; border: 1px dashed #93a0b2; }
</style>
