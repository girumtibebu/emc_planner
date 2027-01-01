<template>
  <Button v-if="!drag.moved && !state.paletteOpen" class="!fixed bottom-4 right-4 z-40 shadow-lg" variant="solid" size="lg" icon-left="lucide-list" :label="`Unscheduled · ${unscheduled().length}`" @click="state.paletteOpen = true" />
  <div class="fixed inset-0 z-40 bg-surface-gray-9/20 transition-opacity" :class="!state.paletteOpen && 'pointer-events-none opacity-0'" @click="state.paletteOpen = false" />
  <!-- hidden with a transform, not v-if: the touch that lifts a card must keep its element in the page -->
  <div class="fixed inset-x-0 bottom-0 z-40 flex h-[70dvh] flex-col overflow-hidden rounded-t-xl bg-surface-base shadow-xl transition-transform duration-300" :class="!state.paletteOpen && 'pointer-events-none translate-y-full'">
    <Palette class="min-h-0 flex-1" />
  </div>
  <div v-if="drag.moved && drag.mode === 'move'" data-palette class="fixed inset-x-3 bottom-3 z-40 flex h-14 items-center justify-center rounded-lg border-2 border-dashed text-sm text-ink-gray-7 shadow-lg" :class="drag.overPalette ? 'border-outline-gray-6 bg-surface-gray-3' : 'border-outline-gray-3 bg-surface-base'">Drop here to unschedule</div>
</template>

<script setup>
import { Button } from 'frappe-ui'
import { state, unscheduled } from './state'
import { drag } from './useDrag'
import Palette from './Palette.vue'
</script>
