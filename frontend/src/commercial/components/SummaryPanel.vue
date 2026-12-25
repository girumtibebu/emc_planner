<template>
  <div class="cp-card overflow-hidden">
    <!-- before winning: price, estimate, profit, margin (vs the last round sent);
         after winning: the agreed budget and what has been ordered and spent against it -->
    <div class="grid" :class="columns">
      <div class="stat">
        <span class="stat-label">Client price</span>
        <span class="stat-value">{{ fmt.money(summary.selling) }}</span>
        <span class="stat-sub">{{ summary.selling ? 'From the linked document' : 'No client price yet' }}</span>
      </div>
      <template v-if="!summary.won">
        <div class="stat">
          <span class="stat-label">Estimate</span>
          <span class="stat-value">{{ fmt.money(summary.estimate) }}</span>
          <span class="stat-sub">{{ reference ? `${signed(summary.estimate - reference.cost)} vs ${reference.label}` : 'Cost of this plan' }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">Profit</span>
          <span class="stat-value" :class="tone(summary.profit)">{{ fmt.money(summary.profit) }}</span>
          <span class="stat-sub">Client price − estimate</span>
        </div>
        <div class="stat">
          <span class="stat-label">Margin</span>
          <span class="stat-value" :class="tone(summary.margin)">{{ fmt.percent(summary.margin) }}</span>
          <span v-if="costNote" class="stat-sub !text-ink-amber-7">{{ costNote }}</span>
          <span v-else class="stat-sub">{{ reference ? `${reference.label}: ${fmt.percent(reference.margin)}` : 'Profit ÷ client price' }}</span>
        </div>
      </template>
      <template v-else>
        <div class="stat">
          <span class="stat-label">Agreed budget</span>
          <span class="stat-value">{{ fmt.money(summary.agreed) }}</span>
          <span class="stat-sub">
            Estimate {{ fmt.money(summary.estimate) }} ({{ signed(summary.estimate - summary.agreed) }})<template v-if="agreedVariations"> · incl. {{ agreedVariations }} variation{{ agreedVariations > 1 ? 's' : '' }}</template>
          </span>
        </div>
        <div class="stat">
          <span class="stat-label">Ordered</span>
          <span class="stat-value">{{ fmt.money(summary.ordered) }}</span>
          <span class="stat-sub">On POs, not yet invoiced</span>
        </div>
        <div class="stat">
          <span class="stat-label">Spent</span>
          <span class="stat-value">{{ fmt.money(summary.spent) }}</span>
          <span class="stat-sub">Invoiced, settled, project costs</span>
        </div>
        <div class="stat">
          <span class="stat-label">Left</span>
          <span class="stat-value" :class="tone(summary.left)">{{ fmt.money(summary.left) }}</span>
          <span class="stat-sub">Agreed − ordered − spent</span>
        </div>
      </template>
    </div>
    <div v-if="summary.billed != null" class="grid border-t border-outline-gray-2" :class="columns">
      <div class="stat">
        <span class="stat-label">Billed</span>
        <span class="stat-value">{{ fmt.money(summary.billed) }}</span>
        <span class="stat-sub">{{ summary.selling ? `${fmt.percent((summary.billed / summary.selling) * 100)} of the client price` : 'Submitted Sales Invoices' }}</span>
      </div>
      <div class="stat">
        <span class="stat-label">Collected</span>
        <span class="stat-value">{{ fmt.money(summary.collected) }}</span>
        <span class="stat-sub">Paid by the client</span>
      </div>
      <div class="stat">
        <span class="stat-label">Actual margin</span>
        <span class="stat-value" :class="tone(summary.actual_margin)">{{ fmt.money(summary.actual_margin) }}</span>
        <span class="stat-sub">{{ summary.actual_margin_pct == null ? 'Billed − spent' : `${fmt.percent(summary.actual_margin_pct)} · planned ${fmt.percent(summary.margin)}` }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ summary: Object, fmt: Object })

const reference = computed(() => props.summary.reference)
const columns = computed(() => (props.summary.won ? 'grid-cols-2 md:grid-cols-3 lg:grid-cols-5' : 'grid-cols-2 sm:grid-cols-4'))
const agreedVariations = computed(() => Object.values(props.summary.variations || {}).filter((v) => v.docstatus === 1).length)
/** What the margin rests on: an estimated or missing cost makes it look better than it is known to be. */
const costNote = computed(() => {
  const { estimated_pct: estimated, lines_without_cost: missing } = props.summary
  return [estimated > 0 && `${Math.max(1, Math.round(estimated))}% of cost estimated`, missing && `${missing} without cost`].filter(Boolean).join(' · ')
})
const signed = (value) => props.fmt.signed(value || 0)
const tone = (value) => (value == null ? 'text-ink-gray-6' : value < 0 ? '!text-ink-red-6' : value > 0 ? '!text-ink-green-8' : '')
</script>

<style scoped>
.stat {
  @apply flex min-w-0 flex-col px-4 py-2.5 lg:border-r lg:border-outline-gray-1 lg:last:border-r-0; /* dividers once a row holds them all */
}
.stat-label {
  @apply truncate text-xs text-ink-gray-6;
}
.stat-value {
  @apply mt-0.5 truncate text-lg font-semibold tabular-nums text-ink-gray-9;
}
.stat-sub {
  @apply mt-0.5 truncate text-xs text-ink-gray-6;
}
</style>
