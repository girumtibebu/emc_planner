<template>
  <div class="flex flex-wrap items-center gap-2 border-b border-outline-gray-2 bg-surface-base px-3 py-2">
    <template v-if="editable">
      <Button size="sm" @click="grid?.addLine()"><template #prefix><Icon name="plus" :size="12" /></template>Line</Button>
      <span class="ml-1 hidden text-2xs text-ink-gray-6 lg:inline">{{ HINT }}</span>
      <details class="relative lg:hidden">
        <summary class="flex size-7 cursor-pointer list-none items-center justify-center rounded text-ink-gray-6 hover:bg-surface-gray-2" aria-label="How to edit the grid">
          <span class="lucide-circle-help size-4" />
        </summary>
        <div class="absolute left-0 top-8 z-30 w-64 rounded-lg border border-outline-gray-2 bg-surface-base p-3 text-sm text-ink-gray-7 shadow-lg">{{ HINT }}</div>
      </details>
    </template>
    <span v-else class="text-xs text-ink-gray-6">This version is locked. To keep planning, make a new version from it.</span>
    <Button v-if="grid" size="sm" variant="ghost" class="ml-auto" :title="grid.allCollapsed ? 'Show every cost line' : 'Show only the client lines and their totals'" @click="grid.setAllCollapsed(!grid.allCollapsed)">
      <template #prefix><span :class="grid.allCollapsed ? 'lucide-chevrons-up-down' : 'lucide-chevrons-down-up'" class="size-3.5" /></template>
      {{ grid.allCollapsed ? 'Expand all' : 'Collapse all' }}
    </Button>
    <ColumnPicker v-if="grid?.columns" :columns="grid.columns" />
    <Button
      v-if="actuals"
      size="sm"
      variant="ghost"
      :loading="refreshing"
      title="Re-read actual and committed cost from ERPNext (POs, invoices, settlements, project costs)"
      @click="$emit('refresh-actuals')"
    >
      <template #prefix><span class="lucide-refresh-cw size-3.5" /></template>
      Refresh actuals
    </Button>
    <Button
      v-if="budget"
      size="sm"
      variant="ghost"
      :loading="pushing"
      title="Make this version the project budget and create or revise the ERPNext Budgets for the Project"
      @click="$emit('push-budget')"
    >
      <template #prefix><span class="lucide-upload size-3.5" /></template>
      Push budget
    </Button>
  </div>
</template>

<script setup>
import { Button } from 'frappe-ui'
import ColumnPicker from './ColumnPicker.vue'
import Icon from './Icon.vue'

const props = defineProps({ editable: Boolean, grid: Object, actuals: Boolean, refreshing: Boolean, budget: Boolean, pushing: Boolean })
defineEmits(['refresh-actuals', 'push-budget'])
const HINT = 'Click a cell to select, click again to edit · Arrow keys move · Enter saves · drag ⋮⋮ to reorder · Shift+Enter details'
</script>
