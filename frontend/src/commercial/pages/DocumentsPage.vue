<template>
  <div class="h-full overflow-y-auto bg-surface-base">
    <div class="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-6">
      <!-- summary: how many documents, and the status mix -->
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-ink-gray-9">Documents</h2>
          <p class="text-sm text-ink-gray-6">Everything this plan follows, from quotation to payment.</p>
        </div>
        <div class="flex items-center gap-2 text-sm text-ink-gray-6">
          <span class="rounded-full bg-surface-gray-2 px-2.5 py-1">{{ documents.length }} linked</span>
          <span v-if="openCount" class="rounded-full bg-surface-blue-2 px-2.5 py-1 text-ink-blue-7">{{ openCount }} open</span>
        </div>
      </header>

      <div v-if="!documents.length" class="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-outline-gray-3 px-6 py-12 text-center">
        <span class="lucide-files size-8 text-ink-gray-5" />
        <p class="text-sm font-medium text-ink-gray-8">Nothing is linked yet</p>
        <p class="max-w-sm text-sm text-ink-gray-6">Quotations, orders, purchases and payments appear here as they are made.</p>
      </div>

      <!-- one group per document type: its documents as cards -->
      <section v-for="group in groups" :key="group.type" class="flex flex-col gap-2">
        <div class="flex items-center gap-2 px-1">
          <span class="text-xs font-medium uppercase tracking-wide text-ink-gray-6">{{ group.type }}</span>
          <span class="text-xs text-ink-gray-5">{{ group.items.length }}</span>
        </div>
        <div class="grid gap-2 md:grid-cols-2">
          <article
            v-for="doc in group.items"
            :key="doc.doctype + doc.name"
            class="group flex items-center gap-3 rounded-xl border border-outline-gray-2 bg-surface-base px-4 py-3 shadow-2xs transition-colors hover:border-outline-gray-4"
          >
            <div class="min-w-0 flex-1">
              <div class="truncate font-mono text-sm font-medium text-ink-gray-9">{{ doc.name }}</div>
              <div class="mt-1.5 flex items-center gap-2">
                <span
                  class="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium"
                  :class="statusTone(doc.status).chip"
                >
                  <span class="size-1.5 rounded-full" :class="statusTone(doc.status).dot" />
                  {{ doc.status || 'No status' }}
                </span>
              </div>
            </div>
            <a
              :href="deskPath(doc.doctype, doc.name)"
              target="_blank"
              rel="noopener"
              class="flex size-8 shrink-0 items-center justify-center rounded-md text-ink-gray-6 transition-colors hover:bg-surface-gray-2 hover:text-ink-gray-9"
              :title="`Open ${doc.name} in the desk`"
              :aria-label="`Open ${doc.name} in the desk`"
            >
              <span class="lucide-external-link size-4" />
            </a>
          </article>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, inject } from 'vue'

const { ws, deskPath } = inject('cp')
const documents = computed(() => ws.value?.plan?.documents || [])

// the document types in the order a job moves through them
const ORDER = ['CRM Deal', 'Quotation', 'Project', 'Sales Order', 'Task', 'Material Request', 'Request for Quotation', 'Supplier Quotation', 'Purchase Order', 'Purchase Receipt', 'Purchase Invoice', 'Delivery Note', 'Sales Invoice', 'Payment Entry', 'Journal Entry', 'Timesheet', 'Expense Claim']

const groups = computed(() => {
  const byType = new Map()
  for (const doc of documents.value) {
    if (!byType.has(doc.doctype)) byType.set(doc.doctype, [])
    byType.get(doc.doctype).push(doc)
  }
  return [...byType.entries()]
    .sort(([a], [b]) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99))
    .map(([type, items]) => ({ type, items }))
})

const openCount = computed(() => documents.value.filter((doc) => !['Closed', 'Completed', 'Cancelled', 'Paid'].includes(doc.status)).length)

// status colours follow the desk: draft grey, open blue, done green, cancelled red
const TONES = {
  draft: { chip: 'bg-surface-gray-2 text-ink-gray-7', dot: 'bg-ink-gray-4' },
  open: { chip: 'bg-surface-blue-2 text-ink-blue-7', dot: 'bg-ink-blue-5' },
  done: { chip: 'bg-surface-green-2 text-ink-green-7', dot: 'bg-ink-green-5' },
  cancelled: { chip: 'bg-surface-red-2 text-ink-red-7', dot: 'bg-ink-red-5' },
  other: { chip: 'bg-surface-amber-2 text-ink-amber-7', dot: 'bg-ink-amber-5' },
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
