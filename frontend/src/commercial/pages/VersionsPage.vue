<template>
  <PageFrame>
    <template #actions>
      <Button variant="solid" :disabled="!ws.plan.can_write" @click="openCreate(null)">
        <template #prefix><Icon name="plus" :size="13" /></template>
        New version
      </Button>
    </template>

    <!-- negotiation: each round's client price and cost, moved against the opening offer -->
    <div v-if="rounds.length" class="rounded-xl border border-outline-gray-2 bg-surface-base">
      <div class="px-4 pb-1 pt-3 text-sm font-semibold text-ink-gray-9">Negotiation</div>
      <table class="w-full text-sm tabular-nums">
        <thead>
          <tr class="text-ink-gray-6">
            <th class="px-4 py-2 text-left font-normal">Round</th>
            <th class="px-4 py-2 text-right font-normal">Client price</th>
            <th class="px-4 py-2 text-right font-normal">Cost</th>
            <th class="px-4 py-2 text-right font-normal">Margin</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in rounds" :key="row.name" class="border-t border-outline-gray-1">
            <td class="px-4 py-2"><span class="cp-chip" :class="LOCK_TONE[row.kind]">{{ row.label }}</span></td>
            <td class="px-4 py-2 text-right">
              {{ fmt.number(row.selling) }}
              <div v-if="index" class="text-xs" :class="row.selling < opening.selling ? 'text-ink-red-6' : 'text-ink-gray-6'">
                {{ fmt.signed(row.selling - opening.selling) }}
              </div>
            </td>
            <td class="px-4 py-2 text-right">
              {{ fmt.number(row.cost) }}
              <div v-if="index" class="text-xs" :class="row.cost < opening.cost ? 'text-ink-green-6' : 'text-ink-gray-6'">
                {{ fmt.signed(row.cost - opening.cost) }}
              </div>
            </td>
            <td class="px-4 py-2 text-right">{{ fmt.percent(row.margin) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="overflow-x-auto rounded-xl border border-outline-gray-2 bg-surface-base">
      <table class="w-full text-sm tabular-nums">
        <thead>
          <tr class="border-b border-outline-gray-1 bg-surface-gray-1 text-ink-gray-6">
            <th class="w-10 px-3 py-2"></th>
            <th class="px-3 py-2 text-left font-normal">Version</th>
            <th class="px-3 py-2 text-left font-normal">State</th>
            <th class="px-3 py-2 text-left font-normal">Document</th>
            <th class="px-3 py-2 text-right font-normal">Selling</th>
            <th class="px-3 py-2 text-right font-normal">Cost</th>
            <th class="px-3 py-2 text-right font-normal">Margin</th>
            <th class="w-10 px-3 py-2"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="ver in ordered" :key="ver.name" class="group border-b border-outline-gray-1 last:border-0 hover:bg-surface-gray-1">
            <td class="px-3 py-2.5">
              <input type="checkbox" class="cursor-pointer" :checked="shown.has(ver.name)" @change="toggleColumn(ver.name)" />
            </td>
            <td class="px-3 py-2.5">
              <button class="text-left" @click="open(ver.name)">
                <span class="font-semibold text-ink-gray-9">V{{ ver.version_no }}</span>
                <span class="ml-1.5 text-ink-gray-8">{{ ver.version_name }}</span>
                <span v-if="ver.name === focusVersion?.name" class="cp-chip ml-2 bg-surface-gray-2 text-ink-gray-7">open</span>
              </button>
              <div class="mt-0.5 max-w-[360px] truncate text-xs text-ink-gray-6" :title="fullDate(ver.creation)">
                <span v-if="ver.reason" class="italic">“{{ ver.reason }}” · </span>{{ timeAgo(ver.creation) }}
              </div>
            </td>
            <td class="px-3 py-2.5">
              <span v-if="ver.status === 'Working'" class="cp-chip bg-surface-green-2 text-ink-green-8">Editable</span>
              <span v-else class="cp-chip" :class="LOCK_TONE[ver.lock_kind] || LOCK_TONE.Superseded">
                <span class="lucide-lock size-3" /> {{ ver.lock_reason || 'Locked' }}
              </span>
            </td>
            <td class="px-3 py-2.5 text-xs text-ink-gray-6">
              <a v-if="ver.source_name" class="hover:underline" :href="deskPath(ver.source_doctype, ver.source_name)" target="_blank" @click.prevent="openPanel(ver.source_doctype, ver.source_name)">
                {{ ver.source_doctype }} {{ ver.source_name }}
              </a>
            </td>
            <td class="px-3 py-2.5 text-right">{{ fmt.number(ver.total_selling) }}</td>
            <td class="px-3 py-2.5 text-right">{{ fmt.number(ver.total_cost) }}</td>
            <td class="px-3 py-2.5 text-right">{{ fmt.percent(ver.margin_pct) }}</td>
            <td class="px-3 py-2.5 text-right">
              <Dropdown :options="menu(ver)" placement="right">
                <button class="flex h-7 w-7 items-center justify-center rounded text-ink-gray-6 hover:bg-surface-gray-3">
                  <Icon name="dots" :size="14" />
                </button>
              </Dropdown>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- comparison of the ticked versions, first against last -->
    <div v-if="compared.length > 1" class="rounded-xl border border-outline-gray-2 bg-surface-base">
      <div class="px-4 pb-1 pt-3 text-sm font-semibold text-ink-gray-9">Comparison</div>
      <table class="w-full text-sm tabular-nums">
        <thead>
          <tr class="text-ink-gray-6">
            <th class="px-4 py-2 text-left font-normal"></th>
            <th v-for="ver in compared" :key="ver.name" class="px-4 py-2 text-right font-normal">V{{ ver.version_no }} {{ ver.version_name }}</th>
            <th class="px-4 py-2 text-right font-normal">Change</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="metric in METRICS" :key="metric.key" class="border-t border-outline-gray-1">
            <td class="px-4 py-2 text-ink-gray-6">{{ metric.label }}</td>
            <td v-for="ver in compared" :key="ver.name" class="px-4 py-2 text-right">{{ show(metric, ver[metric.key]) }}</td>
            <td class="px-4 py-2 text-right" :class="changeTone(metric)">{{ changeText(metric) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <Dialog v-model="blockOpen" :options="{ title: 'This version cannot be deleted' }">
      <template #body-content>
        <div class="grid gap-3 text-sm">
          <p class="text-ink-gray-8">{{ block.reason }}</p>
          <ul v-if="block.references.length" class="grid gap-1.5">
            <li v-for="ref in block.references" :key="ref.name" class="flex items-center justify-between gap-3">
              <a class="truncate text-ink-gray-8 hover:underline" :href="deskPath(ref.doctype, ref.name)" target="_blank" @click.prevent="openPanel(ref.doctype, ref.name)">
                {{ ref.doctype }} {{ ref.name }}
              </a>
              <span class="cp-chip shrink-0 bg-surface-gray-2 text-ink-gray-7">{{ ref.status }}</span>
            </li>
          </ul>
        </div>
      </template>
    </Dialog>
  </PageFrame>
</template>

<script setup>
import PageFrame from '../components/PageFrame.vue'
import Icon from '../components/Icon.vue'
import { computed, inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Dialog, Dropdown, toast } from 'frappe-ui'
import { api } from '../api'
import { readError } from '../useWorkspace'
import { fullDate, timeAgo } from '../format'
import { LOCK_TONE } from '../locks'

const { ws, planName, fmt, focusVersion, focusOn, toggleColumn, openCreate, deskPath, openPanel, load } = inject('cp')
const router = useRouter()

/** worse: the direction of change that hurts (null when neither way is bad). */
const METRICS = [
  { key: 'total_cost', label: 'Internal cost', worse: 'up' },
  { key: 'total_selling', label: 'Client selling', worse: null },
  { key: 'total_profit', label: 'Profit', worse: 'down' },
  { key: 'margin_pct', label: 'Margin', worse: 'down', percent: true },
]

const shown = computed(() => new Set(ws.value.columns.map((column) => column.version)))
const ordered = computed(() => [...ws.value.versions].sort((a, b) => b.version_no - a.version_no))
const compared = computed(() => ws.value.versions.filter((ver) => shown.value.has(ver.name)).sort((a, b) => a.version_no - b.version_no))
const rounds = computed(() => ws.value.summary?.history || [])
const opening = computed(() => rounds.value[0])

const show = (metric, value) => (metric.percent ? fmt.value.percent(value) : fmt.value.number(value))

/** Change from the first ticked version to the last one. */
function change(metric) {
  const list = compared.value
  return (list[list.length - 1][metric.key] || 0) - (list[0][metric.key] || 0)
}

function changeText(metric) {
  const value = change(metric)
  return metric.percent ? `${value.toFixed(1)} pts` : fmt.value.signed(value)
}

function changeTone(metric) {
  const value = change(metric)
  if (!value || !metric.worse) return 'text-ink-gray-6'
  const bad = metric.worse === 'up' ? value > 0 : value < 0
  return bad ? 'text-ink-red-6' : 'text-ink-green-6'
}

async function open(name) {
  await focusOn(name)
  router.push({ name: 'plan', params: { plan: planName } })
}

const block = ref({ reason: '', references: [] })
const blockOpen = ref(false)

async function remove(ver) {
  try {
    const reason = await api.deleteBlock(ver.name)
    if (reason) {
      block.value = reason
      blockOpen.value = true
      return
    }
    if (!window.confirm(`Delete V${ver.version_no} ${ver.version_name}? This cannot be undone.`)) return
    await api.deleteVersion(ver.name, ws.value.versions.map((v) => v.name))
    await load()
    toast.success(`Deleted V${ver.version_no}`)
  } catch (err) {
    toast.error(readError(err))
  }
}

function menu(ver) {
  return [
    { label: ver.can_edit ? 'Open and edit' : 'Open', onClick: () => open(ver.name) },
    { label: `New version from V${ver.version_no}…`, onClick: () => openCreate(ver.name) },
    ...(ws.value.plan.can_write ? [{ label: 'Delete', theme: 'red', onClick: () => remove(ver) }] : []),
  ]
}
</script>
