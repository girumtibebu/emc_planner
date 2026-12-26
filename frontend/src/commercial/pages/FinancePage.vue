<template>
  <PageFrame>
    <template #actions>
      <Button :loading="loading" @click="refresh">
        <template #prefix><span class="lucide-refresh-cw size-3.5" /></template>
        Refresh
      </Button>
    </template>

    <div v-if="loadError" class="rounded-lg border border-outline-red-3 bg-surface-red-2 p-3 text-sm text-ink-red-8">{{ loadError }}</div>

    <!-- the four numbers that matter -->
    <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <div class="cp-stat">
        <span class="cp-stat-label">Contract</span>
        <span class="cp-stat-value">{{ fmt.money(data?.terms.contract || 0) }}</span>
      </div>
      <div class="cp-stat">
        <span class="cp-stat-label">Received</span>
        <span class="cp-stat-value">{{ fmt.money(data?.terms.collected || 0) }}</span>
      </div>
      <div class="cp-stat">
        <span class="cp-stat-label">Remaining</span>
        <span class="cp-stat-value">{{ fmt.money(data?.terms.to_collect || 0) }}</span>
      </div>
      <div class="cp-stat">
        <span class="cp-stat-label">Overdue</span>
        <span class="cp-stat-value" :class="data?.terms.overdue ? '!text-ink-red-6' : ''">{{ fmt.money(data?.terms.overdue || 0) }}</span>
      </div>
    </div>

    <!-- payment terms: one row per term, one main action -->
    <div class="-mb-1 flex items-center justify-between">
      <span class="cp-section-title">Payment terms</span>
      <div class="flex items-center gap-2">
        <a v-if="firstOrder" class="text-xs text-ink-gray-6 underline" :href="deskPath('Sales Order', firstOrder.name)" target="_blank">Edit terms</a>
        <Button size="sm" :disabled="busy || !salesOrder" @click="advanceOpen = true">Take advance</Button>
      </div>
    </div>
    <div class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
      <table class="cp-freeze w-full min-w-[640px] border-collapse text-sm tabular-nums">
        <thead>
          <tr class="border-b border-outline-gray-2 bg-surface-gray-1 text-ink-gray-6">
            <th class="px-3 py-2 text-left font-normal">Term</th>
            <th class="px-3 py-2 text-left font-normal">Due</th>
            <th class="px-3 py-2 text-right font-normal">Amount</th>
            <th class="px-3 py-2 text-left font-normal">Status</th>
            <th class="px-3 py-2 text-right font-normal">Remaining</th>
            <th class="px-3 py-2 text-right font-normal"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!terms.length">
            <td colspan="6" class="px-3 py-3 text-ink-gray-6"><span class="cp-sticky-note">No payment terms yet</span></td>
          </tr>
          <tr v-for="term in terms" :key="term.name" class="border-b border-outline-gray-1 last:border-0">
            <td class="px-3 py-2">
              {{ term.description }}
              <a v-if="term.sales_invoice" class="ml-1 text-xs text-ink-gray-6 underline" :href="deskPath('Sales Invoice', term.sales_invoice)" target="_blank">{{ term.sales_invoice }}</a>
              <a v-if="term.request" class="ml-1 text-xs text-ink-gray-6 underline" :href="deskPath('Payment Request', term.request.name)" target="_blank">{{ term.request.name }} · {{ term.request.status }}</a>
            </td>
            <td class="px-3 py-2" :class="term.overdue ? '!text-ink-red-6' : ''">{{ term.due_date }}</td>
            <td class="px-3 py-2 text-right">{{ fmt.money(term.amount) }}</td>
            <td class="px-3 py-2"><span class="cp-chip" :class="statusTone(term)">{{ statusOf(term) }}</span></td>
            <td class="px-3 py-2 text-right">{{ fmt.money(term.outstanding) }}</td>
            <td class="whitespace-nowrap px-3 py-2 text-right">
              <Button v-if="canRequest(term)" size="sm" :disabled="busy" @click="requestPayment(term)">Request payment</Button>
              <Button v-if="invoiced(term) && term.outstanding > 0" size="sm" variant="solid" class="ml-1" :disabled="busy" @click="receive(term)">Receive</Button>
            </td>
          </tr>
        </tbody>
      </table>
      <div class="flex flex-wrap items-center gap-2 border-t border-outline-gray-1 px-3 py-2 text-xs">
        <span class="text-ink-gray-6">Advances held:</span>
        <span v-if="!data?.terms.advances.length" class="text-ink-gray-6">none</span>
        <a v-for="adv in data?.terms.advances || []" :key="adv.name" class="cp-chip" :href="deskPath('Payment Entry', adv.name)" target="_blank">
          {{ fmt.money(adv.docstatus === 0 ? adv.paid_amount : adv.unallocated) }} · {{ adv.name }}{{ adv.docstatus === 0 ? ' · draft' : '' }}
        </a>
      </div>
    </div>

    <!-- drafts waiting for finance: approving submits them -->
    <div v-if="data?.terms.awaiting_approval.length" class="rounded-xl border border-outline-amber-2 bg-surface-amber-1 p-3">
      <span class="cp-section-title">Awaiting finance approval</span>
      <div class="mt-2 flex flex-wrap gap-2 text-xs">
        <span v-for="doc in data.terms.awaiting_approval" :key="doc.name" class="cp-chip bg-surface-base text-ink-gray-8">
          {{ doc.doctype === 'Payment Entry' ? 'Payment' : 'Invoice' }} {{ doc.name }} · {{ fmt.money(doc.amount) }}
          <a class="ml-1 underline" :href="deskPath(doc.doctype, doc.name)" target="_blank">Desk</a>
          <button class="ml-2 font-medium text-ink-gray-9 underline" :disabled="busy" @click="approve(doc)">Approve</button>
        </span>
      </div>
    </div>

    <!-- invoices and orders: links only, ERPNext holds the detail -->
    <div class="flex flex-wrap items-center gap-2 text-xs text-ink-gray-6">
      <span>Sales Order:</span>
      <a v-for="order in data?.billing.orders || []" :key="order.name" class="cp-chip" :href="deskPath('Sales Order', order.name)" target="_blank">
        {{ order.name }} · {{ docLabel(order) }}
      </a>
      <span v-if="!data?.billing.orders.length" class="text-ink-gray-6">none yet</span>
      <span class="ml-2">Invoices:</span>
      <a v-for="inv in data?.billing.invoices || []" :key="inv.name" class="cp-chip" :class="docTone(inv)" :href="deskPath('Sales Invoice', inv.name)" target="_blank">
        {{ inv.name }} · {{ inv.docstatus === 0 ? 'Draft' : inv.status }}
      </a>
      <span v-if="!data?.billing.invoices.length" class="text-ink-gray-6">none yet</span>
    </div>

    <!-- suppliers -->
    <span class="cp-section-title -mb-1">Suppliers</span>
    <div class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
      <table class="cp-freeze w-full min-w-[820px] border-collapse text-sm tabular-nums">
        <thead>
          <tr class="border-b border-outline-gray-2 bg-surface-gray-1 text-ink-gray-6">
            <th class="px-3 py-2 text-left font-normal">Purchase Order</th>
            <th class="px-3 py-2 text-left font-normal">Supplier</th>
            <th class="px-3 py-2 text-right font-normal">Amount</th>
            <th class="px-3 py-2 text-right font-normal">Invoiced</th>
            <th class="px-3 py-2 text-right font-normal">Paid</th>
            <th class="px-3 py-2 text-right font-normal">Advance</th>
            <th class="px-3 py-2 text-right font-normal"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!data?.purchasing.length"><td colspan="7" class="px-3 py-3 text-ink-gray-6"><span class="cp-sticky-note">No Purchase Orders yet</span></td></tr>
          <template v-for="po in data?.purchasing || []" :key="po.name">
            <tr class="border-b border-outline-gray-1">
              <td class="px-3 py-2">
                <a class="underline" :href="deskPath('Purchase Order', po.name)" target="_blank">{{ po.name }}</a>
                <span class="ml-2 text-xs text-ink-gray-6">{{ docLabel(po) }}</span>
              </td>
              <td class="px-3 py-2">{{ po.supplier }}</td>
              <td class="px-3 py-2 text-right">{{ fmt.money(po.grand_total) }}</td>
              <td class="px-3 py-2 text-right">{{ fmt.money(po.invoiced) }}</td>
              <td class="px-3 py-2 text-right">{{ fmt.money(po.paid) }}</td>
              <td class="px-3 py-2 text-right">{{ fmt.money(po.advance_paid) }}</td>
              <td class="whitespace-nowrap px-3 py-2 text-right">
                <Button v-if="po.can_approve" size="sm" variant="solid" :disabled="busy" title="Submits this Purchase Order" @click="approve({ doctype: 'Purchase Order', name: po.name })">Approve</Button>
                <template v-else-if="!po.division">
                  <Button size="sm" class="mr-1" :disabled="!open(po) || po.per_billed >= 100 || busy" @click="draft(() => api.draftPurchaseInvoice(planName, po.name), 'Purchase Invoice')">
                    Draft invoice
                  </Button>
                  <Button size="sm" :disabled="!open(po) || busy" @click="draft(() => api.draftAdvance(planName, po.name), 'Payment Entry')">Advance</Button>
                </template>
              </td>
            </tr>
            <tr v-if="po.invoices.length || po.payments.length" class="border-b border-outline-gray-1">
              <td colspan="7" class="px-3 pb-2">
                <div class="flex flex-wrap gap-2 text-xs">
                  <a v-for="inv in po.invoices" :key="inv.name" class="cp-chip" :class="docTone(inv)" :href="deskPath('Purchase Invoice', inv.name)" target="_blank">
                    {{ inv.name }} · {{ inv.docstatus === 0 ? 'Draft' : inv.status }} · {{ fmt.money(inv.grand_total) }}
                  </a>
                  <a v-for="pay in po.payments" :key="pay.name" class="cp-chip" :class="docTone(pay)" :href="deskPath('Payment Entry', pay.name)" target="_blank">
                    {{ pay.name }} · {{ pay.docstatus === 0 ? 'Draft' : 'Paid' }} · {{ fmt.money(pay.paid_amount) }}
                  </a>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>

    <!-- line expenses -->
    <span class="cp-section-title -mb-1">Expenses on lines</span>
    <div class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
      <table class="cp-freeze w-full min-w-[560px] border-collapse text-sm tabular-nums">
        <thead>
          <tr class="border-b border-outline-gray-2 bg-surface-gray-1 text-ink-gray-6">
            <th class="px-3 py-2 text-left font-normal">Line</th>
            <th class="px-3 py-2 text-left font-normal">For</th>
            <th class="px-3 py-2 text-right font-normal">Amount</th>
            <th class="px-3 py-2 text-left font-normal">Journal Entry</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!data?.expenses.length">
            <td colspan="4" class="px-3 py-3 text-ink-gray-6"><span class="cp-sticky-note">No expenses yet</span></td>
          </tr>
          <tr v-for="exp in data?.expenses || []" :key="exp.name" class="border-b border-outline-gray-1 last:border-0">
            <td class="px-3 py-2">{{ lineName(exp.row_key) }}</td>
            <td class="px-3 py-2">{{ exp.description }}</td>
            <td class="px-3 py-2 text-right">{{ fmt.money(exp.amount) }}</td>
            <td class="px-3 py-2">
              <a class="cp-chip" :class="docTone(exp)" :href="deskPath('Journal Entry', exp.journal_entry)" target="_blank">
                {{ exp.journal_entry }} · {{ docLabel(exp) }}
              </a>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <PaymentDialog v-if="payment" v-model="paymentOpen" :kind="payment.kind" :target="payment.target" :outstanding="payment.outstanding" :plan-name="planName" @saved="refresh" />
    <PaymentDialog v-if="salesOrder" v-model="advanceOpen" kind="advance" :target="salesOrder.name" :plan-name="planName" @saved="refresh" />
  </PageFrame>
</template>

<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import PageFrame from '../components/PageFrame.vue'
import PaymentDialog from '../components/PaymentDialog.vue'
import { api } from '../api'
import { readError } from '../useWorkspace'

const { ws, planName, fmt, deskPath, load } = inject('cp')
const data = ref(null)
const loading = ref(false)
const busy = ref(false)
const loadError = ref(null)
const paymentOpen = ref(false)
const advanceOpen = ref(false)
const payment = ref(null)

/** The plan's submitted, running Sales Order: the one advances are taken on. */
const salesOrder = computed(() => data.value?.billing.orders.find((order) => open(order)) || null)
const firstOrder = computed(() => data.value?.billing.orders[0] || null)

const ordered = computed(() => firstOrder.value?.docstatus === 1)
/** An order without terms shows as one row for the whole order. */
const terms = computed(() => {
  const { terms = [], whole_order: whole } = data.value?.terms || {}
  return whole ? [{ ...whole, whole: true }] : terms
})
const invoiced = (term) => term.sales_invoice && term.invoice_status !== 'Draft'
/** Asked for once, before or after its invoice. An invoice that still owes after a paid request is asked for again. */
const canRequest = (term) => ordered.value && term.outstanding > 0 && (!term.request || (term.request.status === 'Paid' && invoiced(term)))

/** One word per term, from what ERPNext holds for its invoice. */
function statusOf(term) {
  if (!term.sales_invoice) return term.whole ? 'Not invoiced' : 'Scheduled'
  if (term.invoice_status === 'Draft') return 'Awaiting approval'
  if (term.outstanding <= 0) return 'Paid'
  if (term.overdue) return 'Overdue'
  return term.paid > 0 ? 'Part paid' : 'Invoiced'
}
const statusTone = (term) => {
  const status = statusOf(term)
  if (status === 'Paid') return 'bg-surface-green-2 text-ink-green-8'
  if (status === 'Overdue') return 'bg-surface-red-2 text-ink-red-8'
  return 'bg-surface-gray-2 text-ink-gray-7'
}

/** Finance approves a draft invoice, payment or order, which submits it in ERPNext. */
async function approve(doc) {
  busy.value = true
  try {
    if (doc.doctype === 'Purchase Order') await api.approvePurchaseOrder(planName, doc.name)
    else if (doc.doctype === 'Payment Entry') await api.approvePayment(planName, doc.name)
    else await api.approveInvoice(planName, doc.name)
    toast.success(`${doc.name} approved`)
    await refresh()
  } catch (err) {
    toast.error(readError(err))
  } finally {
    busy.value = false
  }
}

function receive(term) {
  payment.value = { kind: 'invoice', target: term.sales_invoice, outstanding: data.value.billing.invoices.find((inv) => inv.name === term.sales_invoice)?.outstanding_amount ?? term.outstanding }
  paymentOpen.value = true
}

/** Drafts the Payment Request of a term, or of the whole order, and opens it in Desk to print or send. */
async function requestPayment(term) {
  busy.value = true
  try {
    const name = await api.requestPayment(planName, term.name)
    toast.success(`Payment Request ${name} drafted`)
    window.open(deskPath('Payment Request', name), '_blank')
    await refresh()
  } catch (err) {
    toast.error(readError(err))
  } finally {
    busy.value = false
  }
}

const docLabel = (doc) => ['Draft', doc.status || 'Submitted', 'Cancelled'][doc.docstatus]
const docTone = (doc) => (doc.docstatus === 0 ? 'bg-surface-amber-2 text-ink-amber-8' : 'bg-surface-gray-2 text-ink-gray-7')
/** Submitted and still running: closed, completed or cancelled orders take no new invoices or advances. */
const open = (order) => order.docstatus === 1 && !['Closed', 'Completed', 'Cancelled'].includes(order.status)
const lineName = (key) => ws.value?.rows.find((row) => row.row_key === key)?.description || key

async function refresh() {
  loading.value = true
  try {
    data.value = await api.getFinance(planName)
    loadError.value = null
  } catch (err) {
    loadError.value = readError(err)
  } finally {
    loading.value = false
  }
}

/** Draft an ERPNext document, open it in Desk for finance to check and submit, and show it here. */
async function draft(action, doctype) {
  busy.value = true
  try {
    const name = await action()
    toast.success(`${doctype} ${name} drafted`)
    window.open(deskPath(doctype, name), '_blank')
    await Promise.all([refresh(), load()])
  } catch (err) {
    toast.error(readError(err))
  } finally {
    busy.value = false
  }
}

onMounted(refresh)
</script>
