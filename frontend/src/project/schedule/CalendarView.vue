<template>
  <div class="absolute inset-0 flex">
    <Palette v-if="state.canWrite && !isMobile" class="w-64 shrink-0 border-r border-outline-gray-1" />
    <div class="flex min-w-0 flex-1 flex-col">
      <div class="flex shrink-0 items-center gap-2 overflow-x-auto border-b border-outline-gray-1 px-3 py-2 md:px-4">
        <TabButtons v-model="state.day" :options="state.days.map((day, index) => ({ label: `Day ${index + 1} · ${formatDay(day)}`, value: day }))" />
        <DatePicker v-if="state.canWrite" :model-value="nextDay()" @update:model-value="(day) => day && addDay(day)">
          <template #trigger="{ togglePopover }"><Button variant="ghost" icon="lucide-plus" aria-label="Add a day" title="Add a day" @click="togglePopover" /></template>
        </DatePicker>
      </div>
      <div ref="scroller" data-scroller class="min-h-0 flex-1 overflow-auto">
        <div class="min-w-max">
          <div class="sticky top-0 z-30 flex border-b border-outline-gray-1 bg-surface-base">
            <div class="sticky left-0 z-10 w-14 shrink-0 bg-surface-base" />
            <LaneHeader v-for="lane in lanes" :key="laneKey(lane)" :lane="lane" :day="state.day" axis="y" class="w-[72vw] shrink-0 border-l border-outline-gray-1 md:w-56" :class="!state.canWrite && 'grow'" />
            <div v-if="state.canWrite" class="flex w-44 shrink-0 items-center border-l border-outline-gray-1 px-2">
              <Button variant="ghost" icon-left="lucide-plus" label="Add department" @click="state.laneDialog = blankActivity()" />
            </div>
          </div>
          <div class="flex">
            <TimeAxis axis="y" :ppm="PPM" class="sticky left-0 z-20 w-14 bg-surface-base" />
            <Lane v-for="lane in lanes" :key="laneKey(lane)" :lane="lane" :day="state.day" axis="y" :ppm="PPM" class="w-[72vw] border-l border-outline-gray-1 md:w-56" :class="!state.canWrite && 'grow'" />
            <div v-if="state.canWrite" class="w-44 shrink-0 border-l border-outline-gray-1" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Button, DatePicker, TabButtons } from 'frappe-ui'
import { state, FIRST_VISIBLE_HOUR, laneKey, visibleLanes, formatDay, addDay, nextDay, blankActivity } from './state'
import { isMobile } from './device'
import Lane from './Lane.vue'
import LaneHeader from './LaneHeader.vue'
import Palette from './Palette.vue'
import TimeAxis from './TimeAxis.vue'

const PPM = 1.2
const scroller = ref(null)
const lanes = computed(visibleLanes)
onMounted(() => (scroller.value.scrollTop = (FIRST_VISIBLE_HOUR * 60 - 10) * PPM))
</script>
