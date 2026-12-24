<template>
  <!-- An item for people: its name, then its code small. An item with no other name shows its code only. -->
  <span class="inline-flex max-w-full items-baseline gap-2" :title="named ? `${name} (${code})` : code">
    <span class="truncate">{{ named ? name : code }}</span>
    <span v-if="named" class="max-w-[45%] shrink-0 truncate text-xs text-ink-gray-6">{{ code }}</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ code: { type: String, default: '' }, name: { type: String, default: '' } })
const named = computed(() => Boolean(props.name) && props.name !== props.code)
</script>
