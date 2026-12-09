<template>
  <Dialog v-model="open" :options="{ title: title, size: 'sm' }">
    <template #body-content>
      <div class="grid gap-3">
        <p class="text-sm text-ink-gray-6">{{ hint }}</p>
        <label class="grid gap-1 text-sm">
          <span class="text-ink-gray-6">Amount received</span>
          <input v-model="amount" class="cp-input" inputmode="decimal" placeholder="0" />
        </label>
        <label class="grid gap-1 text-sm">
          <span class="text-ink-gray-6">Reference (optional)</span>
          <input v-model="reference" class="cp-input" placeholder="Cheque or transfer number" />
        </label>
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button @click="open = false">Cancel</Button>
        <Button variant="solid" :loading="busy" :disabled="!(parseNumber(amount) > 0)" @click="save">{{ kind === 'advance' ? 'Take advance' : 'Receive' }}</Button>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Dialog, toast } from 'frappe-ui'
import { api } from '../api'
import { parseNumber } from '../format'
import { readError } from '../useWorkspace'

const open = defineModel({ type: Boolean })
// kind: 'invoice' pays one invoice (target = its name); 'advance' takes money on the Sales Order (target = its name)
const props = defineProps({ kind: String, target: String, planName: String, outstanding: Number })
const emit = defineEmits(['saved'])

const amount = ref('')
const reference = ref('')
const busy = ref(false)

const title = computed(() => (props.kind === 'advance' ? 'Take an advance' : 'Receive payment'))
const hint = computed(() =>
  props.kind === 'advance'
    ? 'Saved as a draft. Once finance approves it, it is held on the order and applied to the next invoice.'
    : `Still due: ${props.outstanding ?? 0}. Saved as a draft until finance approves it.`,
)

watch(open, (value) => {
  if (!value) return
  amount.value = props.kind === 'invoice' && props.outstanding ? String(props.outstanding) : ''
  reference.value = ''
})

async function save() {
  busy.value = true
  try {
    const amountValue = parseNumber(amount.value)
    const entry = props.kind === 'advance'
      ? await api.registerAdvance(props.planName, props.target, amountValue, reference.value)
      : await api.registerPayment(props.planName, props.target, amountValue, reference.value)
    toast.success(`Payment Entry ${entry} saved as a draft for finance to approve.`)
    open.value = false
    emit('saved', entry)
  } catch (err) {
    toast.error(readError(err))
  } finally {
    busy.value = false
  }
}
</script>
