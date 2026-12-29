import { createSharedComposable, useLocalStorage, useWindowSize } from "@vueuse/core"
import { computed, ref } from "vue"

export const useAiraPanelSize = createSharedComposable(() => {
  const { width: viewport } = useWindowSize()
  const saved = useLocalStorage("aira-panel-width", 0)
  const preview = ref<number | null>(null)
  const sidebar = ref(0)
  const minimum = 320
  const phone = computed(() => viewport.value < 600)
  // Leave room for the page between navigation and the assistant, even
  // when a wide panel saved on another display is restored.
  const available = computed(() => viewport.value - sidebar.value)
  const pageMinimum = 456
  const drawer = computed(() => viewport.value < 900 || available.value < minimum + pageMinimum)
  const maximum = computed(() => Math.min(720, drawer.value ? viewport.value - 96 : available.value - pageMinimum))
  function clamp(width: number) {
    return Math.round(Math.min(maximum.value, Math.max(minimum, width)))
  }
  const width = computed(() => {
    if (phone.value)
      return viewport.value
    const initial = drawer.value ? 460 : Math.min(380, viewport.value * 0.28)
    return clamp(preview.value ?? (Number.isFinite(saved.value) && saved.value > 0 ? saved.value : initial))
  })
  function save(width: number) {
    saved.value = clamp(width)
    preview.value = null
  }
  function reset() {
    saved.value = 0
  }
  return { width, minimum, maximum, sidebar, drawer, phone, preview, save, reset }
})
