<template>
  <div
    :data-activity="activity.id"
    role="button"
    tabindex="0"
    :aria-label="`${typeLabel(activity)}: ${titleOf(activity)}, ${formatRange(start, end)}`"
    :title="`${titleOf(activity)}\n${formatRange(start, end)}${team ? `\n${team}` : ''}${activity.remark ? `\n${activity.remark}` : ''}`"
    class="group absolute flex select-none overflow-hidden rounded-md border transition-[opacity,box-shadow] duration-150"
    :class="[isLifted ? 'opacity-30' : state.canWrite && 'cursor-grab hover:shadow-sm', isSelected && 'z-10 !border-outline-gray-8 shadow-md', isResizing && 'z-20 shadow-md']"
    :style="{ ...position, ...cardStyle(color), WebkitTouchCallout: 'none' }"
    @contextmenu.prevent
    @pointerdown="(event) => startMove(event, block, event.currentTarget)"
    @dblclick="state.canWrite && (state.dialog = { ...activity })"
    @focus="state.selectedId = activity.id"
  >
    <span class="w-[3px] shrink-0" :style="{ background: color }" />
    <div v-if="isCompact" class="flex min-w-0 flex-1 items-center gap-1.5 px-1.5">
      <span v-if="type" class="size-3 shrink-0 text-ink-gray-6" :class="type.icon" aria-hidden="true" />
      <span class="truncate text-xs font-medium text-ink-gray-8">{{ titleOf(activity) }}</span>
    </div>
    <div v-else class="flex min-w-0 flex-1 flex-col gap-0.5 px-2 py-1.5">
      <span v-if="type" class="flex max-w-full items-center gap-1 self-start rounded-sm bg-surface-base/70 px-1 py-0.5 text-2xs font-medium text-ink-gray-7">
        <span class="size-3 shrink-0" :class="type.icon" aria-hidden="true" /><span class="truncate">{{ type.label }}</span>
      </span>
      <span class="text-sm font-medium text-ink-gray-8" :class="axis === 'y' && extent >= 130 ? 'line-clamp-3' : 'truncate'">{{ titleOf(activity) }}</span>
      <span class="truncate text-xs tabular-nums text-ink-gray-6">{{ formatRange(start, end) }}</span>
      <span v-if="team && (axis === 'x' || extent >= 92)" class="truncate text-xs text-ink-gray-6">{{ team }}</span>
    </div>

    <template v-if="state.canWrite && (!isTouch || isSelected || isResizing)">
      <span
        v-for="edge in edges"
        :key="edge"
        class="absolute z-10 flex touch-none items-center justify-center"
        :class="[axis === 'y' ? `inset-x-0 cursor-ns-resize ${isTouch ? 'h-5' : 'h-2'}` : `inset-y-0 cursor-ew-resize ${isTouch ? 'w-5' : 'w-2'}`, EDGE_CLASS[axis][edge]]"
        @pointerdown="(event) => startResize(event, block, edge)"
      >
        <span class="rounded-full bg-surface-gray-7" :class="[axis === 'y' ? 'h-[3px] w-6' : 'h-6 w-[3px]', !isTouch && 'opacity-0 transition-opacity group-hover:opacity-60']" />
      </span>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { state, DAY_MINUTES, cardStyle, colorOf, findType, titleOf, typeLabel, teamLabel, formatRange, clamp } from './state'
import { drag, startMove, startResize } from './useDrag'
import { isTouch } from './device'

const EDGE_CLASS = { y: { start: 'top-0', end: 'bottom-0' }, x: { start: 'left-0', end: 'right-0' } }

const props = defineProps({ block: { type: Object, required: true }, day: { type: String, required: true }, axis: { type: String, required: true }, ppm: { type: Number, required: true } })

const activity = computed(() => props.block.activity)
const type = computed(() => findType(activity.value.type))
const color = computed(() => colorOf(activity.value))
const team = computed(() => teamLabel(activity.value))
const isSelected = computed(() => state.selectedId === activity.value.id)
const isLifted = computed(() => drag.moved && drag.mode === 'move' && drag.id === activity.value.id)
const isResizing = computed(() => drag.moved && Boolean(drag.mode?.startsWith('resize')) && drag.id === activity.value.id && drag.day === props.day)
const start = computed(() => (isResizing.value ? drag.start : props.block.start))
const end = computed(() => (isResizing.value ? drag.end : props.block.end))
// work past midnight is cut at the day's edge, and only its real ends can be dragged
const edges = computed(() => [props.block.start >= 0 && 'start', props.block.end <= DAY_MINUTES && 'end'].filter(Boolean))
const from = computed(() => clamp(start.value, 0, DAY_MINUTES))
const extent = computed(() => (clamp(end.value, 0, DAY_MINUTES) - from.value) * props.ppm)
const isCompact = computed(() => extent.value < (props.axis === 'y' ? 68 : 90) || (props.axis === 'x' && props.block.columns > 1))

const position = computed(() => {
  const { column, columns } = props.block
  const offset = `${from.value * props.ppm + 1}px`
  const length = `${Math.max(extent.value - 2, 8)}px`
  const side = `calc(${(column / columns) * 100}% + 3px)`
  const breadth = `calc(${100 / columns}% - 6px)`
  return props.axis === 'y' ? { top: offset, height: length, left: side, width: breadth } : { left: offset, width: length, top: side, height: breadth }
})
</script>
