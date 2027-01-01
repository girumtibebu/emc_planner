<template>
  <!-- an icon button: opens the icon grid in a small popover -->
  <Popover align="start">
    <template #trigger>
      <button
        type="button"
        class="flex shrink-0 items-center justify-center rounded-md border border-outline-gray-2 hover:bg-surface-gray-2"
        :class="size === 'lg' ? 'size-12' : 'size-8'"
        :title="modelValue ? 'Change icon' : 'Add icon'"
      >
        <ItemIcon :icon="modelValue || fallback" :fallback-color="fallbackColor" :style="color && { color }" :class="size === 'lg' ? 'size-7' : 'size-4'" />
      </button>
    </template>
    <template #default="{ close }">
      <div class="w-80 p-3">
        <!-- the icon shown (its own or the default) is the one a colour applies to -->
        <IconPicker :model-value="modelValue || fallback" :color="color" @update:color="(v) => emit('update:color', v)" @update:model-value="(v) => pick(v, close)" />
      </div>
    </template>
  </Popover>
</template>

<script setup>
import { Popover } from 'frappe-ui'
import IconPicker from './IconPicker.vue'
import ItemIcon from './ItemIcon.vue'
import { splitIcon } from '../icons'

const props = defineProps({
  modelValue: { type: String, default: '' },
  fallback: { type: String, default: 'lucide-file-text' },
  fallbackColor: { type: String, default: '' }, // the icon's colour when it has none of its own
  size: { type: String, default: 'sm' },
  color: { type: String, default: undefined }, // a hex color kept apart from the icon (v-model:color)
})
const emit = defineEmits(['update:modelValue', 'update:color'])
// a new icon closes the picker; a colour for the same icon keeps it open
function pick(value, close) {
  const same = splitIcon(value).name === splitIcon(props.modelValue || props.fallback).name
  emit('update:modelValue', value)
  if (!same || !value) close()
}
</script>
