<template>
  <div
    ref="root"
    class="date-chip relative inline-flex h-7 shrink-0 items-center gap-1 rounded px-1.5 text-sm hover:bg-surface-gray-2"
    :class="[overdue ? 'text-ink-red-4' : value ? 'text-ink-gray-7' : 'text-ink-gray-5', disabled && 'pointer-events-none', !value && !placeholder && 'date-chip-empty']"
    @click.stop
  >
    <span :class="icon" class="size-4 shrink-0" />
    <DatePicker
      :model-value="value ? dayKey(value) : ''"
      variant="ghost"
      size="sm"
      format="DD MMM YYYY"
      :placeholder="placeholder"
      :disabled="disabled"
      @update:model-value="onChange"
    />
  </div>
</template>

<script setup>
import { DatePicker } from 'frappe-ui'
import { onMounted, ref } from 'vue'
import { dayKey, withDay } from '../utils'

const props = defineProps({
  value: { type: String, default: null },
  icon: { type: String, default: 'lucide-calendar' },
  label: { type: String, default: 'Date' }, // the input's accessible name
  placeholder: { type: String, default: 'Date' },
  overdue: Boolean,
  disabled: Boolean,
})
const emit = defineEmits(['change'])

// frappe-ui's DatePicker puts extra attributes on its wrapper, not on the input
const root = ref(null)
onMounted(() => root.value?.querySelector('input')?.setAttribute('aria-label', props.label))

function onChange(day) {
  emit('change', day ? withDay(day, props.value) : null)
}
</script>

<style scoped>
/* frappe-ui's DatePicker is a full-width field with its own arrow: here it is as wide as the date, no arrow.
   With no date and no placeholder only the icon shows, and the whole chip opens the picker. */
.date-chip :deep([data-slot='control']) {
  width: 6.25rem;
  padding-inline: 0.125rem;
  font-size: inherit;
  color: inherit;
  background: transparent;
}
.date-chip :deep([data-slot='control'] + div) {
  display: none;
}
.date-chip-empty > :deep(div) {
  position: absolute;
  inset: 0;
}
.date-chip-empty :deep([data-slot='control']) {
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
</style>
