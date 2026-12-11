<template>
  <span class="relative inline-block shrink-0" :title="priority" role="img" :aria-label="`${priority} priority`">
    <span v-if="priority !== 'Urgent'" class="lucide-signal absolute inset-0 size-full text-ink-gray-3" />
    <span :class="[PRIORITY_ICON[priority] || 'lucide-minus', PRIORITY_COLOR[priority]]" class="relative block size-full" />
  </span>
</template>

<script setup>
import { PRIORITY_COLOR, PRIORITY_ICON } from '../utils'

defineProps({ priority: { type: String, default: '' } })
</script>
