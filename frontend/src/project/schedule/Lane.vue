<template>
  <div
    :data-lane="laneKey(lane)"
    :data-day="day"
    :data-axis="axis"
    :data-ppm="ppm"
    class="relative shrink-0 transition-colors duration-150"
    :class="ghost && drag.mode !== 'create' && 'bg-surface-gray-1'"
    :style="{ [axis === 'y' ? 'height' : 'width']: `${DAY_MINUTES * ppm}px` }"
    @pointerdown="onPointerDown"
  >
    <div
      v-for="half in 47"
      :key="half"
      class="pointer-events-none absolute border-outline-gray-1"
      :class="[axis === 'y' ? 'inset-x-0 border-t' : 'inset-y-0 border-l', half % 2 && 'border-dashed opacity-60']"
      :style="{ [axis === 'y' ? 'top' : 'left']: `${half * 30 * ppm}px` }"
    />
    <ActivityBlock v-for="block in blocks" :key="block.activity.id" :block="block" :axis="axis" :ppm="ppm" :day="day" />
    <div v-if="ghost" class="pointer-events-none absolute z-20 overflow-hidden rounded-md border-2 border-dashed border-outline-gray-5 bg-surface-gray-2/60 px-2 py-1 transition-[top,left,height,width] duration-100 ease-out" :style="ghost">
      <span class="block truncate text-xs font-medium tabular-nums text-ink-gray-7">{{ formatRange(drag.start, drag.end) }} · {{ formatDuration(drag.end - drag.start) }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { DAY_MINUTES, blocksIn, laneKey, formatRange, formatDuration, clamp } from './state'
import { drag, startCreate } from './useDrag'
import ActivityBlock from './ActivityBlock.vue'

const props = defineProps({ lane: { type: Object, required: true }, day: { type: String, required: true }, axis: { type: String, required: true }, ppm: { type: Number, required: true } })

const blocks = computed(() => blocksIn(laneKey(props.lane), props.day))
const ghost = computed(() => {
  if (!drag.moved || drag.lane !== laneKey(props.lane) || drag.day !== props.day || !['move', 'insert', 'create'].includes(drag.mode)) return null
  const start = clamp(drag.start, 0, DAY_MINUTES)
  const offset = `${start * props.ppm + 1}px`
  const length = `${Math.max((clamp(drag.end, 0, DAY_MINUTES) - start) * props.ppm - 2, 6)}px`
  return props.axis === 'y' ? { top: offset, height: length, left: '3px', right: '3px' } : { left: offset, width: length, top: '4px', bottom: '4px' }
})

function onPointerDown(event) {
  if (!event.target.closest('[data-activity]')) startCreate(event, event.currentTarget)
}
</script>
