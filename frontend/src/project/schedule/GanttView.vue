<template>
  <div class="absolute inset-0 flex">
    <Palette v-if="state.canWrite && !isMobile" class="w-64 shrink-0 border-r border-outline-gray-1" />
    <div ref="scroller" data-scroller class="min-h-0 min-w-0 flex-1 overflow-auto">
      <div class="w-max min-w-full pb-12">
        <div class="sticky top-0 z-30 flex h-9 border-b border-outline-gray-1 bg-surface-base">
          <div class="sticky left-0 z-10 w-32 shrink-0 border-r border-outline-gray-1 bg-surface-base md:w-48" />
          <TimeAxis axis="x" :ppm="PPM" />
        </div>
        <section v-for="(day, index) in state.days" :key="day">
          <div class="flex h-9 items-center border-b border-outline-gray-1 bg-surface-gray-1">
            <h2 class="sticky left-0 px-3 text-sm font-medium text-ink-gray-8">Day {{ index + 1 }} · {{ formatDay(day) }}</h2>
          </div>
          <div v-for="lane in lanes" :key="laneKey(lane)" class="flex border-b border-outline-gray-1">
            <LaneHeader :lane="lane" :day="day" axis="x" class="sticky left-0 z-20 w-32 shrink-0 border-r border-outline-gray-1 bg-surface-base md:w-48" />
            <Lane :lane="lane" :day="day" axis="x" :ppm="PPM" class="h-[88px]" />
          </div>
        </section>
        <div class="sticky left-0 w-48 px-2 py-1.5">
          <Button v-if="state.canWrite" variant="ghost" size="sm" icon-left="lucide-plus" label="Add department" @click="state.laneDialog = blankActivity()" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import { state, FIRST_VISIBLE_HOUR, laneKey, visibleLanes, formatDay, blankActivity } from './state'
import { isMobile } from './device'
import Lane from './Lane.vue'
import LaneHeader from './LaneHeader.vue'
import Palette from './Palette.vue'
import TimeAxis from './TimeAxis.vue'

const PPM = 1.6
const scroller = ref(null)
const lanes = computed(visibleLanes)
onMounted(() => (scroller.value.scrollLeft = FIRST_VISIBLE_HOUR * 60 * PPM))
</script>
