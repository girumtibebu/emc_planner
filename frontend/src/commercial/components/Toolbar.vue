<template>
  <!-- one row at every width: on phones the buttons keep their icons and lose their labels -->
  <div class="flex items-center gap-1 border-b border-outline-gray-2 bg-surface-base px-3 py-2">
    <Button v-if="editable" size="sm" :title="HINT" @click="grid?.addLine()">
      <template #prefix><Icon name="plus" :size="12" /></template>Line
    </Button>
    <span v-else class="flex min-w-0 items-center gap-1.5 text-xs text-ink-gray-6" title="This version is locked. To keep planning, make a new version from it.">
      <span class="lucide-lock size-3.5 shrink-0" />
      <span class="truncate max-sm:hidden">Locked. To keep planning, make a new version from it.</span>
    </span>
    <div class="ml-auto flex shrink-0 items-center gap-1">
      <!-- the job's money first: what came in from ERPNext, then the budget going out -->
      <Button
        v-if="actuals"
        size="sm"
        variant="ghost"
        :loading="refreshing"
        title="Re-read actual and committed cost from ERPNext (POs, invoices, settlements, project costs)"
        @click="$emit('refresh-actuals')"
      >
        <template #prefix><span class="lucide-refresh-cw size-3.5" /></template>
        <span class="max-md:hidden">Refresh actuals</span>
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
        <span class="max-md:hidden">Push budget</span>
      </Button>
      <span v-if="actuals || budget" class="mx-1 h-4 w-px bg-surface-gray-4" aria-hidden="true" />
      <!-- then the view of the grid -->
      <Button v-if="grid" size="sm" variant="ghost" :title="grid.allCollapsed ? 'Show every cost line' : 'Show only the client lines and their totals'" @click="grid.setAllCollapsed(!grid.allCollapsed)">
        <template #prefix><span :class="grid.allCollapsed ? 'lucide-chevrons-up-down' : 'lucide-chevrons-down-up'" class="size-3.5" /></template>
        <span class="max-md:hidden">{{ grid.allCollapsed ? 'Expand all' : 'Collapse all' }}</span>
      </Button>
      <ColumnPicker v-if="grid?.columns" :columns="grid.columns" />
    </div>
  </div>
</template>

<script setup>
import { Button } from 'frappe-ui'
import ColumnPicker from './ColumnPicker.vue'
import Icon from './Icon.vue'

defineProps({ editable: Boolean, grid: Object, actuals: Boolean, refreshing: Boolean, budget: Boolean, pushing: Boolean })
defineEmits(['refresh-actuals', 'push-budget'])
const HINT = 'Click a cell to select, click again to edit · Arrow keys move · Enter saves · drag ⋮⋮ to reorder · Shift+Enter details'
</script>
