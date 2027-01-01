<template>
  <Teleport to="body">
    <div v-if="drag.moved && drag.activity" data-drag-layer class="pointer-events-none fixed left-0 top-0 z-50" :style="style">
      <div class="flex min-h-[inherit] -rotate-1 overflow-hidden rounded-md border shadow-xl" :style="cardStyle(colorOf(drag.activity))">
        <span class="w-[3px] shrink-0" :style="{ background: colorOf(drag.activity) }" />
        <div class="flex min-w-0 flex-1 flex-col gap-0.5 px-2 py-1.5">
          <span class="truncate text-sm font-medium text-ink-gray-9">{{ titleOf(drag.activity) }}</span>
          <span class="truncate text-xs tabular-nums text-ink-gray-7">{{ status }}</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed } from 'vue'
import { NO_PARTY_NAME, cardStyle, colorOf, findLane, titleOf, formatRange } from './state'
import { drag } from './useDrag'

const status = computed(() => {
  if (drag.overPalette) return 'Drop to unschedule'
  if (!drag.lane) return 'Drop on a department'
  return `${findLane(drag.lane)?.name || NO_PARTY_NAME} · ${formatRange(drag.start, drag.end)}`
})
const style = computed(() => ({
  width: `${Math.min(drag.size.width, 240)}px`,
  minHeight: `${Math.min(Math.max(drag.size.height, 48), 96)}px`,
  transform: `translate3d(${drag.pointer.x - Math.min(drag.grab.x, 220)}px, ${drag.pointer.y - Math.min(drag.grab.y, 40)}px, 0)`,
}))
</script>
