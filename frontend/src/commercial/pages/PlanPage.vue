<template>
  <PageFrame subtitle="Build the internal cost behind each quotation item, compare versions, and watch the margin.">
    <div
      v-if="ws.plan.created_from === 'Project' && !ws.plan.sales_order"
      class="rounded-lg border border-outline-blue-1 bg-surface-blue-2 px-4 py-2 text-sm text-ink-blue-8"
    >
      This project has no Sales Order, so there is no client selling price to compare against — costs only.
    </div>

    <SyncBanner
      :status="ws.sync[focusVersion?.name]"
      :editable="Boolean(focusVersion?.can_edit)"
      :source="focusVersion?.source_name || 'the document'"
      :synced="Boolean(focusVersion?.syncs_quotation)"
      :fmt="fmt"
      class="overflow-hidden rounded-lg border"
      @sync="syncNow"
      @newversion="openCreate(focusVersion.name, true)"
      @add="send(focusVersion.name, [{ op: 'sync_source' }])"
      @refresh="send(focusVersion.name, [{ op: 'refresh_source' }])"
    />

    <SummaryPanel :summary="ws.summary" :fmt="fmt" />

    <ChangeRequestBar v-if="focusVersion" :summary="ws.summary" :version="focusVersion" :grid="grid" />


    <div class="flex h-[calc(100dvh-8rem)] min-h-[420px] shrink-0 flex-col overflow-hidden rounded-xl border border-outline-gray-2 bg-surface-base max-md:h-[calc(100dvh-11rem)]">
      <Toolbar
        :editable="Boolean(focusVersion?.can_edit)"
        :grid="grid"
        :actuals="Boolean(ws.plan.sales_order || ws.plan.project)"
        :refreshing="refreshing"
        @refresh-actuals="refreshActuals"
        :budget="Boolean(ws.plan.project && focusVersion)"
        :pushing="pushing"
        @push-budget="pushBudget"
      />
      <div class="min-h-0 flex-1">
        <SheetGrid ref="grid" :ws="ws" :focus="focusVersion" :fmt="fmt" :send="send" :set-item-field="setItemField" @details="openDetails" @expense="openExpense" />
      </div>
    </div>

    <ExpenseDialog v-model="expenseOpen" :row="expenseRow" :version="focusVersion?.name" @saved="load" />

    <LineDetailsDialog
      v-model="detailsOpen"
      :row="detailsRow"
      :version="focusVersion?.name"
      :editable="Boolean(focusVersion?.can_edit)"
      @save="saveDetails"
    />
  </PageFrame>
</template>

<script setup>
import PageFrame from '../components/PageFrame.vue'
import { inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { call, toast } from 'frappe-ui'
import { api } from '../api'
import { readError } from '../useWorkspace'
import ChangeRequestBar from '../components/ChangeRequestBar.vue'
import ExpenseDialog from '../components/ExpenseDialog.vue'
import LineDetailsDialog from '../components/LineDetailsDialog.vue'
import SheetGrid from '../components/SheetGrid.vue'
import SummaryPanel from '../components/SummaryPanel.vue'
import SyncBanner from '../components/SyncBanner.vue'
import Toolbar from '../components/Toolbar.vue'

const { ws, planName, fmt, focusVersion, send, setItemField, load, openCreate } = inject('cp')

const grid = ref(null)
const detailsOpen = ref(false)
const detailsRow = ref(null)
const refreshing = ref(false)
const pushing = ref(false)
const expenseOpen = ref(false)
const expenseRow = ref(null)

function openExpense(row) {
  expenseRow.value = row
  expenseOpen.value = true
}

async function pushBudget() {
  const ver = focusVersion.value
  const ask = `Make V${ver.version_no} the project budget and push it to ERPNext Budgets for ${ws.value.plan.project}?`
  if (!window.confirm(ask)) return
  pushing.value = true
  try {
    const { results } = await api.pushBudget(ver.name, ws.value.versions.map((v) => v.name))
    await load()
    const done = results.filter((r) => r.state !== 'Error')
    if (done.length) toast.success(`Budget pushed: ${done.map((r) => `${r.account} ${r.state.toLowerCase()}`).join(', ')}`)
    results.filter((r) => r.state === 'Error').forEach((r) => toast.error(`${r.account}: ${r.message}`))
  } catch (err) {
    toast.error(readError(err))
  } finally {
    pushing.value = false
  }
}

async function refreshActuals() {
  refreshing.value = true
  try {
    await api.refreshActuals(planName)
    await load()
    toast.success('Actual and committed cost refreshed')
  } catch (err) {
    toast.error(readError(err))
  } finally {
    refreshing.value = false
  }
}

function openDetails(row) {
  detailsRow.value = row
  detailsOpen.value = true
}

function saveDetails({ row_key, values }) {
  send(focusVersion.value.name, [{ op: 'update', row_key, values }])
}

/** A draft Quotation's changes are shown in the banner; they are taken into the plan only on Sync now. */
async function syncNow() {
  try {
    await api.syncQuotation(focusVersion.value.name)
    await load()
    toast.success('Plan synced with the Quotation')
  } catch (err) {
    toast.error(readError(err))
  }
}

// Live: check for Quotation changes every 30 seconds, so a change made in Desk shows here without a reload.
let syncTimer = null
async function checkSync() {
  try {
    if (ws.value) ws.value.sync = await api.getSyncStatus(planName)
  } catch {
    // try again at the next check
  }
}
onMounted(() => (syncTimer = setInterval(checkSync, 30000)))
onBeforeUnmount(() => clearInterval(syncTimer))
</script>
