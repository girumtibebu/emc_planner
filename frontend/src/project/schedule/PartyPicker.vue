<template>
  <!-- who does it, in one chip: our department, a vendor, or an external company typed as text -->
  <Popover align="start" @update:open="(open) => open && start()">
    <template #trigger><slot /></template>
    <template #default="{ close }">
      <div class="w-64 p-1" @click.stop>
        <TabButtons v-model="kind" :options="KINDS.map((name) => ({ label: name, value: name }))" class="mb-1" />
        <TextInput
          v-model="text"
          size="sm"
          class="mb-1 w-full"
          :placeholder="kind === 'External' ? 'Company name' : `Search ${kind === 'Vendor' ? 'vendors' : 'departments'}…`"
          @keydown.enter.prevent="kind === 'External' && pick(text.trim(), close)"
        />
        <Button v-if="kind === 'External'" class="w-full" label="Use this company" :disabled="!text.trim()" @click="pick(text.trim(), close)" />
        <div v-else class="max-h-64 overflow-y-auto">
          <button v-for="option in found" :key="option.value" class="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-ink-gray-8 hover:bg-surface-gray-2" @click="pick(option.value, close)">
            <span class="min-w-0 flex-1 truncate">{{ option.label }}</span>
            <span v-if="kind === activity.kind && option.value === activity.party" class="lucide-check size-4 text-ink-gray-7" />
          </button>
          <p v-if="!found.length" class="px-2 py-1.5 text-sm text-ink-gray-5">No match</p>
        </div>
      </div>
    </template>
  </Popover>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Popover, TabButtons, TextInput } from 'frappe-ui'
import { KINDS, partyOptions, updateActivity } from './state'

const props = defineProps({ activity: { type: Object, required: true } })
const kind = ref('Internal')
const text = ref('')

function start() {
  kind.value = props.activity.kind
  text.value = kind.value === 'External' ? props.activity.party : ''
}
watch(kind, () => (text.value = ''), { flush: 'sync' })

const found = computed(() => partyOptions(kind.value).filter((option) => option.label.toLowerCase().includes(text.value.trim().toLowerCase())))
function pick(party, close) {
  if (!party) return
  updateActivity(props.activity.id, { kind: kind.value, party })
  close()
}
</script>
