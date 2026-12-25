<template>
  <PageFrame subtitle="Ask suppliers for prices, choose a winner per line, then order.">
    <div v-if="src && !src.settings.ready" class="rounded-lg border border-outline-amber-2 bg-surface-amber-1 px-4 py-2 text-sm text-ink-amber-8">
      Set the lead cost center, internal accounts and divisions in
      <button class="underline" @click="openSettings">Settings</button>
      before raising orders or settling.
    </div>
    <div v-if="loadError" class="rounded-lg border border-outline-red-3 bg-surface-red-2 p-3 text-sm text-ink-red-8">{{ loadError }}</div>

    <!-- where each line stands -->
    <div v-if="src" class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-outline-gray-2 bg-surface-base px-4 py-2.5 text-sm">
      <template v-for="(step, i) in steps" :key="step.label">
        <span v-if="i" class="lucide-chevron-right size-3 text-ink-gray-5" />
        <span class="text-ink-gray-6">
          {{ step.label }}
          <span class="ml-0.5 font-semibold tabular-nums" :class="step.count ? step.tone : 'text-ink-gray-5'">{{ step.count }}</span>
        </span>
      </template>
    </div>

    <!-- what the technical team asked to buy or hire and the cost plan does not hold yet: shown only while there is some -->
    <div v-if="src?.requested.length" class="rounded-lg border border-outline-amber-2 bg-surface-amber-1 px-4 py-3 text-sm">
      <p class="font-medium text-ink-gray-9">The technical team needs {{ src.requested.length }} item(s) that are not on the cost plan</p>
      <ul class="mt-2 grid gap-1">
        <li v-for="item in src.requested" :key="item.key">
          <label class="flex items-baseline gap-2">
            <input type="checkbox" :checked="!skipped.has(item.key)" @change="skipped = toggled(skipped, item.key)" />
            <span class="text-ink-gray-9">{{ item.description }}</span>
            <span class="whitespace-nowrap text-ink-gray-7">{{ item.qty }} {{ item.unit }} · {{ item.sourcing }}</span>
            <span class="truncate text-ink-gray-6">{{ item.notes.join(' · ') }}</span>
          </label>
        </li>
      </ul>
      <div v-if="src.editable" class="mt-3 flex flex-wrap items-center gap-2">
        <label class="flex items-center gap-2 text-ink-gray-7">
          Add to
          <select v-model="requestParent" class="cp-input w-64 max-w-full">
            <option v-for="row in clientLines" :key="row.row_key" :value="row.row_key">{{ row.description }}</option>
          </select>
        </label>
        <span class="order-last w-full text-ink-gray-6">Already planned under another name? Leave it out here, and set this item on that cost line.</span>
        <Button :disabled="busy || !requestParent || !wanted.length" @click="act(() => api.addRequested(version, wanted, requestParent), (r) => `Added ${r.added.join(', ')}`)">Add to cost plan</Button>
      </div>
      <p v-else class="mt-2 text-ink-gray-7">This version is locked. Make a change request to add them.</p>
    </div>

    <!-- the one thing to do next -->
    <div v-if="next" class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-outline-gray-2 bg-surface-base px-4 py-3">
      <p class="text-sm text-ink-gray-8">{{ next.text }}</p>
      <div class="flex flex-wrap items-center gap-2">
        <DocLink v-if="src.plan.quotation" doctype="Quotation" :name="src.plan.quotation" label="Quotation" />
        <DocLink v-if="src.plan.sales_order" doctype="Sales Order" :name="src.plan.sales_order" label="Sales Order" />
        <Button v-if="next.label" :variant="next.solid ? 'solid' : 'subtle'" :disabled="next.disabled || busy" @click="next.run()">{{ next.label }}</Button>
        <Button v-if="canSettle" :disabled="busy" @click="act(() => api.settleInternal(version), settleToast)">Settle division work</Button>
      </div>
    </div>

    <!-- one table: each line, and each supplier's bid on it -->
    <div v-if="src" class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
      <table class="cp-freeze cp-freeze-2 w-full min-w-[760px] border-collapse text-sm tabular-nums">
        <thead>
          <tr class="bg-surface-gray-1 text-ink-gray-6">
            <th class="w-9 px-3 py-2 text-center"><input type="checkbox" :checked="allSelected" :disabled="!requestable.length" @change="toggleAll" /></th>
            <th class="min-w-[200px] px-3 py-2 text-left font-normal">Line</th>
            <th class="px-3 py-2 text-left font-normal">Stage</th>
            <th v-for="b in src.bidders" :key="b.supplier" class="min-w-[170px] border-l border-outline-gray-1 px-3 py-2 text-left align-top font-normal">
              <div class="font-medium text-ink-gray-9">{{ b.supplier }}</div>
              <div class="mt-0.5 text-2xs text-ink-gray-6">{{ bidderNote(b) }}</div>
              <div class="mt-1 flex flex-wrap gap-1">
                <DocLink v-for="doc in b.rfq_docs" :key="doc.name" doctype="Request for Quotation" :name="doc.name" label="RFQ" />
              </div>
              <div class="mt-1.5">
                <Button v-if="revisable(b)" size="sm" variant="ghost" :disabled="!src.editable || busy" @click="openBid(b, revisable(b), revisable(b).bids[0])">Revise bid</Button>
                <Button v-else-if="enterable(b)" size="sm" :disabled="!src.editable || busy" @click="openBid(b, enterable(b))">
                  <template #prefix><span class="lucide-plus size-3.5" /></template>
                  Enter bid
                </Button>
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <template v-for="row in shown" :key="row.row_key">
            <tr v-if="row.row_type === 'Category'" :data-line="row.row_key" class="bg-surface-gray-1 font-semibold text-ink-gray-9">
              <td />
              <td class="px-3 py-1.5" :colspan="2 + src.bidders.length + 1" :style="{ paddingLeft: 12 + row.depth * 18 + 'px' }">{{ row.description }}</td>
            </tr>
            <tr
              v-else
              :data-line="row.row_key"
              class="border-t border-outline-gray-1 hover:bg-surface-gray-1"
              :class="row.row_key === focusLine ? '!bg-surface-amber-1' : ''"
            >
              <td class="px-3 py-2 text-center">
                <input v-if="stageOf(row) === 'request'" type="checkbox" :checked="selected.has(row.row_key)" @change="toggle(row.row_key)" />
              </td>
              <td class="px-3 py-2" :style="{ paddingLeft: 12 + row.depth * 18 + 'px' }">
                <div class="text-ink-gray-9">{{ row.description }}</div>
                <div class="text-xs text-ink-gray-6">{{ row.qty }} × plan {{ fmt.number(row.unit_cost) }}</div>
              </td>
              <td class="px-3 py-2">
                <span class="cp-chip" :class="STAGES[stageOf(row)].tone">{{ STAGES[stageOf(row)].label }}</span>
              </td>
              <td v-for="b in src.bidders" :key="b.supplier" class="border-l border-outline-gray-1 px-2 py-1.5">
                <button
                  v-if="bid(row, b)"
                  class="w-full rounded-md px-2 py-1 text-right transition-colors"
                  :class="bidClass(row, b)"
                  :disabled="!choosable(row, b)"
                  :title="cellTitle(row, b)"
                  @click="pick(row, b)"
                >
                  <div class="flex items-center justify-end gap-1.5">
                    <span v-if="isLowest(row, b)" class="text-2xs font-medium uppercase text-ink-green-6">lowest</span>
                    <span class="font-medium">{{ fmt.number(bid(row, b).rate) }}</span>
                  </div>
                  <div class="text-2xs" :class="isPicked(row, b) ? 'font-medium text-ink-green-7' : 'text-ink-gray-6'">{{ cellNote(row, b) }}</div>
                </button>
                <div v-if="bid(row, b)?.supplier_quotation" class="mt-0.5 text-right">
                  <DocLink doctype="Supplier Quotation" :name="bid(row, b).supplier_quotation" label="Bid" />
                </div>
                <span v-else-if="invited(row, b)" class="block px-2 text-right text-xs text-ink-gray-5">awaiting</span>
              </td>
            </tr>
          </template>
          <tr v-if="!shown.length">
            <td :colspan="4 + src.bidders.length" class="px-3 py-8 text-center text-ink-gray-6">
              No lines to quote. In the cost plan, set a line's <b>Cost from</b> to <b>Quote (RFQ)</b> and it appears here.
            </td>
          </tr>
        </tbody>
        <tfoot v-if="src.bidders.length">
          <tr class="border-t border-outline-gray-2 bg-surface-gray-1">
            <td />
            <td class="px-3 py-2 text-ink-gray-6" colspan="2">Purchase orders</td>
            <td v-for="b in src.bidders" :key="b.supplier" class="border-l border-outline-gray-1 px-3 py-2 align-top">
              <div v-for="po in vendorOrders(b)" :key="po.name" class="flex items-center gap-2 py-0.5">
                <DocLink doctype="Purchase Order" :name="po.name" label="PO" />
                <span class="text-xs text-ink-gray-6">{{ po.docstatus === 0 ? 'Draft' : po.status }} · {{ fmt.number(po.grand_total) }}</span>
              </div>
              <Button v-if="toOrder(b).length && orderable" size="sm" class="mt-1" :disabled="busy" title="Draft a PO for this supplier's chosen lines" @click="act(() => api.createPurchaseOrders(version, false, b.supplier), poToast)">Place PO</Button>
              <span v-else-if="!vendorOrders(b).length" class="text-xs text-ink-gray-5">None yet</span>
            </td>
          </tr>
        </tfoot>
      </table>
      <p class="border-t border-outline-gray-1 px-4 py-2 text-xs text-ink-gray-6">
        Click a rate to choose that supplier for the line. A chosen line is locked once its PO is live: cancel the PO in Desk to change it.
      </p>
    </div>

    <!-- planned profit per cost center, one line -->
    <div v-if="src?.cost_centers?.length" class="flex flex-wrap items-center gap-x-6 gap-y-1 text-sm">
      <span class="text-ink-gray-6">Planned profit</span>
      <span v-for="cc in src.cost_centers" :key="cc.cost_center" class="text-ink-gray-7">
        {{ cc.cost_center || 'No lead cost center' }}
        <span class="ml-1 font-semibold tabular-nums" :class="cc.revenue - cc.cost < 0 ? 'text-ink-red-6' : 'text-ink-gray-9'">{{ fmt.money(cc.revenue - cc.cost) }}</span>
      </span>
    </div>

    <BidDialog v-model:ctx="bidCtx" :busy="busy" @save="saveBid" />

    <Dialog v-model="rfqOpen" :options="{ title: `Request quotes for ${selected.size} line(s)`, size: 'xl' }">
      <template #body-content>
        <div class="grid gap-3 text-sm">
          <div class="rounded-lg bg-surface-gray-1 px-3 py-2 text-xs text-ink-gray-6">
            {{ selectedLines.map((row) => `${row.description} × ${row.qty}`).join(' · ') }}
          </div>
          <div class="grid gap-1">
            <span class="text-ink-gray-6">Send to</span>
            <SupplierPicker v-if="rfqOpen" v-model="suppliers" :divisions="src?.divisions || []" />
          </div>
          <label class="grid gap-1">
            <span class="text-ink-gray-6">Message to suppliers</span>
            <textarea v-model="message" rows="2" class="cp-input" placeholder="Event date, venue, delivery terms…" />
          </label>
          <p class="text-xs text-ink-gray-6">Each supplier gets one RFQ for these items and quantities. Their bids appear as columns here.</p>
          <div class="flex justify-end gap-2">
            <Button label="Cancel" @click="rfqOpen = false" />
            <Button variant="solid" :disabled="!suppliers.length || busy" :label="`Request quotes from ${suppliers.length} supplier(s)`" @click="sendRfq" />
          </div>
        </div>
      </template>
    </Dialog>
  </PageFrame>
</template>

<script setup>
import { computed, h, inject, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Button, Dialog, toast } from 'frappe-ui'
import PageFrame from '../components/PageFrame.vue'
import SupplierPicker from '../components/SupplierPicker.vue'
import BidDialog from '../components/BidDialog.vue'
import { api } from '../api'
import { readError } from '../useWorkspace'
import { toggled } from '../sets'

const { ws, fmt, focusVersion, load, deskPath, openPanel, openSettings } = inject('cp')
const route = useRoute()

const src = ref(null)
const loadError = ref(null)
const busy = ref(false)
const selected = ref(new Set())
const version = computed(() => focusVersion.value?.name)

async function refresh() {
  if (!version.value) return
  try {
    src.value = await api.getSourcing(version.value)
    loadError.value = null
  } catch (err) {
    loadError.value = readError(err)
  }
}
watch(version, () => {
  selected.value = new Set()
  refresh()
}, { immediate: true })
// Live with the cost plan: any edit there (or the header's quotation actions) reloads the workspace.
watch(ws, () => refresh())

/* ---------------------------------------------------------------- stages */
/** Only lines priced by Quote (RFQ) are sourced here; Manual and LTA lines are priced in the cost plan. */
const lines = computed(() => (src.value?.rows || []).filter((row) => row.row_type === 'Cost Item' && row.pricing_basis === 'Requirement'))
/** Items the technical team requested: all are ticked until the user leaves one out. */
const skipped = ref(new Set())
const wanted = computed(() => (src.value?.requested || []).map((item) => item.key).filter((key) => !skipped.value.has(key)))
const clientLines = computed(() => (src.value?.rows || []).filter((row) => row.row_type === 'Category' && !row.parent_key))
const requestParent = ref(null)
watch(clientLines, (rows) => {
  if (!rows.some((row) => row.row_key === requestParent.value)) requestParent.value = rows[0]?.row_key || null
})
/** The quote lines and the categories above them, in plan order. */
const shown = computed(() => {
  const rows = src.value?.rows || []
  const keep = new Set()
  const byKey = new Map(rows.map((row) => [row.row_key, row]))
  for (const row of lines.value) {
    for (let at = row; at && !keep.has(at.row_key); at = byKey.get(at.parent_key)) keep.add(at.row_key)
  }
  return rows.filter((row) => keep.has(row.row_key))
})
const quotesOf = (row) => src.value?.quotes[row.row_key] || []
/** The line's Purchase Order while it is not cancelled: a cancelled one frees the line. */
const liveOrder = (row) => (row.purchase_order && src.value?.purchase_orders?.[row.purchase_order]?.docstatus !== 2 ? row.purchase_order : null)

/** request → waiting → choose → chosen → ordered: the one place a line can be. */
function stageOf(row) {
  if (liveOrder(row)) return 'ordered'
  if (row.supplier_quotation) return 'chosen'
  if (!row.rfq) return 'request'
  if (!quotesOf(row).length) return 'waiting'
  return 'choose'
}
const STAGES = {
  request: { label: 'Not requested', tone: 'bg-surface-amber-2 text-ink-amber-8' },
  waiting: { label: 'Waiting for bids', tone: 'bg-surface-gray-2 text-ink-gray-7' },
  choose: { label: 'Choose a bid', tone: 'bg-surface-blue-2 text-ink-blue-8' },
  chosen: { label: 'Chosen', tone: 'bg-surface-green-2 text-ink-green-8' },
  ordered: { label: 'Ordered', tone: 'bg-surface-gray-3 text-ink-gray-8' },
}
const inStage = (stage) => lines.value.filter((row) => stageOf(row) === stage)
const requestable = computed(() => inStage('request'))
const selectedLines = computed(() => lines.value.filter((row) => selected.value.has(row.row_key)))
const allSelected = computed(() => requestable.value.length > 0 && requestable.value.every((row) => selected.value.has(row.row_key)))

const steps = computed(() => [
  { label: 'Not requested', count: inStage('request').length, tone: 'text-ink-amber-8' },
  { label: 'Waiting', count: inStage('waiting').length, tone: 'text-ink-gray-9' },
  { label: 'To choose', count: inStage('choose').length, tone: 'text-ink-blue-8' },
  { label: 'Chosen', count: inStage('chosen').length, tone: 'text-ink-green-8' },
  { label: 'Ordered', count: inStage('ordered').length, tone: 'text-ink-gray-9' },
])

const costLines = () => (src.value?.rows || []).filter((row) => row.row_type === 'Cost Item')
const canOrder = computed(() => src.value?.plan.sales_order_docstatus === 1 && costLines().some((row) => row.supplier && row.unit_cost > 0 && !row.estimate_pct && !row.purchase_order))
const canSettle = computed(() => src.value?.settings.ready && costLines().some((row) => row.internal && row.purchase_order && !row.settlement))
const orderable = computed(() => src.value?.plan.sales_order_docstatus === 1)

/** The one next action, with a sentence saying why. */
const next = computed(() => {
  const s = src.value
  if (!s) return null
  if (!lines.value.length) return { text: 'No lines to quote yet. In the cost plan, set a line\'s Cost from to Quote (RFQ) and it appears here.' }
  const locked = s.editable ? '' : ' The version is locked, so bids and winners can\'t change.'
  if (selected.value.size) {
    return { text: `${selected.value.size} line(s) ticked. Pick the suppliers to ask for prices.`, label: `Request quotes (${selected.value.size})`, run: () => (rfqOpen.value = true), solid: true, disabled: !s.editable }
  }
  const request = inStage('request')
  const choose = inStage('choose')
  const waiting = inStage('waiting')
  const chosen = inStage('chosen')
  if (request.length) return { text: `${request.length} line(s) not requested yet. Tick them, then request quotes.${locked}`, label: `Select ${request.length} line(s)`, run: () => (selected.value = new Set(request.map((row) => row.row_key))), disabled: !s.editable }
  if (choose.length) return { text: `${choose.length} line(s) have bids. Click a rate to choose that supplier, or take the lowest on all.${locked}`, label: `Choose lowest on all (${choose.length})`, run: () => act(() => api.pullQuotes(version.value), (r) => `Picked the lowest bid on ${r.updated.length} line(s)`), disabled: !s.editable }
  if (waiting.length) return { text: `${waiting.length} line(s) waiting for bids. Enter each supplier's bid as it arrives.${locked}` }
  if (canOrder.value) return { text: `${chosen.length} line(s) chosen and ready to order.${locked}`, label: 'Place orders', run: () => act(() => api.createPurchaseOrders(version.value, false), poToast) }
  if (chosen.length) return { text: `${chosen.length} line(s) chosen. Orders are placed when the Sales Order is submitted.${locked}` }
  return { text: `Every line is ordered.${locked}` }
})

const toggle = (key) => {
  selected.value = toggled(selected.value, key)
}
function toggleAll() {
  selected.value = allSelected.value ? new Set() : new Set(requestable.value.map((row) => row.row_key))
}

/* ------------------------------------------------------------------ bids */
/** The bidder's quote for a line: from one of their current bids if it covers the line, else any of theirs. */
function bid(row, bidder) {
  const mine = quotesOf(row).filter((q) => q.supplier === bidder.supplier)
  return mine.find((q) => bidder.current.includes(q.supplier_quotation)) || mine[0] || null
}
const invited = (row, bidder) => (row.rfqs || []).some((rfq) => bidder.rfqs.includes(rfq))
const invitedLines = (bidder) => lines.value.filter((row) => invited(row, bidder))
const wonLines = (bidder) => lines.value.filter((row) => row.supplier_quotation && row.supplier === bidder.supplier)

// by supplier, not bid id: a line keeps its winner even after that supplier revises the bid
const isPicked = (row, bidder) => Boolean(row.supplier_quotation) && row.supplier === bidder.supplier
function isLowest(row, bidder) {
  const rates = quotesOf(row).map((q) => q.rate)
  return rates.length > 1 && bid(row, bidder)?.rate === Math.min(...rates)
}
const choosable = (row, bidder) => Boolean(src.value.editable) && !busy.value && !isPicked(row, bidder) && !liveOrder(row)
function bidClass(row, bidder) {
  if (isPicked(row, bidder)) return 'bg-surface-green-2 text-ink-gray-9'
  return choosable(row, bidder) ? 'text-ink-gray-8 hover:bg-surface-gray-2' : 'text-ink-gray-8'
}
function cellNote(row, bidder) {
  if (isPicked(row, bidder)) return liveOrder(row) ? `Ordered · ${shortName(liveOrder(row))}` : 'Chosen'
  return choosable(row, bidder) ? 'Choose' : ''
}
function cellTitle(row, bidder) {
  if (isPicked(row, bidder)) return 'Chosen for this line'
  if (liveOrder(row)) return 'Ordered: cancel its PO in Desk to change the choice'
  return src.value.editable ? `Choose ${bidder.supplier} for this line` : 'The version is locked'
}

/** Who the supplier is, and where its bid stands. */
function bidderNote(bidder) {
  const head = bidder.internal ? 'Division' : 'External'
  const won = wonLines(bidder).length
  if (won) return `${head} · won ${won} of ${invitedLines(bidder).length}`
  if (bidder.rfq_docs.some((doc) => doc.docstatus === 0 && !doc.bids.length)) return `${head} · RFQ still draft`
  if (bidder.current.length) return `${head} · bid received`
  return `${head} · awaiting bid`
}
/** The RFQ this supplier can still bid on, and the one with a bid to revise. */
const enterable = (bidder) => bidder.rfq_docs.find((doc) => doc.docstatus === 1 && !doc.bids.length)
const revisable = (bidder) => bidder.rfq_docs.find((doc) => doc.bids.length)

function pick(row, bidder) {
  const quote = bid(row, bidder)
  act(() => api.selectQuote(version.value, row.row_key, quote.supplier_quotation), (r) => `${r.row}: using ${r.supplier} at ${fmt.value.number(r.rate)}`)
}

const shortName = (name) => name.replace(/^.*-(\d+)$/, '#$1')
/** A document chip that opens in the side panel. */
const DocLink = (props) =>
  h('a', {
    class: 'cp-chip bg-surface-gray-2 font-mono text-ink-gray-8 hover:bg-surface-gray-3',
    href: deskPath(props.doctype, props.name),
    title: `${props.doctype} ${props.name}`,
    onClick: (event) => {
      event.preventDefault()
      openPanel(props.doctype, props.name)
    },
  }, `${props.label} ${shortName(props.name)}`)
DocLink.props = ['doctype', 'name', 'label']

const vendorOrders = (bidder) => Object.values(src.value?.purchase_orders || {}).filter((po) => po.supplier === bidder.supplier)
const toOrder = (bidder) => costLines().filter((row) => row.supplier === bidder.supplier && row.unit_cost > 0 && !row.estimate_pct && !row.purchase_order)

// "?line=<row_key>" (from the cost plan's sourcing chip): highlight that line and bring it into view
const focusLine = computed(() => route.query.line || null)
watch([focusLine, src], async () => {
  if (!focusLine.value || !src.value) return
  await nextTick()
  document.querySelector(`[data-line="${focusLine.value}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
})

/* --------------------------------------------------------------- actions */
/** Run one sourcing action, show what it did, and refresh both this view and the cost plan. */
async function act(request, describe) {
  busy.value = true
  try {
    const response = await request()
    src.value = response.sourcing
    toast.success(describe(response.result))
    await load()
  } catch (err) {
    toast.error(readError(err))
  } finally {
    busy.value = false
  }
}

const poToast = (r) => `Created ${r.map((po) => po.purchase_order).join(', ')}`
const settleToast = (r) => (r.settled.length ? `Settled ${r.settled.map((s) => s.journal_entry).join(', ')}` : 'Nothing settled') + (r.waiting_submit.length ? `; submit ${r.waiting_submit.join(', ')} first` : '')

// bid entry: the vendor's prices on one RFQ, typed in the BidDialog instead of in Desk
const bidCtx = ref(null)

async function openBid(bidder, rfq, current) {
  try {
    const form = await api.bidForm(version.value, rfq.name, bidder.supplier, current?.name)
    bidCtx.value = {
      ...form,
      supplier: bidder.supplier,
      rfq: rfq.name,
      rfq_label: shortName(rfq.name),
      revise: current?.name || null,
      revise_label: current ? shortName(current.name) : '',
      valid_till: current?.valid_till || '',
    }
  } catch (err) {
    toast.error(readError(err))
  }
}

function saveBid({ submit, rates, valid, files }) {
  const ctx = bidCtx.value
  act(async () => {
    const response = await api.enterBid(version.value, ctx.rfq, ctx.supplier, rates, valid, submit, ctx.revise)
    bidCtx.value = null // the bid is saved: close even if an upload below fails
    for (const file of files) await api.uploadTo('Supplier Quotation', response.result, file)
    return files.length ? { ...response, sourcing: await api.getSourcing(version.value) } : response
  }, (name) => `${ctx.revise ? 'Revised bid' : 'Bid'} ${name} saved for ${ctx.supplier}`)
}

// RFQ dialog
const rfqOpen = ref(false)
const suppliers = ref([])
const message = ref('')

async function sendRfq() {
  rfqOpen.value = false
  await act(() => api.sendRfq(version.value, [...selected.value], suppliers.value, message.value), (name) => `Requested quotes: ${name}`)
  selected.value = new Set()
  suppliers.value = []
}
</script>
