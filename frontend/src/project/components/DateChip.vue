<template>
  <!-- frappe-ui's own picker and popover; the trigger is a ghost button with a short date -->
  <component
    :is="time ? DateTimePicker : DatePicker"
    :model-value="value || ''"
    :disabled="disabled"
    :clearable="true"
    :min="min || undefined"
    :max="max && time ? `${max} 23:59:59` : max || undefined"
    side="bottom"
    align="start"
    @update:model-value="onChange"
  >
    <template #trigger="{ togglePopover, isOpen }">
      <Button
        variant="ghost"
        size="sm"
        :disabled="disabled"
        :aria-label="value ? `${label}: ${text}` : label"
        :class="[overdue ? '!text-ink-red-4' : value ? '!text-ink-gray-7' : '!text-ink-gray-5', isOpen && 'bg-surface-gray-3']"
        class="!text-sm !font-normal"
        @click.stop="togglePopover"
      >
        <template #prefix><span :class="icon" class="size-4 shrink-0" /></template>
        <span v-if="value || placeholder" class="whitespace-nowrap">{{ value ? text : placeholder }}</span>
      </Button>
    </template>
  </component>
</template>

<script setup>
import { Button, DatePicker, DateTimePicker } from 'frappe-ui'
import { computed } from 'vue'
import { dayKey, toDate, withDay } from '../utils'

const props = defineProps({
  value: { type: String, default: null },
  icon: { type: String, default: 'lucide-calendar' },
  label: { type: String, default: 'Date' }, // the button's accessible name
  placeholder: { type: String, default: 'Date' },
  overdue: Boolean,
  disabled: Boolean,
  time: Boolean, // also pick the time of day
  day: { type: String, default: '' }, // the day already shown around it (YYYY-MM-DD): only the time is written
  min: { type: String, default: undefined }, // first day that can be picked (YYYY-MM-DD)
  max: { type: String, default: undefined }, // last day that can be picked
})
const emit = defineEmits(['change'])

// "7 Dec", "7 Dec, 09:30", "7 Dec 2027": the year only when it is not this year, the time only when set
const text = computed(() => {
  const d = toDate(props.value)
  if (!d) return ''
  const opts = { day: 'numeric', month: 'short' }
  if (d.getFullYear() !== new Date().getFullYear()) opts.year = 'numeric'
  const day = d.toLocaleDateString(undefined, opts)
  const hhmm = String(props.value).slice(11, 16)
  if (props.time && props.day === dayKey(props.value) && hhmm && hhmm !== '00:00') return hhmm
  return props.time && hhmm && hhmm !== '00:00' ? `${day}, ${hhmm}` : day
})

function onChange(v) {
  if (!v) return emit('change', null)
  // DatePicker gives a day: keep the time the item had
  emit('change', props.time ? (v.length === 16 ? `${v}:00` : v) : withDay(v, props.value))
}
</script>
