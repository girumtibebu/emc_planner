<template>
  <div class="relative shrink-0 select-none" :style="{ [axis === 'y' ? 'height' : 'width']: `${DAY_MINUTES * ppm}px` }">
    <span
      v-for="hour in 23"
      :key="hour"
      class="absolute whitespace-nowrap text-xs tabular-nums text-ink-gray-5"
      :class="axis === 'y' ? 'right-2 -translate-y-1/2' : 'top-1/2 -translate-y-1/2 pl-1'"
      :style="{ [axis === 'y' ? 'top' : 'left']: `${hour * 60 * ppm}px` }"
    >{{ formatTime(hour * 60) }}</span>
  </div>
</template>

<script setup>
import { DAY_MINUTES, formatTime } from './state'

defineProps({ axis: { type: String, required: true }, ppm: { type: Number, required: true } })
</script>
