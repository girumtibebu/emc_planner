<template>
  <!-- A project with no commercial plan: take the plan of a quotation or sales order, or start an empty one -->
  <Dialog :model-value="modelValue" :options="{ title: 'Link a commercial plan', size: '3xl' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div class="flex flex-col gap-3">
        <p class="text-sm text-ink-gray-6">
          This project has no commercial plan yet. Pick the quotation or sales order it comes from: the project joins that document's plan, or a plan starts from it.
        </p>
        <div class="flex items-center gap-2">
          <div class="flex rounded-md bg-surface-gray-2 p-0.5" role="tablist">
            <button
              v-for="kind in KINDS"
              :key="kind"
              role="tab"
              :aria-selected="doctype === kind"
              class="h-7 rounded px-3 text-sm"
              :class="doctype === kind ? 'bg-surface-base text-ink-gray-9 shadow-sm' : 'text-ink-gray-6 hover:text-ink-gray-8'"
              @click="doctype = kind"
            >
              {{ kind }}s
            </button>
          </div>
          <TextInput v-model="txt" class="flex-1" size="sm" placeholder="Search by number or customer" aria-label="Search" />
        </div>
        <ul class="flex max-h-80 flex-col overflow-auto rounded-lg border border-outline-gray-2">
          <li v-if="loading" class="p-4 text-center text-sm text-ink-gray-6">Loading…</li>
          <li v-else-if="!rows.length" class="p-4 text-center text-sm text-ink-gray-6">No {{ doctype.toLowerCase() }}s found.</li>
          <li v-for="row in rows" :key="row.name" class="border-b border-outline-gray-1 last:border-0">
            <button
              class="flex w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-surface-gray-1 disabled:cursor-not-allowed disabled:opacity-60"
              :class="picked === row.name ? 'bg-surface-gray-2' : ''"
              :disabled="Boolean(row.plan_project)"
              @click="picked = row.name"
            >
              <span class="w-32 shrink-0 font-mono text-xs text-ink-gray-8">{{ row.name }}</span>
              <span class="flex-1 truncate text-ink-gray-9">{{ row.customer_name || row.party }}</span>
              <span class="w-28 shrink-0 text-right tabular-nums text-ink-gray-7">{{ money(row) }}</span>
              <span class="w-32 shrink-0 truncate text-right text-ink-gray-6">{{ note(row) }}</span>
            </button>
          </li>
        </ul>
      </div>
    </template>
    <template #actions>
      <div class="flex items-center gap-2">
        <Button label="Start an empty plan" :loading="busy === 'empty'" @click="link(null)" />
        <div class="flex-1" />
        <Button label="Cancel" @click="emit('update:modelValue', false)" />
        <Button variant="solid" label="Link plan" :disabled="!picked" :loading="busy === 'pick'" @click="link(picked)" />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { Button, Dialog, TextInput, call } from 'frappe-ui'
import { fail } from '../store'

const LINKING = 'emc_planner.commercial.api.linking.'
const KINDS = ['Quotation', 'Sales Order']
const props = defineProps({ modelValue: Boolean, project: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue', 'linked'])

const doctype = ref('Quotation')
const txt = ref('')
const rows = ref([])
const picked = ref('')
const loading = ref(false)
const busy = ref('')
let timer = null

const money = (row) => (row.grand_total == null ? '' : `${Number(row.grand_total).toLocaleString(undefined, { maximumFractionDigits: 0 })} ${row.currency || ''}`)
const note = (row) => (row.plan_project ? `Plan of ${row.plan_project}` : row.plan ? `Has plan ${row.plan}` : row.status || '')

async function load() {
  loading.value = true
  try {
    rows.value = await call(LINKING + 'project_link_options', { project: props.project, doctype: doctype.value, txt: txt.value })
  } catch (err) {
    rows.value = []
    fail(err)
  } finally {
    loading.value = false
  }
}

watch(() => props.modelValue, (open) => open && ((picked.value = ''), (txt.value = ''), load()))
watch(doctype, () => ((picked.value = ''), load()))
watch(txt, () => {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})

async function link(name) {
  if (busy.value) return
  busy.value = name ? 'pick' : 'empty'
  try {
    const plan = await call(LINKING + 'link_project', { project: props.project, doctype: name ? doctype.value : undefined, name: name || undefined })
    emit('update:modelValue', false)
    emit('linked', plan)
  } catch (err) {
    fail(err)
  } finally {
    busy.value = ''
  }
}
</script>
