<template>
  <!-- who does it: the second and third field follow the first -->
  <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
    <FormControl :model-value="activity.kind" type="select" label="Done by" :options="KINDS" @update:model-value="setKind" />
    <FormControl v-if="activity.kind === 'External'" v-model="activity.party" label="Company" placeholder="Company name" />
    <div v-else class="flex flex-col gap-1.5">
      <span class="text-sm text-ink-gray-7">{{ activity.kind === 'Vendor' ? 'Vendor' : 'Department' }}</span>
      <Picker v-model="activity.party" :options="partyOptions(activity.kind)" :label="activity.kind === 'Vendor' ? 'Vendor' : 'Department'">
        <button type="button" class="field" :class="!activity.party && 'text-ink-gray-4'">{{ partyName(activity.kind, activity.party) || (activity.kind === 'Vendor' ? 'Pick a vendor' : 'Pick a department') }}</button>
      </Picker>
    </div>
  </div>
</template>

<script setup>
import { FormControl } from 'frappe-ui'
import { KINDS, partyName, partyOptions } from './state'
import Picker from '../components/Picker.vue'

const activity = defineModel({ type: Object, required: true })
const setKind = (kind) => Object.assign(activity.value, { kind, party: '', team: [], contact: '' })
</script>

<style scoped>
.field {
  @apply h-7 w-full truncate rounded-md bg-surface-gray-2 px-2 text-left text-base text-ink-gray-8 hover:bg-surface-gray-3;
}
</style>
