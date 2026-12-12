<template>
  <!-- Spreadsheet of work items: one row each, columns from the view's fields and the types' properties, edited in place -->
  <div ref="scroller" class="h-full overflow-auto pb-6">
    <div v-if="clashLines.length" class="mx-3 mt-3 rounded-lg bg-surface-red-1 px-3 py-2 text-sm text-ink-red-6">
      <div v-for="line in clashLines" :key="line" class="flex items-center gap-2">
        <span class="lucide-triangle-alert size-4 shrink-0" />{{ line }}
      </div>
    </div>

    <!-- columns: drag a header to move it, its right edge to resize; both are saved with the view -->
    <table class="mt-1 w-max min-w-full table-fixed border-separate border-spacing-0 text-sm">
      <colgroup>
        <col style="width: 2rem" />
        <col v-for="col in columns" :key="col.key" :style="{ width: `${widthOf(col)}px` }" />
        <col /><!-- takes the rest of the width, so the columns keep theirs -->
      </colgroup>
      <thead class="sticky top-0 z-20 bg-surface-base">
        <tr class="text-left text-xs text-ink-gray-6">
          <th class="border-b border-outline-gray-1 bg-surface-base md:sticky md:left-0 md:z-30" />
          <th
            v-for="(col, i) in columns"
            :key="col.key"
            class="relative border-b border-outline-gray-1 bg-surface-base px-2 py-2 font-medium"
            :class="[i === 0 && 'md:sticky md:left-8 md:z-30', dropOn === col.key && 'bg-surface-gray-2', canArrange && 'cursor-grab']"
            :draggable="canArrange && !resizing"
            :title="canArrange ? 'Drag to move · drag the right edge to resize' : undefined"
            @dragstart="dragKey = col.key"
            @dragover.prevent="dropOn = col.key"
            @dragleave="dropOn = null"
            @drop.prevent="dropColumn(col.key)"
            @dragend="(dragKey = null), (dropOn = null)"
          >
            <span class="block truncate">{{ col.label }}</span>
            <span
              v-if="canArrange"
              class="absolute -right-1 top-0 z-10 h-full w-2 cursor-col-resize hover:bg-surface-gray-4"
              role="separator"
              :aria-label="`Resize ${col.label}`"
              @pointerdown.stop.prevent="startResize($event, col)"
              @dblclick.stop="resetWidth(col)"
            />
          </th>
          <th class="border-b border-outline-gray-1" />
        </tr>
      </thead>
      <tbody v-for="[key, rows] in groups" :key="key">
        <tr v-if="groupBy !== 'none'">
          <td :colspan="columns.length + 2" class="px-3 pb-1 pt-4">
            <div class="sticky left-3 w-fit"><GroupHeader :grouper="g" :group-by="groupBy" :k="key" :count="rows.length" /></div>
          </td>
        </tr>
        <tr
          v-for="item in rows"
          :key="item.name"
          class="group"
          :class="clashes[item.name] ? 'bg-surface-red-1/50' : 'hover:bg-surface-gray-1'"
        >
          <td class="border-b border-outline-gray-1 bg-surface-base pl-3 group-hover:bg-surface-gray-1 md:sticky md:left-0 md:z-10">
            <Checkbox
              v-if="canWrite"
              class="opacity-0 group-hover:opacity-100"
              :class="selected.includes(item.name) && 'opacity-100'"
              :model-value="selected.includes(item.name)"
              :aria-label="`Select ${item.subject}`"
              @update:model-value="(v) => emit('select', item.name, v)"
            />
          </td>
          <td v-for="(col, i) in columns" :key="col.key" class="border-b border-outline-gray-1 px-1 py-0.5" :class="i === 0 && 'bg-surface-base group-hover:bg-surface-gray-1 md:sticky md:left-8 md:z-10'">
            <!-- id: opens the item -->
            <button v-if="col.key === 'id'" class="px-1 text-xs text-ink-gray-6 hover:text-ink-gray-8 hover:underline" @click="emit('open', item)">
              {{ itemId(ctx.project, item) }}
            </button>
            <div v-else-if="col.key === 'subject'" class="flex items-center gap-1">
              <input :value="item.subject" :disabled="!canWrite" :title="item.subject" aria-label="Title" class="cell font-medium" @change="(e) => e.target.value.trim() && save(item, { subject: e.target.value.trim() })" />
              <button class="rounded p-1 text-ink-gray-5 opacity-0 hover:bg-surface-gray-2 group-hover:opacity-100" title="Open" @click="emit('open', item)">
                <span class="lucide-panel-right-open block size-4" />
              </button>
            </div>
            <DateChip
              v-else-if="col.kind === 'datetime'"
              :value="item[col.key] || null"
              :icon="col.key === 'exp_start_date' ? 'lucide-calendar-clock' : 'lucide-calendar-check-2'"
              :label="col.label"
              placeholder=""
              time
              :min="dateBounds(item, ctx.project)[col.key === 'exp_start_date' ? 'start' : 'end'].min"
              :max="dateBounds(item, ctx.project)[col.key === 'exp_start_date' ? 'start' : 'end'].max"
              :disabled="!canWrite"
              @change="(v) => save(item, { [col.key]: v })"
            />
            <ItemProps v-else-if="col.kind === 'chip'" :item="item" :fields="[col.key]" labels @save="(d) => save(item, d)" />
            <template v-else-if="col.kind === 'property'">
              <span v-if="!col.types.includes(item.type)" class="px-2 text-ink-gray-3">—</span>
              <TagField
                v-else-if="col.prop.property_type === 'Dropdown' || col.prop.property_type === 'Tags'"
                :model-value="item[col.key] || ''"
                :options="optionsOf(col.prop)"
                :multiple="col.prop.property_type === 'Tags'"
                :disabled="!canWrite"
                class="px-1"
                @update:model-value="(v) => save(item, { [col.key]: v || null })"
              />
              <select
                v-else-if="col.prop.property_type === 'Member'"
                :value="item[col.key] || ''"
                :disabled="!canWrite"
                class="cell"
                @change="(e) => save(item, { [col.key]: e.target.value || null })"
              >
                <option value="">—</option>
                <option v-for="o in optionsOf(col.prop)" :key="o.value" :value="o.value">{{ o.label }}</option>
              </select>
              <Checkbox
                v-else-if="col.prop.property_type === 'Checkbox'"
                class="ml-2"
                :model-value="Boolean(item[col.key])"
                :disabled="!canWrite"
                @update:model-value="(v) => save(item, { [col.key]: v ? 1 : 0 })"
              />
              <input
                v-else
                :type="{ Number: 'number', Date: 'date', URL: 'url' }[col.prop.property_type] || 'text'"
                :value="item[col.key] ?? ''"
                :disabled="!canWrite"
                class="cell"
                :class="col.prop.property_type === 'Number' && 'text-right'"
                @change="(e) => save(item, { [col.key]: value(col.prop, e.target.value) })"
              />
            </template>
          </td>
          <td class="border-b border-outline-gray-1 pr-2 text-right">
            <span v-if="clashes[item.name]" class="lucide-triangle-alert inline-block size-4 text-ink-red-5" :title="clashes[item.name].join('\n')" />
          </td>
        </tr>
        <tr v-if="canWrite">
          <td />
          <td :colspan="columns.length + 1" class="px-1 pt-0.5">
            <div class="sticky left-10 max-md:static w-72"><QuickAdd :defaults="addDefaults(key)" @created="(item) => emit('created', item)" /></div>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="!items.length" class="p-10 text-center text-sm text-ink-gray-6">Nothing in this list yet. Add the first row above.</div>
  </div>
</template>

<script setup>
import TagField from '../components/TagField.vue'
import DateChip from '../components/DateChip.vue'
import { startDrag } from '../pointer'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Checkbox } from 'frappe-ui'
import GroupHeader from '../components/GroupHeader.vue'
import ItemProps from '../components/ItemProps.vue'
import QuickAdd from '../components/QuickAdd.vue'
import { grouper } from '../grouping'
import { ctx, memberName, propertiesOf } from '../store'
import { dateBounds, groupItems, itemId } from '../utils'
import { dragScroll } from '../dragScroll'

const scroller = ref(null)
let stopDrag = null
onMounted(() => (stopDrag = dragScroll(scroller.value)))
onBeforeUnmount(() => stopDrag?.())

const props = defineProps({
  items: { type: Array, default: () => [] },
  groupBy: { type: String, default: 'day' },
  selected: { type: Array, default: () => [] },
  cardFields: { type: Array, default: () => ['time', 'assignees', 'properties'] },
  clashes: { type: Object, default: () => ({}) }, // { task name: [message] }
  defaults: { type: Object, default: () => ({}) }, // values every new row gets (e.g. the list's type)
  display: { type: Object, default: () => ({}) }, // col_widths {key: px}, col_order [key]
})
const emit = defineEmits(['open', 'save', 'created', 'select', 'display'])
defineOptions({ inheritAttrs: false })

const canWrite = computed(() => ctx.can.write)
const show = (field) => props.cardFields.includes(field)

// types shown: the list's own type, else every type in the rows
const types = computed(() => [...new Set([props.defaults.type, ...props.items.map((i) => i.type)].filter(Boolean))])

const columns = computed(() => {
  const cols = []
  if (show('id')) cols.push({ key: 'id', label: 'ID', width: 72 })
  cols.push({ key: 'subject', label: 'Title', width: 300 })
  if (show('state')) cols.push({ key: 'state', label: 'State', kind: 'chip', width: 140 })
  if (show('time') || show('start_date')) cols.push({ key: 'exp_start_date', label: 'Start', kind: 'datetime', width: 140 })
  if (show('time') || show('due_date')) cols.push({ key: 'exp_end_date', label: 'End', kind: 'datetime', width: 140 })
  if (show('assignees')) cols.push({ key: 'assignees', label: 'People', kind: 'chip', width: 110 })
  if (show('priority')) cols.push({ key: 'priority', label: 'Priority', kind: 'chip', width: 120 })
  if (show('properties')) {
    const byField = new Map()
    for (const type of types.value) {
      for (const prop of propertiesOf(type)) {
        const col = byField.get(prop.fieldname) || { key: prop.fieldname, label: prop.label, kind: 'property', prop, types: [], width: prop.property_type === 'Number' ? 100 : 160 }
        col.types.push(type)
        byField.set(prop.fieldname, col)
      }
    }
    cols.push(...byField.values())
  }
  // the view's own order: columns it names first, in that order; new ones keep their place after
  const order = props.display.col_order || []
  const rank = (c) => (order.includes(c.key) ? order.indexOf(c.key) : order.length + cols.indexOf(c))
  return [...cols].sort((a, b) => rank(a) - rank(b))
})

// arranging columns: who may change the view's layout
const canArrange = computed(() => ctx.can.write)
const live = ref({}) // widths while dragging an edge
const resizing = ref(false)
const widthOf = (col) => live.value[col.key] || props.display.col_widths?.[col.key] || col.width

function startResize(event, col) {
  const start = widthOf(col)
  resizing.value = true
  startDrag(event, {
    threshold: 0,
    onMove(dx) {
      live.value = { ...live.value, [col.key]: Math.max(56, Math.round(start + dx)) }
    },
    onEnd() {
      resizing.value = false
      const width = live.value[col.key]
      live.value = {}
      if (width && width !== start) emit('display', { col_widths: { ...(props.display.col_widths || {}), [col.key]: width } })
    },
  })
}
function resetWidth(col) {
  const widths = { ...(props.display.col_widths || {}) }
  delete widths[col.key]
  emit('display', { col_widths: widths })
}

const dragKey = ref(null)
const dropOn = ref(null)
function dropColumn(target) {
  const from = dragKey.value
  dragKey.value = dropOn.value = null
  if (!from || from === target) return
  const keys = columns.value.map((c) => c.key).filter((k) => k !== from)
  keys.splice(keys.indexOf(target) + (columns.value.findIndex((c) => c.key === from) < columns.value.findIndex((c) => c.key === target) ? 1 : 0), 0, from)
  emit('display', { col_order: keys })
}

const g = computed(() => grouper(props.groupBy))
const groups = computed(() => {
  const entries = [...groupItems(props.items, g.value.keyOf, g.value.keys()).entries()].filter(([, rows]) => rows.length)
  if (props.groupBy === 'day') entries.sort(([a], [b]) => (a || '9').localeCompare(b || '9')) // undated last
  return entries.length ? entries : [[props.groupBy === 'day' ? '' : g.value.keys()[0] ?? 'all', []]]
})

const clashLines = computed(() => [...new Set(props.items.flatMap((i) => props.clashes[i.name] || []))])

function addDefaults(key) {
  const patch = g.value.patch(key, {}, null) || {}
  const out = { ...props.defaults, ...patch }
  if (out.exp_start_date && !out.exp_end_date && show('time')) out.exp_end_date = plusHour(out.exp_start_date)
  return out
}

const save = (item, patch) => emit('save', item, patch)
const optionsOf = (prop) =>
  prop.property_type === 'Member'
    ? ctx.members.map((m) => ({ value: m.name, label: memberName(m.name) }))
    : (prop.options || '').split('\n').filter(Boolean).map((o) => ({ value: o, label: o }))
const value = (prop, v) => (v === '' ? null : prop.property_type === 'Number' ? Number(v) : v)

// Frappe "2026-05-01 09:00:00" <-> input "2026-05-01T09:00"
function plusHour(v) {
  const [day, time] = String(v).split(' ')
  const hour = Math.min(23, Number(time.slice(0, 2)) + 1)
  return `${day} ${String(hour).padStart(2, '0')}${time.slice(2)}`
}
</script>

<style scoped>
.cell {
  @apply h-10 w-full min-w-0 border-0 bg-transparent px-2 text-sm text-ink-gray-8 placeholder:text-ink-gray-5 focus:bg-surface-base focus:outline-none focus:ring-1 focus:ring-inset focus:ring-outline-gray-3 disabled:opacity-80;
}
</style>
