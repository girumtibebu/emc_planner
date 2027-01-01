<template>
  <div class="group flex min-w-0 items-center gap-2 px-3 py-2">
    <div class="min-w-0 flex-1">
      <p class="truncate text-base font-medium text-ink-gray-8" :title="lane.name">{{ lane.name }}</p>
      <p class="truncate text-xs text-ink-gray-5">{{ lane.party ? `${lane.kind} · ` : '' }}{{ count }} {{ count === 1 ? 'activity' : 'activities' }}</p>
    </div>
    <Dropdown v-if="state.canWrite" :options="options">
      <Button variant="ghost" size="sm" icon="lucide-ellipsis" :aria-label="`${lane.name} options`" :class="!isTouch && 'opacity-0 focus:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100'" />
    </Dropdown>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Button, Dropdown } from 'frappe-ui'
import { state, blocksIn, laneKey, shiftLane, removeLane } from './state'
import { isTouch } from './device'

const props = defineProps({ lane: { type: Object, required: true }, day: { type: String, required: true }, axis: { type: String, required: true } })
const key = computed(() => laneKey(props.lane))
const count = computed(() => blocksIn(key.value, props.day).length)
const across = props.axis === 'y' // columns move left and right, rows move up and down
const options = computed(() => [
  { label: across ? 'Move left' : 'Move up', icon: across ? 'lucide-arrow-left' : 'lucide-arrow-up', onClick: () => shiftLane(key.value, -1) },
  { label: across ? 'Move right' : 'Move down', icon: across ? 'lucide-arrow-right' : 'lucide-arrow-down', onClick: () => shiftLane(key.value, 1) },
  { label: 'Remove, unschedule its activities', icon: 'lucide-x', onClick: () => removeLane(key.value) },
])
</script>
