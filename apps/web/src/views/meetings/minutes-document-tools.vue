<template>
  <details class="text-sm">
    <summary class="w-fit cursor-pointer rounded py-1 text-gray-600" @mousedown.prevent>
      {{ $t("page.meetingSpace.documentTools") }}
    </summary>
    <div class="mt-2 flex flex-wrap items-center gap-3">
      <slot />
    </div>
  </details>
</template>
