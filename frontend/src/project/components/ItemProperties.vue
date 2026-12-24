<template>
  <div>
    <div class="mb-2 text-sm font-medium text-ink-gray-7">Properties</div>
    <ItemProps :item="item" :can="can" vertical @save="(patch) => emit('save', patch)" />
  </div>
</template>

<script setup>
import ItemProps from './ItemProps.vue'

defineProps({ item: { type: Object, required: true }, can: { type: Object, default: null } })
const emit = defineEmits(['save'])
</script>
