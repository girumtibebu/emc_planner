<template>
  <AppShell>
    <div v-if="loading" class="flex flex-1 items-center justify-center text-ink-gray-6">Loading…</div>
    <div v-else-if="error" class="m-6 rounded-lg border border-outline-red-3 bg-surface-red-2 p-4 text-ink-red-8">{{ error }}</div>
    <RouterView v-else />
  </AppShell>

  <CreateVersionDialog
    v-if="ws"
    v-model="createOpen"
    :versions="ws.versions"
    :default-from="focusVersion?.name"
    :preset="createFrom"
    :apply-changes="createApply"
    @create="onCreate"
  />
</template>

<script setup>
// The Commercial Planner's root, shown inside the merged app. Was App.vue of the commercial frontend.
import { computed, onBeforeUnmount, onMounted, provide, ref } from 'vue'
import { toast } from 'frappe-ui'
import { useRoute, useRouter } from 'vue-router'
import AppShell from './components/AppShell.vue'
import CreateVersionDialog from './components/CreateVersionDialog.vue'
import { api } from './api'
import { makeFormatter } from './format'
import { useWorkspace } from './useWorkspace'
import { embedded, showOnDesk } from './embed'

const router = useRouter()
const route = useRoute()
// the plan comes from the URL; the root is keyed by plan, so it is rebuilt when the plan changes
const planName = decodeURIComponent(route.params.plan || '')
const query = new URLSearchParams(window.location.search)
const origin = { doctype: query.get('from'), name: query.get('name') }

const workspace = useWorkspace(planName)
const { ws, loading, error, load, createVersion, focusVersion } = workspace

const fmt = computed(() => makeFormatter(ws.value?.plan.currency))
const createOpen = ref(false)
const createFrom = ref(null)
const createApply = ref(false)

function openCreate(from = null, applyChanges = false) {
  createFrom.value = from
  createApply.value = applyChanges
  createOpen.value = true
}

async function onCreate({ done, ...args }) {
  const created = await createVersion(args)
  if (created) router.push({ name: 'plan', params: { plan: planName } })
  done(Boolean(created))
}

function deskPath(doctype, name) {
  return `/desk/${doctype.toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(name)}`
}

function goToDesk() {
  // opened as an overlay on the desk document: close it, the desk is already underneath
  if (embedded) return window.parent.postMessage({ type: 'cp:close' }, window.location.origin)
  const linked = ws.value?.plan.linked || []
  const target = (origin.doctype && origin.name && origin) || linked[linked.length - 1]
  window.location.href = target ? deskPath(target.doctype, target.name) : '/desk'
}

/** A linked document opens in the desk: under the overlay when the planner is one, else in a new tab. */
function openPanel(doctype, name) {
  if (embedded) return window.parent.postMessage({ type: 'planner:open-doc', doctype, name }, window.location.origin)
  window.open(deskPath(doctype, name), '_blank')
}

/** A plan with no Quotation: start one in the desk, filled in from the plan so it joins it; its lines become the categories. */
async function newQuotation() {
  try {
    const values = await api.newQuotation(planName)
    if (embedded) return window.parent.postMessage({ type: 'planner:new-doc', doctype: 'Quotation', values }, window.location.origin)
    window.open(`/desk/quotation/new?${new URLSearchParams(values)}`, '_blank')
  } catch (err) {
    toast.error(err.messages?.[0] || 'Could not start a Quotation')
  }
}
// back from the desk: a Quotation made there may have joined the plan
const reloadIfWaiting = () => ws.value && !ws.value.plan.quotation && load()

const settingsOpen = ref(false)
const openSettings = () => (settingsOpen.value = true)

provide('cp', { planName, origin, fmt, openCreate, goToDesk, deskPath, openPanel, openSettings, newQuotation, ...workspace })

onMounted(async () => {
  window.addEventListener('focus', reloadIfWaiting)
  await load()
  if (ws.value) api.logView(planName).catch(() => {})
})
onBeforeUnmount(() => window.removeEventListener('focus', reloadIfWaiting))
</script>
