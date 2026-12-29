import type { InjectionKey, Ref } from "vue"

// A full-screen workspace temporarily owns focus, including across breakpoints.
export const canvasVisibleKey: InjectionKey<Ref<boolean>> = Symbol("airaCanvasVisible")
