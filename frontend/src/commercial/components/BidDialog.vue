<template>
  <Dialog v-model="open" :options="{ title: title, size: '2xl' }">
    <template #body-content>
      <div v-if="ctx" class="grid gap-5 text-sm">
        <p class="text-ink-gray-6">
          Prices quoted on RFQ {{ ctx.rfq_label }}, in {{ ctx.currency }}. Leave a rate empty for an item the vendor did not quote.
        </p>

        <div class="overflow-hidden rounded-lg border border-outline-gray-2">
          <table class="w-full tabular-nums">
            <thead class="bg-surface-gray-1 text-xs text-ink-gray-6">
              <tr>
                <th class="px-3 py-2 text-left font-medium">Item</th>
                <th class="px-3 py-2 text-right font-medium">Qty</th>
                <th class="w-36 px-3 py-2 text-right font-medium">Rate</th>
                <th class="px-3 py-2 text-right font-medium">Amount</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-outline-gray-1">
              <tr v-for="item in rows" :key="item.rfq_item">
                <td class="px-3 py-2">
                  <div class="text-ink-gray-9">{{ item.description }}</div>
                  <div v-if="item.item_code && item.item_code !== item.description" class="text-xs text-ink-gray-5">{{ item.item_code }}</div>
                </td>
                <td class="px-3 py-2 text-right text-ink-gray-7">{{ item.qty }} {{ item.uom }}</td>
                <td class="px-3 py-1.5">
                  <input
                    v-model.number="item.rate"
                    type="number"
                    min="0"
                    step="any"
                    placeholder="—"
                    :aria-label="`Rate for ${item.description}`"
                    class="h-8 w-full rounded-md border border-outline-gray-2 bg-surface-base px-2 text-right text-sm text-ink-gray-9 placeholder:text-ink-gray-4 focus:border-outline-gray-4 focus:outline-none"
                  />
                </td>
                <td class="px-3 py-2 text-right text-ink-gray-8">{{ item.rate > 0 ? fmt.number(item.rate * item.qty) : '—' }}</td>
              </tr>
            </tbody>
            <tfoot class="border-t border-outline-gray-2 bg-surface-gray-1">
              <tr>
                <td colspan="3" class="px-3 py-2 text-right text-ink-gray-6">Bid total</td>
                <td class="px-3 py-2 text-right font-semibold text-ink-gray-9">{{ fmt.number(total) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
          <div class="grid content-start gap-1.5">
            <span class="text-xs font-medium text-ink-gray-6">Valid till</span>
            <DatePicker v-model="valid" placeholder="Pick a date" />
          </div>
          <div class="grid content-start gap-1.5">
            <span class="text-xs font-medium text-ink-gray-6">Vendor's documents</span>
            <label class="flex cursor-pointer items-center gap-2 rounded-md border border-dashed border-outline-gray-3 px-3 py-2 text-ink-gray-6 hover:bg-surface-gray-1">
              <span class="lucide-paperclip size-3.5" />
              <span>{{ files.length ? `${files.length} file${files.length > 1 ? 's' : ''} attached` : 'Attach files' }}</span>
              <input type="file" multiple class="hidden" @change="files = [...$event.target.files]" />
            </label>
          </div>
        </div>

        <p v-if="ctx.revise" class="rounded-md bg-surface-amber-1 px-3 py-2 text-xs text-ink-amber-8">
          Saves a new quotation; {{ ctx.revise_label }} stays on record as revised. Lines already priced from it keep that price until you pick the new bid.
        </p>

        <div class="flex justify-end gap-2 border-t border-outline-gray-1 pt-4">
          <Button variant="ghost" @click="open = false">Cancel</Button>
          <Button variant="subtle" :disabled="!ready || busy" @click="save(false)">Save draft</Button>
          <Button variant="solid" :disabled="!ready || busy" :loading="busy" @click="save(true)">Save and submit</Button>
        </div>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, inject, ref, watch } from 'vue'
import { Button, DatePicker, Dialog } from 'frappe-ui'

/**
 * Enter or revise a vendor's bid on one RFQ: the rates typed here, the valid-till date and the vendor's files.
 * ctx: { supplier, rfq, rfq_label, revise, revise_label, currency, valid_till, items } or null when closed.
 * Emits save({ submit, rates, valid, files }); the parent saves and closes it by clearing ctx.
 */
const { fmt } = inject('cp')
const ctx = defineModel('ctx', { type: Object, default: null })
const props = defineProps({ busy: Boolean })
const emit = defineEmits(['save'])

const rows = ref([])
const valid = ref('')
const files = ref([])

watch(ctx, (value) => {
  rows.value = (value?.items || []).map((item) => ({ ...item }))
  valid.value = value?.valid_till || ''
  files.value = []
}, { immediate: true })

const open = computed({
  get: () => Boolean(ctx.value),
  set: (value) => {
    if (!value) ctx.value = null
  },
})
const title = computed(() => (ctx.value ? `${ctx.value.revise ? 'Revise' : 'Enter'} bid · ${ctx.value.supplier}` : 'Bid'))
const total = computed(() => rows.value.reduce((sum, item) => sum + (item.rate > 0 ? item.rate * item.qty : 0), 0))
const ready = computed(() => rows.value.some((item) => item.rate > 0))

function save(submit) {
  const rates = Object.fromEntries(rows.value.filter((item) => item.rate > 0).map((item) => [item.rfq_item, item.rate]))
  emit('save', { submit, rates, valid: valid.value, files: files.value })
}
</script>
