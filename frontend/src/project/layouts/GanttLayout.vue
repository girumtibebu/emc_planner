<template>
  <div class="flex h-full min-h-0 flex-col select-none">
    <div class="flex h-10 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-4">
      <TabButtons :model-value="zoom" :buttons="ZOOMS" @update:model-value="(z) => emit('display', { zoom: z })" />
      <Button size="sm" label="Today" @click="scrollToToday" />
      <Button size="sm" :icon="allCollapsed ? 'lucide-chevrons-up-down' : 'lucide-chevrons-down-up'" :title="allCollapsed ? 'Expand all' : 'Collapse all'" @click="toggleAll" />
      <span class="ml-auto hidden text-xs text-ink-gray-6 xl:inline">
        Drag to move or resize · drag the dot to link · drag in an empty row to schedule
      </span>
    </div>

    <div class="flex min-h-0 flex-1">
      <!-- left: lanes and tasks -->
      <div class="w-80 shrink-0 overflow-hidden border-r border-outline-gray-1">
        <div class="h-12 border-b border-outline-gray-1 px-3 pt-4 text-xs text-ink-gray-6">{{ groupLabel }}</div>
        <div ref="leftScroll" class="h-[calc(100%-3rem)] overflow-hidden">
          <template v-for="row in rows" :key="row.key">
            <div
              v-if="row.kind === 'group'"
              class="flex cursor-pointer items-center gap-2 border-b border-outline-gray-1 bg-surface-gray-1 px-3"
              :style="{ height: `${ROW}px` }"
              @click="toggle(row.group)"
            >
              <span :class="collapsed.has(row.group) ? 'lucide-chevron-right' : 'lucide-chevron-down'" class="size-4 text-ink-gray-6" />
              <GroupLabel :grouper="g" :k="row.group" :count="row.count" />
            </div>
            <div
              v-else-if="row.kind === 'item'"
              class="flex cursor-pointer items-center gap-2 border-b border-outline-gray-1 px-3 hover:bg-surface-gray-1"
              :style="{ height: `${ROW}px`, paddingLeft: `${12 + row.depth * 18}px` }"
              @click="emit('open', row.item)"
            >
              <span v-if="display.bar_color !== 'none'" class="size-2 shrink-0 rounded-full" :style="{ background: barColor(row.item) }" />
              <span class="truncate text-sm" :class="row.parent ? 'font-medium text-ink-gray-9' : 'text-ink-gray-8'">{{ row.item.subject }}</span>
              <span class="ml-auto shrink-0 text-xs text-ink-gray-5">{{ itemId(ctx.project, row.item) }}</span>
            </div>
            <button
              v-else
              class="flex w-full items-center gap-2 border-b border-outline-gray-1 px-3 text-left text-xs text-ink-gray-5 hover:text-ink-gray-7"
              :style="{ height: `${ROW}px` }"
              @click="emit('create', g.patch(row.group, {}, null) || {})"
            >
              <span class="lucide-plus size-3.5" /> Add task
            </button>
          </template>
        </div>
      </div>

      <!-- right: timeline -->
      <div ref="scroller" class="min-w-0 flex-1 overflow-auto" @scroll="syncScroll">
        <div class="relative" :style="{ width: `${days.length * dayWidth}px` }">
          <!-- header -->
          <div class="sticky top-0 z-30 h-12 border-b border-outline-gray-1 bg-surface-base">
            <div class="relative h-6">
              <div
                v-for="m in months"
                :key="m.key"
                class="absolute top-0 h-6 truncate px-2 text-sm font-medium leading-6 text-ink-gray-8"
                :style="{ left: `${m.start * dayWidth}px`, width: `${m.length * dayWidth}px` }"
              >{{ m.label }}</div>
            </div>
            <div class="relative h-6">
              <div
                v-for="(d, i) in days"
                v-show="dayWidth >= 20 || d.getDay() === 1"
                :key="i"
                class="absolute top-0 flex h-6 items-center justify-center text-xs"
                :class="isWeekend(d) ? 'text-ink-gray-4' : 'text-ink-gray-6'"
                :style="{ left: `${i * dayWidth}px`, width: `${Math.max(dayWidth, 20)}px` }"
              >
                <span :class="dayKey(d) === today && 'rounded bg-surface-gray-7 px-1 font-medium text-ink-white'">{{ dayWidth >= 40 ? d.toLocaleDateString(undefined, { weekday: 'narrow' }) + ' ' : '' }}{{ d.getDate() }}</span>
              </div>
            </div>
          </div>

          <!-- body -->
          <div class="relative" :style="{ height: `${rows.length * ROW}px` }">
            <div
              v-for="(d, i) in days"
              v-show="isWeekend(d)"
              :key="`w${i}`"
              class="absolute top-0 h-full bg-surface-gray-1"
              :style="{ left: `${i * dayWidth}px`, width: `${dayWidth}px` }"
            />
            <div
              v-if="projectStart != null"
              class="absolute top-0 h-full border-l border-dashed border-outline-gray-3"
              :style="{ left: `${projectStart * dayWidth}px` }"
              title="Project start"
            />
            <div
              v-if="projectEnd != null"
              class="absolute top-0 h-full border-r border-dashed border-outline-gray-3"
              :style="{ left: `${(projectEnd + 1) * dayWidth}px` }"
              title="Project end"
            />
            <div class="absolute top-0 h-full bg-surface-gray-2" :style="{ left: `${todayIndex * dayWidth}px`, width: `${Math.max(dayWidth, 2)}px` }" title="Today" />

            <div
              v-for="(row, r) in rows"
              :key="row.key"
              class="absolute left-0 w-full border-b border-outline-gray-1"
              :class="row.kind === 'group' && 'bg-surface-gray-1/70'"
              :style="{ top: `${r * ROW}px`, height: `${ROW}px` }"
              @pointerdown="row.kind !== 'group' && startRange($event, row)"
            >
              <div
                v-if="range && range.row === row.key"
                class="absolute top-1.5 h-5 rounded border border-dashed border-outline-blue-3 bg-surface-blue-1"
                :style="{ left: `${Math.min(range.a, range.b) * dayWidth}px`, width: `${(Math.abs(range.b - range.a) + 1) * dayWidth}px` }"
              />
              <template v-if="row.kind === 'item' && bar(row.item)">
                <div
                  v-if="row.item.is_milestone"
                  class="absolute top-2.5 z-10 size-3 rotate-45 cursor-grab rounded-sm"
                  :style="{ left: `${(bar(row.item).end + 0.5) * dayWidth - 6}px`, background: barColor(row.item) }"
                  :title="row.item.subject"
                  @pointerdown.stop="startMove($event, row.item, 'move')"
                  @pointerup="finishLink(row.item)"
                  @click.stop="clickItem(row.item)"
                />
                <!-- a parent: a plain thin line over its span, so its sub-items' chips stand out -->
                <div
                  v-else-if="row.parent"
                  class="absolute top-0 z-10 flex h-full cursor-grab items-center"
                  :style="{ ...barStyle(row.item), background: 'transparent' }"
                  :title="`${row.item.subject}: ${formatDate(row.item.exp_start_date)} – ${formatDate(row.item.exp_end_date)}`"
                  @pointerdown.stop="startMove($event, row.item, 'move')"
                  @pointerup="finishLink(row.item)"
                  @click.stop="clickItem(row.item)"
                >
                  <div class="h-1 w-full rounded-full bg-surface-gray-5" />
                </div>
                <!-- a task: a chip like frappe-ui's outline button, with the "Colour by" dot -->
                <div
                  v-else
                  class="group absolute top-1 z-10 flex h-6 cursor-grab items-center rounded-md px-2 text-sm text-ink-gray-9 hover:brightness-95"
                  :class="dragging === row.item.name && 'ring-2 ring-outline-gray-3'"
                  :style="barStyle(row.item)"
                  :title="`${row.item.subject}: ${formatDate(row.item.exp_start_date)} – ${formatDate(row.item.exp_end_date)}`"
                  @pointerdown.stop="startMove($event, row.item, 'move')"
                  @pointerup="finishLink(row.item)"
                  @click.stop="clickItem(row.item)"
                >
                  <span v-if="ctx.can.write" class="absolute left-0 top-0 h-full w-2 cursor-ew-resize rounded-l-lg" @pointerdown.stop="startMove($event, row.item, 'start')" />
                  <span
                    v-if="row.item.progress > 0"
                    class="pointer-events-none absolute inset-y-0 left-0 rounded-md"
                    :style="{ width: `${Math.min(100, row.item.progress)}%`, background: `${barColor(row.item)}59` }"
                  />
                  <span v-if="barWidth(row.item) >= 72" class="relative min-w-0 flex-1 truncate">{{ row.item.subject }}</span>
                  <span v-else class="pointer-events-none absolute left-full ml-1.5 whitespace-nowrap text-ink-gray-6">{{ row.item.subject }}</span>
                  <span v-if="ctx.can.write" class="absolute right-0 top-0 h-full w-2 cursor-ew-resize rounded-r-lg" @pointerdown.stop="startMove($event, row.item, 'end')" />
                  <span
                    v-if="ctx.can.write"
                    class="absolute -right-3.5 top-1 size-3 cursor-crosshair rounded-full border-2 border-white bg-surface-gray-7 opacity-0 group-hover:opacity-100"
                    title="Drag onto the task that depends on this one"
                    @pointerdown.stop="startLink(row.item)"
                  />
                </div>
              </template>
            </div>

            <svg class="pointer-events-none absolute left-0 top-0 z-0 text-ink-gray-4" :width="days.length * dayWidth" :height="rows.length * ROW">
              <defs>
                <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
                  <path d="M0 0 8 4 0 8z" fill="currentColor" />
                </marker>
              </defs>
              <path v-for="link in links" :key="link.key" :d="link.d" fill="none" stroke="currentColor" stroke-width="1.25" marker-end="url(#arrow)" />
            </svg>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { Button, TabButtons, toast } from 'frappe-ui'
import GroupLabel from '../components/GroupLabel.vue'
import { GROUP_BY, grouper } from '../grouping'
import { startDrag } from '../pointer'
import { ctx, itemColor } from '../store'
import { addDays, clampSpan, dayKey, diffDays, formatDate, groupItems, itemId, toDate, treeOrder, withDay } from '../utils'

const props = defineProps({
  items: { type: Array, default: () => [] },
  groupBy: { type: String, default: 'group' },
  display: { type: Object, default: () => ({}) },
  cardFields: { type: Array, default: () => [] },
})
const emit = defineEmits(['open', 'save', 'create', 'display'])

const ROW = 32
const ZOOMS = [
  { label: 'Day', value: 'day' },
  { label: 'Week', value: 'week' },
  { label: 'Month', value: 'month' },
  { label: 'Quarter', value: 'quarter' },
]
const WIDTH = { day: 64, week: 30, month: 14, quarter: 6 }
const zoom = computed(() => props.display.zoom || 'week')
const dayWidth = computed(() => WIDTH[zoom.value] || 30)
const today = dayKey(new Date())

const g = computed(() => grouper(props.groupBy))
const groupLabel = computed(() => (props.groupBy === 'none' ? 'Tasks' : `Lanes by ${GROUP_BY.find((x) => x.value === props.groupBy)?.label.toLowerCase()}`))

// lanes
const collapsed = reactive(new Set())
const toggle = (key) => (collapsed.has(key) ? collapsed.delete(key) : collapsed.add(key))
const groups = computed(() => [...groupItems(props.items, g.value.keyOf, g.value.keys()).entries()])
// closed lanes, for the print: they are not part of the saved view
defineExpose({ onScreen: () => ({ collapsed: [...collapsed] }) })
const allCollapsed = computed(() => groups.value.length > 0 && groups.value.every(([k]) => collapsed.has(k)))
function toggleAll() {
  if (allCollapsed.value) collapsed.clear()
  else groups.value.forEach(([k]) => collapsed.add(k))
}

const rows = computed(() => {
  const out = []
  const noGroups = props.groupBy === 'none'
  for (const [key, list] of groups.value) {
    if (!list.length && !noGroups && g.value.keys().length > 8) continue
    if (!noGroups) out.push({ kind: 'group', key: `g:${key}`, group: key, count: list.length })
    if (collapsed.has(key) && !noGroups) continue
    const { items, depth } = treeOrder(list)
    const parents = new Set(list.map((i) => i.parent_task))
    for (const item of items) out.push({ kind: 'item', key: `i:${key}:${item.name}`, item, group: key, depth: depth.get(item.name), parent: parents.has(item.name) })
    if (ctx.can.write) out.push({ kind: 'add', key: `a:${key}`, group: key })
  }
  return out
})


// time axis
const range0 = computed(() => {
  const dates = [new Date(), toDate(ctx.project?.expected_start_date), toDate(ctx.project?.expected_end_date)]
  for (const item of props.items) dates.push(toDate(item.exp_start_date), toDate(item.exp_end_date))
  const known = dates.filter(Boolean).map((d) => d.getTime())
  const start = addDays(new Date(Math.min(...known)), -14)
  const end = addDays(new Date(Math.max(...known)), 45)
  return { start, length: diffDays(start, end) + 1 }
})
const days = computed(() => Array.from({ length: range0.value.length }, (_, i) => addDays(range0.value.start, i)))
const todayIndex = computed(() => diffDays(range0.value.start, new Date()))
const projectStart = computed(() => (ctx.project?.expected_start_date ? diffDays(range0.value.start, ctx.project.expected_start_date) : null))
const projectEnd = computed(() => (ctx.project?.expected_end_date ? diffDays(range0.value.start, ctx.project.expected_end_date) : null))
const isWeekend = (d) => d.getDay() === 0 || d.getDay() === 6
const months = computed(() => {
  const out = []
  days.value.forEach((d, i) => {
    const key = `${d.getFullYear()}-${d.getMonth()}`
    if (!out.length || out[out.length - 1].key !== key) {
      out.push({ key, start: i, length: 0, label: d.toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) })
    }
    out[out.length - 1].length++
  })
  return out
})

// bars
const preview = ref({})
function bar(item) {
  const p = preview.value[item.name]
  const s = toDate(p?.start ?? item.exp_start_date)
  const e = toDate(p?.end ?? item.exp_end_date)
  if (!s && !e) return null
  const a = diffDays(range0.value.start, s || e)
  const b = diffDays(range0.value.start, e || s)
  return { start: Math.min(a, b), end: Math.max(a, b) }
}

const barColor = (item) => itemColor(item, props.display.bar_color)
const barWidth = (item) => {
  const b = bar(item)
  return b ? Math.max(1, b.end - b.start + 1) * dayWidth.value - 2 : 0
}
function barStyle(item) {
  const b = bar(item)
  return { left: `${b.start * dayWidth.value + 1}px`, width: `${barWidth(item)}px`, background: `${barColor(item)}2e` }
}

// move / resize
const dragging = ref(null)
let justDragged = false
function startMove(event, item, mode) {
  if (!ctx.can.write || linkFrom.value) return
  const start0 = item.exp_start_date || item.exp_end_date
  const end0 = item.exp_end_date || item.exp_start_date
  dragging.value = item.name
  startDrag(event, {
    onMove(dx) {
      const delta = Math.round(dx / dayWidth.value)
      let s = toDate(start0)
      let e = toDate(end0)
      if (mode === 'move') {
        s = addDays(s, delta)
        e = addDays(e, delta)
      } else if (mode === 'start') {
        s = addDays(s, delta)
        if (s > e) s = e
      } else {
        e = addDays(e, delta)
        if (e < s) e = s
      }
      // stop at the days ERPNext allows (project dates, parent end, sub-items' end)
      preview.value = { ...preview.value, [item.name]: clampSpan(item, ctx.project, s, e, mode) }
    },
    onEnd(dx, dy, moved) {
      dragging.value = null
      const p = preview.value[item.name]
      if (moved && p) {
        justDragged = true
        setTimeout(() => (justDragged = false), 50)
        emit('save', item, { exp_start_date: withDay(p.start, item.exp_start_date), exp_end_date: withDay(p.end, item.exp_end_date) })
      }
      setTimeout(() => {
        const next = { ...preview.value }
        delete next[item.name]
        preview.value = next
      }, 600)
    },
  })
}
function clickItem(item) {
  if (!justDragged) emit('open', item)
}

// drag across an empty row: schedule an undated item, or create one in that lane
const range = ref(null)
const scroller = ref(null)
function startRange(event, row) {
  if (!ctx.can.write || (row.kind === 'item' && bar(row.item))) return
  const rect = event.currentTarget.getBoundingClientRect()
  const dayAt = (x) => Math.floor((x - rect.left) / dayWidth.value)
  const a = dayAt(event.clientX)
  range.value = { row: row.key, a, b: a }
  startDrag(event, {
    threshold: 0,
    onMove(dx, dy, e) {
      range.value = { row: row.key, a, b: dayAt(e.clientX) }
    },
    onEnd() {
      const { a: x, b: y } = range.value
      range.value = null
      const { start, end } = clampSpan(
        row.kind === 'item' ? row.item : {},
        ctx.project,
        addDays(range0.value.start, Math.min(x, y)),
        addDays(range0.value.start, Math.max(x, y)),
        'span',
      )
      const dates = { exp_start_date: withDay(start), exp_end_date: withDay(end) }
      if (row.kind === 'item') emit('save', row.item, dates)
      else emit('create', { ...(g.value.patch(row.group, {}, null) || {}), ...dates })
    },
  })
}

// dependency links
const linkFrom = ref(null)
function startLink(item) {
  linkFrom.value = item
  window.addEventListener('pointerup', () => setTimeout(() => (linkFrom.value = null), 0), { once: true })
}
function finishLink(target) {
  const source = linkFrom.value
  if (!source || source.name === target.name) return
  if (target.depends_on.includes(source.name)) return toast.info('That dependency exists already')
  emit('save', target, { depends_on: [...target.depends_on, source.name] })
}

const links = computed(() => {
  const index = {}
  rows.value.forEach((row, r) => {
    if (row.kind === 'item' && index[row.item.name] == null) index[row.item.name] = r
  })
  const out = []
  rows.value.forEach((row, r) => {
    if (row.kind !== 'item') return
    const to = bar(row.item)
    if (!to) return
    for (const dep of row.item.depends_on || []) {
      const fromRow = index[dep]
      // ERPNext lists a parent's own sub-items as its dependencies: the outline shows those already
      if (fromRow != null && rows.value[fromRow].item.parent_task === row.item.name) continue
      const from = fromRow != null && bar(rows.value[fromRow].item)
      if (!from) continue
      const x1 = (from.end + 1) * dayWidth.value
      const y1 = fromRow * ROW + ROW / 2
      const x2 = to.start * dayWidth.value
      const y2 = r * ROW + ROW / 2
      const mid = Math.max(x1 + 10, x2 - 10)
      out.push({ key: `${dep}>${row.item.name}`, d: rounded([[x1, y1], [mid, y1], [mid, y2], [x2, y2]]) })
    }
  })
  return out
})

/** An SVG path through the points, with each corner rounded. */
function rounded(points, r = 5) {
  let d = `M${points[0][0]} ${points[0][1]}`
  for (let i = 1; i < points.length - 1; i++) {
    const [px, py] = points[i - 1]
    const [x, y] = points[i]
    const [nx, ny] = points[i + 1]
    const a = Math.min(r, Math.hypot(x - px, y - py) / 2, Math.hypot(nx - x, ny - y) / 2)
    const toward = (fx, fy) => {
      const len = Math.hypot(fx - x, fy - y) || 1
      return [x + ((fx - x) / len) * a, y + ((fy - y) / len) * a]
    }
    const [bx, by] = toward(px, py)
    const [ax, ay] = toward(nx, ny)
    d += ` L${bx} ${by} Q${x} ${y} ${ax} ${ay}`
  }
  const [lx, ly] = points[points.length - 1]
  return `${d} L${lx} ${ly}`
}

// scrolling
const leftScroll = ref(null)
function syncScroll() {
  if (leftScroll.value) leftScroll.value.scrollTop = scroller.value.scrollTop
}
function scrollToToday() {
  scroller.value?.scrollTo({ left: Math.max(0, (todayIndex.value - 7) * dayWidth.value), behavior: 'smooth' })
}
// first open: today if there is work within a month of it, else the first dated item
function scrollToWork() {
  const near = (d) => d && Math.abs(diffDays(new Date(), d)) <= 30
  const dated = props.items.flatMap((i) => [toDate(i.exp_start_date), toDate(i.exp_end_date)]).filter(Boolean)
  if (!dated.length || dated.some(near)) return scrollToToday()
  const first = Math.min(...dated.map((d) => d.getTime()))
  scroller.value?.scrollTo({ left: Math.max(0, (diffDays(range0.value.start, new Date(first)) - 3) * dayWidth.value) })
}
onMounted(() => nextTick(scrollToWork))
</script>
