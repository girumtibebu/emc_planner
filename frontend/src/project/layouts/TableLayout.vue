<template>
  <!-- Spreadsheet of tasks on frappe-ui's ListView: its header (select all, resizable columns),
       rows in its own row style, cells edited in place -->
  <div class="flex h-full min-h-0 flex-col">
    <div v-if="clashLines.length" class="shrink-0 px-3 pt-2">
      <div class="rounded-lg bg-surface-red-1 px-3 py-2 text-sm text-ink-red-6">
        <div v-for="line in clashLines" :key="line" class="flex items-center gap-2">
          <span class="lucide-triangle-alert size-4 shrink-0" />{{ line }}
        </div>
      </div>
    </div>

    <ListView
      ref="list"
      class="!overflow-visible px-3 pb-6"
      :columns="listColumns"
      :rows="items"
      row-key="name"
      :options="{ selectable: canWrite, resizeColumn: canWrite, rowHeight: 40, showTooltip: false }"
      @update:selections="syncSelections"
    >
      <ListHeader class="sticky top-0 z-20 mt-1" @column-width-updated="resized" />

      <section v-for="[key, rows] in groups" :key="key">
        <!-- group header, as frappe-ui's -->
        <template v-if="groupBy !== 'none'">
          <div class="flex items-center">
            <button class="me-[11px] ms-[3px] rounded p-1 hover:bg-surface-gray-2" :aria-label="collapsed.has(key) ? 'Expand group' : 'Collapse group'" @click="toggle(key)">
              <span class="lucide-chevron-down block size-4 text-ink-gray-6 transition-transform duration-200" :class="collapsed.has(key) && '-rotate-90'" />
            </button>
            <div class="w-full py-1.5 pe-2"><GroupHeader :grouper="g" :group-by="groupBy" :k="key" :count="rows.length" /></div>
          </div>
          <div class="mx-2 h-px border-t border-outline-elevation-2" />
        </template>

        <div v-if="!collapsed.has(key)" class="mb-5 mt-2">
          <!-- a row, as frappe-ui's ListRow but a plain div: its cells hold buttons and fields -->
          <div
            v-for="item in rows"
            :key="item.name"
            class="group/row flex flex-col rounded"
            :class="selectedSet.has(item.name) ? 'bg-surface-gray-2' : clashes[item.name] ? 'bg-surface-red-1/50' : 'hover:bg-surface-sidebar'"
          >
            <div class="grid h-10 items-center gap-4 px-2" :style="{ gridTemplateColumns: grid }">
              <div v-if="canWrite" class="flex w-fit py-3 pe-2">
                <Checkbox :model-value="selectedSet.has(item.name)" :aria-label="`Select ${item.subject}`" @update:model-value="(v) => emit('select', item.name, v)" />
              </div>
              <div v-for="col in columns" :key="col.key" class="min-w-0 overflow-x-hidden text-ink-gray-7">
                <!-- id: opens the item -->
                <button v-if="col.key === 'id'" class="text-sm text-ink-gray-6 hover:text-ink-gray-8 hover:underline" @click="emit('open', item)">
                  {{ itemId(ctx.project, item) }}
                </button>
                <div v-else-if="col.key === 'subject'" class="flex items-center gap-1">
                  <input :value="item.subject" :disabled="!canWrite" :title="item.subject" aria-label="Title" class="cell text-ink-gray-9" @change="(e) => e.target.value.trim() && save(item, { subject: e.target.value.trim() })" />
                  <button class="rounded p-1 text-ink-gray-5 opacity-0 hover:bg-surface-gray-3 group-hover/row:opacity-100" title="Open" @click="emit('open', item)">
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
                  :day="groupBy === 'day' ? key : ''"
                  :min="dateBounds(item, ctx.project)[col.key === 'exp_start_date' ? 'start' : 'end'].min"
                  :max="dateBounds(item, ctx.project)[col.key === 'exp_start_date' ? 'start' : 'end'].max"
                  :disabled="!canWrite"
                  @change="(v) => save(item, { [col.key]: v })"
                />
                <ItemProps v-else-if="col.kind === 'chip'" :item="item" :fields="[col.key]" labels @save="(d) => save(item, d)" />
                <span v-else-if="col.key === '_clash'" class="lucide-triangle-alert block size-4 text-ink-red-5" :class="!clashes[item.name] && 'invisible'" :title="(clashes[item.name] || []).join('\n')" />
                <template v-else-if="col.kind === 'property'">
                  <span v-if="!col.types.includes(item.type)" class="px-2 text-ink-gray-3">—</span>
                  <TagField
                    v-else-if="col.prop.property_type === 'Dropdown' || col.prop.property_type === 'Tags'"
                    :model-value="item[col.key] || ''"
                    :options="optionsOf(col.prop)"
                    :multiple="col.prop.property_type === 'Tags'"
                    :disabled="!canWrite"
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
              </div>
            </div>
            <div class="mx-2 h-px border-t border-outline-gray-1" />
          </div>
          <div v-if="canWrite" class="w-72 px-2 pt-1"><QuickAdd :defaults="addDefaults(key)" @created="(item) => emit('created', item)" /></div>
        </div>
      </section>
      <div v-if="!items.length" class="p-10 text-center text-sm text-ink-gray-6">Nothing in this list yet. Add the first row above.</div>
    </ListView>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { Checkbox, ListHeader, ListView } from 'frappe-ui'
import TagField from '../components/TagField.vue'
import DateChip from '../components/DateChip.vue'
import GroupHeader from '../components/GroupHeader.vue'
import ItemProps from '../components/ItemProps.vue'
import QuickAdd from '../components/QuickAdd.vue'
import { grouper } from '../grouping'
import { ctx, memberName, propertiesOf } from '../store'
import { dateBounds, groupItems, itemId } from '../utils'
import { dragScroll } from '../dragScroll'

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
const phone = window.matchMedia('(max-width: 767px)').matches
const show = (field) => props.cardFields.includes(field)

// drag the empty parts sideways to scroll (ListView's own box scrolls)
const list = ref(null)
let stopDrag = null
onMounted(() => (stopDrag = dragScroll(list.value?.$el)))
onBeforeUnmount(() => stopDrag?.())

// types shown: the list's own type, else every type in the rows
const types = computed(() => [...new Set([props.defaults.type, ...props.items.map((i) => i.type)].filter(Boolean))])

const columns = computed(() => {
  const cols = []
  if (show('id')) cols.push({ key: 'id', label: 'ID', width: 72 })
  cols.push({ key: 'subject', label: 'Title', width: 300 })
  if (show('state')) cols.push({ key: 'state', label: 'State', kind: 'chip', width: 140 })
  if (show('time') || show('start_date')) cols.push({ key: 'exp_start_date', label: 'Start', kind: 'datetime', width: props.groupBy === 'day' ? 100 : 180 })
  if (show('time') || show('due_date')) cols.push({ key: 'exp_end_date', label: 'End', kind: 'datetime', width: 180 })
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
  // the view's own order: columns it names first, in that order; new ones keep their place after.
  // a phone shows about two columns: by day, the time comes before the title
  const order = props.display.col_order || (phone && props.groupBy === 'day' ? ['exp_start_date'] : [])
  const rank = (c) => (order.includes(c.key) ? order.indexOf(c.key) : order.length + cols.indexOf(c))
  const sorted = [...cols].sort((a, b) => rank(a) - rank(b))
  if (Object.keys(props.clashes).length) sorted.push({ key: '_clash', label: '', width: 24 })
  return sorted
})

// widths: the view's saved ones, or the live one while an edge is dragged
const live = reactive({})
const widthOf = (col) => live[col.key] || props.display.col_widths?.[col.key] || col.width
const listColumns = computed(() => columns.value.map((c) => ({ key: c.key, label: c.label, width: `${widthOf(c)}px` })))
const grid = computed(() => (canWrite.value ? '14px ' : '') + columns.value.map((c) => `${widthOf(c)}px`).join(' '))
function resized({ key, width, save }) {
  live[key] = parseInt(width)
  if (!save) return
  emit('display', { col_widths: { ...(props.display.col_widths || {}), [key]: parseInt(width) } })
  delete live[key]
}
// the Display menu orders the columns through these
defineExpose({ columns: computed(() => columns.value.filter((c) => c.key !== '_clash')), moveColumn })
function moveColumn(i, step) {
  const keys = columns.value.map((c) => c.key).filter((k) => k !== '_clash')
  ;[keys[i], keys[i + step]] = [keys[i + step], keys[i]]
  emit('display', { col_order: keys })
}

// selection lives in the page (its bulk bar); frappe-ui's header checkbox selects through it
const selectedSet = computed(() => new Set(props.selected))
watch(
  () => props.selected,
  (names) => {
    const s = list.value?.selections
    if (!s || (s.size === names.length && names.every((n) => s.has(n)))) return
    s.clear()
    names.forEach((n) => s.add(n))
  },
)
function syncSelections(set) {
  for (const name of set) if (!selectedSet.value.has(name)) emit('select', name, true)
  for (const name of props.selected) if (!set.has(name)) emit('select', name, false)
}

const g = computed(() => grouper(props.groupBy))
const collapsed = reactive(new Set())
const toggle = (key) => (collapsed.has(key) ? collapsed.delete(key) : collapsed.add(key))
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

// Frappe "2026-05-01 09:00:00" plus an hour, same day
function plusHour(v) {
  const [day, time] = String(v).split(' ')
  const hour = Math.min(23, Number(time.slice(0, 2)) + 1)
  return `${day} ${String(hour).padStart(2, '0')}${time.slice(2)}`
}
</script>

<style scoped>
.cell {
  @apply h-8 w-full min-w-0 rounded border-0 bg-transparent px-1.5 text-base text-ink-gray-8 placeholder:text-ink-gray-5 hover:bg-surface-gray-2 focus:bg-surface-base focus:outline-none focus:ring-1 focus:ring-inset focus:ring-outline-gray-3 disabled:opacity-80;
}
</style>
