<template>
  <aside data-palette class="relative flex min-h-0 flex-col bg-surface-base">
    <div class="flex items-center justify-between px-3 pt-3">
      <h2 class="text-base font-medium text-ink-gray-8">Unscheduled</h2>
      <Badge :label="String(waiting.length)" variant="subtle" theme="gray" />
    </div>
    <div class="min-h-0 flex-1 space-y-1.5 overflow-y-auto px-3 py-3">
      <div
        v-for="activity in waiting"
        :key="activity.id"
        role="button"
        tabindex="0"
        class="flex cursor-grab select-none overflow-hidden rounded-md border transition-shadow hover:shadow-sm"
        :class="drag.moved && drag.id === activity.id && 'opacity-30'"
        :style="cardStyle(colorOf(activity))"
        @pointerdown="(event) => startInsert(event, activity, lengthOf(activity), event.currentTarget)"
        @keydown.enter="state.dialog = { ...activity }"
        @contextmenu.prevent
      >
        <span class="w-[3px] shrink-0" :style="{ background: colorOf(activity) }" />
        <div class="min-w-0 flex-1 px-2 py-1.5">
          <p class="line-clamp-2 text-sm font-medium text-ink-gray-8">{{ titleOf(activity) }}</p>
          <p class="mt-0.5 flex justify-between gap-2 text-xs text-ink-gray-6">
            <span class="truncate">{{ [typeLabel(activity), activity.partyName].filter(Boolean).join(' · ') }}</span>
            <span class="shrink-0 tabular-nums">{{ formatDuration(lengthOf(activity)) }}</span>
          </p>
        </div>
      </div>
      <p v-if="!waiting.length" class="py-8 text-center text-sm text-ink-gray-5">Everything is scheduled</p>
    </div>

    <div class="space-y-2 border-t border-outline-gray-1 px-3 py-3">
      <div class="flex items-center justify-between">
        <h2 class="text-sm text-ink-gray-6">Activity types</h2>
        <Button variant="ghost" size="sm" icon="lucide-plus" aria-label="New activity type" @click="state.typeDialog = {}" />
      </div>
      <div class="grid max-h-60 gap-1 overflow-y-auto">
        <div
          v-for="type in state.types"
          :key="type.id"
          role="button"
          tabindex="0"
          class="group flex cursor-grab select-none items-center gap-1.5 rounded-md border border-dashed px-2 py-1.5 hover:shadow-sm"
          :style="cardStyle(type.color)"
          :title="type.custom ? `Edit ${type.label}` : type.label"
          @pointerdown="(event) => startInsert(event, blankActivity({ type: type.id }), type.duration, event.currentTarget)"
          @keydown.enter="type.custom && (state.typeDialog = { id: type.id })"
          @contextmenu.prevent
        >
          <span class="size-3.5 shrink-0" :class="type.icon" :style="{ color: type.color }" aria-hidden="true" />
          <span class="min-w-0 flex-1 truncate text-xs font-medium text-ink-gray-8">{{ type.label }}</span>
          <span v-if="type.custom" class="lucide-pencil size-3 shrink-0 text-ink-gray-6 opacity-0 group-hover:opacity-100" aria-hidden="true" />
          <span class="text-2xs tabular-nums text-ink-gray-6">{{ formatDuration(type.duration) }}</span>
        </div>
      </div>
    </div>

    <div
      v-if="drag.moved && drag.mode === 'move' && !isMobile"
      class="pointer-events-none absolute inset-2 flex items-center justify-center rounded-lg border-2 border-dashed text-sm text-ink-gray-7"
      :class="drag.overPalette ? 'border-outline-gray-6 bg-surface-gray-2' : 'border-outline-gray-3 bg-surface-base/80'"
    >Drop to unschedule</div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import { Badge, Button } from 'frappe-ui'
import { state, cardStyle, colorOf, unscheduled, titleOf, typeLabel, lengthOf, formatDuration, blankActivity } from './state'
import { drag, startInsert } from './useDrag'
import { isMobile } from './device'

const waiting = computed(unscheduled)
</script>
