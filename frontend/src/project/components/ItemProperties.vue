<template>
  <!-- the item's properties, then who created it and when; labels share ItemProps' 6rem lane -->
  <div>
    <div class="mb-2 text-sm font-medium text-ink-gray-7">Properties</div>
    <ItemProps :item="item" vertical @save="(patch) => emit('save', patch)" />
    <dl class="mt-3 flex flex-col gap-1 border-t border-outline-gray-1 pt-3 text-sm">
      <div class="flex min-h-7 items-center gap-2">
        <dt class="w-24 shrink-0 text-ink-gray-6">Created</dt>
        <dd class="min-w-0 truncate text-ink-gray-7" :title="exact(item.creation)">
          {{ item.owner_name || memberName(item.owner) }} · {{ timeAgo(item.creation) }}
        </dd>
      </div>
      <div class="flex min-h-7 items-center gap-2">
        <dt class="w-24 shrink-0 text-ink-gray-6">Updated</dt>
        <dd class="min-w-0 truncate text-ink-gray-7" :title="exact(item.modified)">{{ timeAgo(item.modified) }}</dd>
      </div>
    </dl>
  </div>
</template>

<script setup>
import ItemProps from './ItemProps.vue'
import { memberName } from '../store'
import { timeAgo, toDate } from '../utils'

defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['save'])
const exact = (value) => toDate(value)?.toLocaleString() || ''
</script>
