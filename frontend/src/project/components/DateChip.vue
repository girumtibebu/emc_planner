<template>
  <div
    ref="root"
    class="date-chip group/chip relative inline-flex h-7 shrink-0 items-center gap-1 rounded px-1.5 text-sm hover:bg-surface-gray-2"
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
    <!-- the time of day: shown once set; "add a time" on hover. Times place items in the calendar's hour grid -->
    <template v-if="time && value">
      <input
        v-if="hasTime || editingTime"
        ref="timeInput"
        type="time"
        step="900"
        class="date-chip-time"
        :value="hhmm"
        :disabled="disabled"
        :aria-label="`${label} time`"
        @change="onTime"
        @blur="editingTime = false"
      />
      <button
        v-else-if="!disabled"
        class="lucide-clock size-3.5 shrink-0 text-ink-gray-5 opacity-0 hover:text-ink-gray-8 focus:opacity-100 group-hover/chip:opacity-100"
        :aria-label="`Add a time to ${label}`"
        title="Add a time"
        @click="startTime"
      />
    </template>
  </div>
</template>

<script setup>
import { DatePicker } from 'frappe-ui'
import { computed, nextTick, onMounted, ref } from 'vue'
import { dayKey, withDay } from '../utils'

const props = defineProps({
  value: { type: String, default: null },
  icon: { type: String, default: 'lucide-calendar' },
  label: { type: String, default: 'Date' }, // the input's accessible name
  placeholder: { type: String, default: 'Date' },
  overdue: Boolean,
  disabled: Boolean,
  time: Boolean, // also edit the time of day
})
const emit = defineEmits(['change'])

// frappe-ui's DatePicker puts extra attributes on its wrapper, not on the input
const root = ref(null)
onMounted(() => root.value?.querySelector('input')?.setAttribute('aria-label', props.label))

function onChange(day) {
  emit('change', day ? withDay(day, props.value) : null)
}

const hhmm = computed(() => String(props.value || '').slice(11, 16))
const hasTime = computed(() => Boolean(hhmm.value) && hhmm.value !== '00:00')
const editingTime = ref(false)
const timeInput = ref(null)
async function startTime() {
  editingTime.value = true
  await nextTick()
  timeInput.value?.focus()
  timeInput.value?.showPicker?.()
}
function onTime(event) {
  const t = event.target.value // "09:30", or "" when cleared
  emit('change', `${dayKey(props.value)} ${t ? `${t}:00` : '00:00:00'}`)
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
.date-chip-time {
  width: 4.25rem;
  height: 1.5rem;
  padding: 0 0.125rem;
  border: 0;
  background: transparent;
  font-size: inherit;
  color: inherit;
}
.date-chip-time:focus {
  outline: none;
  box-shadow: none;
  background: var(--surface-gray-2, #f3f3f3);
  border-radius: 0.25rem;
}
.date-chip-time::-webkit-calendar-picker-indicator {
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
