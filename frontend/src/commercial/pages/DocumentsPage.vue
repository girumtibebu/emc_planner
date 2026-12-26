<template>
  <div class="h-full overflow-y-auto bg-surface-base">
    <div class="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-6">
      <!-- summary: how many documents, and the status mix -->
      <header v-if="documents.length">
        <div class="flex items-center gap-2 text-sm text-ink-gray-6">
          <span class="rounded-full bg-surface-gray-2 px-2.5 py-1">{{ documents.length }} linked</span>
          <span v-if="openCount" class="rounded-full bg-surface-blue-2 px-2.5 py-1 text-ink-blue-7">{{ openCount }} open</span>
        </div>
      </header>

      <!-- the plan's own links: what it follows, changed or unlinked here -->
      <section v-if="links.length" class="flex flex-col gap-2">
        <div class="px-1 text-sm font-medium text-ink-gray-6">This plan follows</div>
        <ul class="flex flex-col divide-y divide-outline-gray-1 rounded-xl border border-outline-gray-2">
          <li v-for="row in links" :key="row.doctype" class="flex min-h-11 items-center gap-x-3 gap-y-1 px-4 py-1.5 text-base max-sm:flex-wrap">
            <span class="w-full shrink-0 sm:w-32 text-ink-gray-6">{{ row.doctype }}</span>
            <template v-if="editing?.doctype === row.doctype && !editing.confirm">
              <div class="cp-input flex h-8 max-w-sm flex-1 items-center">
                <LinkInput :doctype="row.doctype" :initial="row.name || ''" @commit="(name) => pick(row, name)" @cancel="editing = null" />
              </div>
            </template>
            <template v-else-if="editing?.doctype === row.doctype">
              <span class="flex-1 text-sm text-ink-gray-8">{{ editing.confirm }}</span>
              <Button size="sm" label="Cancel" @click="editing = null" />
              <Button size="sm" variant="solid" :theme="editing.name ? 'gray' : 'red'" :label="editing.name ? 'Change' : 'Unlink'" :loading="changing" @click="apply()" />
            </template>
            <template v-else>
              <a v-if="row.name" :href="deskPath(row.doctype, row.name)" class="font-mono text-sm text-ink-gray-9 hover:underline" @click.prevent="openPanel(row.doctype, row.name)">{{ row.name }}</a>
              <span v-else class="text-ink-gray-5">Not linked</span>
              <Badge v-if="row.status" :label="row.status" theme="gray" />
              <span class="flex-1" />
              <span v-if="row.locked" class="text-sm text-ink-gray-6">{{ row.locked }}</span>
              <template v-else-if="canWrite">
                <Button size="sm" variant="ghost" :label="row.name ? 'Change' : 'Link'" @click="editing = { doctype: row.doctype }" />
                <Button v-if="row.can_unlink" size="sm" variant="ghost" label="Unlink" @click="ask(row, '')" />
              </template>
            </template>
          </li>
        </ul>
      </section>

      <div v-if="loadingDocs" class="py-8 text-center text-sm text-ink-gray-6">Finding documents…</div>
      <div v-else-if="!documents.length" class="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-outline-gray-3 px-6 py-12 text-center">
        <span class="lucide-files size-8 text-ink-gray-5" />
        <p class="text-sm font-medium text-ink-gray-8">Nothing is linked yet</p>
      </div>

      <!-- every other document in one list, grouped by type in the order a job moves through them -->
      <div v-if="groups.length" class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
        <table class="w-full min-w-[800px] table-fixed border-collapse text-sm tabular-nums">
          <thead>
            <tr class="border-b border-outline-gray-2 bg-surface-gray-1 text-ink-gray-6">
              <th class="w-48 px-4 py-2 text-left font-normal">Document</th>
              <th class="w-44 px-3 py-2 text-left font-normal">Status</th>
              <th class="px-3 py-2 text-left font-normal">Party</th>
              <th class="w-28 px-3 py-2 text-left font-normal">Date</th>
              <th class="w-36 px-4 py-2 text-right font-normal">Total</th>
            </tr>
          </thead>
          <tbody v-for="group in groups" :key="group.type" class="border-b border-outline-gray-2 last:border-0">
            <tr>
              <th colspan="5" scope="rowgroup" class="px-4 pb-1.5 pt-3 text-left text-sm font-medium text-ink-gray-8">
                {{ group.type }} <span class="ml-1 text-xs font-normal text-ink-gray-5">{{ group.items.length }}</span>
              </th>
            </tr>
            <tr
              v-for="doc in group.items"
              :key="doc.name"
              class="cursor-pointer border-t border-outline-gray-1 hover:bg-surface-gray-1"
              @click="openPanel(doc.doctype, doc.name)"
            >
              <td class="truncate px-4 py-2">
                <a :href="deskPath(doc.doctype, doc.name)" class="font-mono text-ink-gray-9 hover:underline" @click.prevent>{{ doc.name }}</a>
              </td>
              <td class="px-3 py-2">
                <span class="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium" :class="statusTone(doc.status)">
                  <span class="size-1.5 rounded-full bg-current" />
                  {{ doc.status }}
                </span>
              </td>
              <td class="truncate px-3 py-2 text-ink-gray-8" :title="doc.party">{{ doc.party }}</td>
              <td class="px-3 py-2 text-ink-gray-7">{{ doc.date }}</td>
              <td class="px-4 py-2 text-right text-ink-gray-8">{{ doc.total == null ? '' : fmt.money(doc.total) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import { Badge, Button, toast } from 'frappe-ui'
import LinkInput from '../components/LinkInput.vue'
import { api } from '../api'
import { readError } from '../useWorkspace'

const { planName, deskPath, fmt, openPanel, load: reloadPlan } = inject('cp')

// the plan's links (Quotation, Sales Order, ...): change or unlink each one
const links = ref([])
const canWrite = ref(false)
async function loadLinks() {
  try {
    const details = await api.getDetails(planName)
    links.value = details.links
    canWrite.value = details.can.write
  } catch (err) {
    toast.error(readError(err))
  }
}
onMounted(loadLinks)

// what changing a link does, said before it happens
const EFFECT = {
  Quotation: 'The plan starts a new version from it; earlier versions stay.',
  'Sales Order': 'The plan makes a Sales Order version from its latest one.',
  Project: 'Costs, orders and invoices will come from the new project. A budget already pushed stays on the old one.',
}
const editing = ref(null) // { doctype, name?, confirm? }
const changing = ref(false)

function ask(row, name) {
  const confirm = name
    ? `${row.name ? `Change ${row.doctype} ${row.name} to ${name}?` : `Link ${row.doctype} ${name}?`} ${EFFECT[row.doctype] || ''}`
    : `Unlink ${row.doctype} ${row.name}? The plan keeps its versions.`
  editing.value = { doctype: row.doctype, name, confirm }
}

function pick(row, name) {
  if (!name || name === row.name) editing.value = null
  else ask(row, name)
}

async function apply() {
  changing.value = true
  const { doctype, name } = editing.value
  try {
    await api.changeLink(planName, doctype, name)
  } catch (err) {
    toast.error(readError(err))
  }
  changing.value = false
  editing.value = null
  await Promise.all([loadLinks(), reloadPlan(), loadDocuments()])
}
// loaded with the tab: the search follows document chains, too slow for every plan load
const documents = ref([])
const loadingDocs = ref(true)
async function loadDocuments() {
  try {
    documents.value = await api.getDocuments(planName)
  } catch (err) {
    toast.error(readError(err))
  } finally {
    loadingDocs.value = false
  }
}
onMounted(loadDocuments)

// the document types in the order a job moves through them
const ORDER = ['CRM Deal', 'Quotation', 'Sales Order', 'Material Request', 'Request for Quotation', 'Supplier Quotation', 'Purchase Order', 'Purchase Receipt', 'Purchase Invoice', 'Delivery Note', 'Payment Request', 'Sales Invoice', 'Payment Entry', 'Journal Entry']

const groups = computed(() => {
  const byType = new Map()
  const above = new Set(links.value.map((row) => `${row.doctype} ${row.name}`)) // shown under "This plan follows"
  for (const doc of documents.value.filter((doc) => !above.has(`${doc.doctype} ${doc.name}`))) {
    if (!byType.has(doc.doctype)) byType.set(doc.doctype, [])
    byType.get(doc.doctype).push(doc)
  }
  return [...byType.entries()]
    .sort(([a], [b]) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99))
    .map(([type, items]) => ({ type, items }))
})

const MONEY = ['Payment Entry', 'Journal Entry'] // submitted is their last step
const openCount = computed(() => documents.value.filter((doc) => !['Closed', 'Completed', 'Cancelled', 'Paid'].includes(doc.status) && !(doc.status === 'Submitted' && MONEY.includes(doc.doctype))).length)

// status colours follow the desk: draft grey, open blue, done green, cancelled red
const TONES = {
  draft: 'bg-surface-gray-2 text-ink-gray-7',
  open: 'bg-surface-blue-2 text-ink-blue-7',
  done: 'bg-surface-green-2 text-ink-green-7',
  cancelled: 'bg-surface-red-2 text-ink-red-7',
  other: 'bg-surface-amber-2 text-ink-amber-7',
}
const statusTone = (status) => {
  const s = (status || '').toLowerCase()
  if (!s) return TONES.draft
  if (s.includes('cancel')) return TONES.cancelled
  if (['draft', 'not started'].includes(s)) return TONES.draft
  if (['completed', 'paid', 'closed', 'delivered', 'billed', 'to bill', 'submitted'].includes(s)) return TONES.done
  if (['open', 'ordered', 'to deliver', 'to receive', 'partially ordered', 'working', 'in progress'].includes(s)) return TONES.open
  return TONES.other
}
</script>
