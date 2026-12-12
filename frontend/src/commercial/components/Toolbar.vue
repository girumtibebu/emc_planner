<template>
  <div class="flex flex-wrap items-center gap-x-1 gap-y-2 border-b border-outline-gray-2 bg-surface-base px-3 py-2">
    <template v-if="editable">
      <Button size="sm" :title="HINT" @click="grid?.addLine()"><template #prefix><Icon name="plus" :size="12" /></template>Line</Button>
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
