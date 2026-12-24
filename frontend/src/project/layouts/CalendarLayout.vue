<template>
  <!-- frappe-ui's own Calendar. Tasks become its events: a timed item is one event,
       an all-day item is one all-day event per day it spans. -->
  <div class="flex h-full min-h-0 flex-col px-4 pb-2 pt-3">
    <Calendar
      ref="calendar"
      :key="calendarKey"
      :events="events"
      :config="config"
      :on-click="({ calendarEvent }) => open(calendarEvent)"
      :on-dbl-click="({ calendarEvent }) => open(calendarEvent)"
      :on-cell-click="ctx.can.write ? createAt : () => {}"
      @update="moved"
      @range-change="rangeChanged"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { Calendar } from 'frappe-ui'
import { ctx, itemColor } from '../store'
import { addDays, calendarColor, clampSpan, dayKey, diffDays, toDate } from '../utils'

const props = defineProps({
  items: { type: Array, default: () => [] },
  display: { type: Object, default: () => ({}) },
  cardFields: { type: Array, default: () => [] },
})
const emit = defineEmits(['open', 'save', 'create', 'display'])

const MODE = { day: 'Day', week: 'Week', month: 'Month' }
const mode = computed(() => props.display.cal_mode || 'month')
// frappe-ui reads its config once: a new key remounts it when edit rights change
const calendarKey = computed(() => `cal-${ctx.can.write}`)
const config = computed(() => ({
  defaultMode: MODE[mode.value] || 'Month',
  isEditMode: Boolean(ctx.can.write),
  timeFormat: '24h',
  scrollToHour: 7,
  hourHeight: 44,
  // its shortcuts include Delete/Backspace on the selected event, which here is a task
  enableShortcuts: false,
  weekends: ['saturday', 'sunday'],
  noBorder: true,
}))

// the first day showing, for the print: it is not part of the saved view
let shownFrom = null
function rangeChanged({ view, startDate }) {
  shownFrom = startDate
  if (view !== MODE[mode.value]) emit('display', { cal_mode: view.toLowerCase() })
}
defineExpose({ onScreen: () => ({ date: shownFrom }) })

const pad = (n) => String(n).padStart(2, '0')
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`
const stampOf = (d) => `${dayKey(d)} ${hhmm(d)}:00`

/** An item's span: start..end, or the one date it has. `timed` = one day with a time of day. */
function span(item) {
  const s = toDate(item.exp_start_date) || toDate(item.exp_end_date)
  const e = toDate(item.exp_end_date) || s
  if (!s) return null
  const [start, end] = s <= e ? [s, e] : [e, s]
  const timed = dayKey(start) === dayKey(end) && (hhmm(start) !== '00:00' || hhmm(end) !== '00:00')
  return { start, end, timed }
}

const byName = computed(() => Object.fromEntries(props.items.map((i) => [i.name, i])))
const events = computed(() => {
  const out = []
  for (const item of props.items) {
    const sp = span(item)
    if (!sp) continue
    const base = { title: item.subject, color: calendarColor(itemColor(item, props.display.bar_color)), item: item.name }
    if (sp.timed) {
      const end = sp.end > sp.start ? sp.end : new Date(sp.start.getTime() + 3600000)
      const day = dayKey(sp.start)
      out.push({ ...base, id: item.name, piece: day, fromDate: day, toDate: day, fromTime: hhmm(sp.start), toTime: dayKey(end) === day ? hhmm(end) : '23:59', isFullDay: false })
      continue
    }
    for (let d = sp.start, n = 0; dayKey(d) <= dayKey(sp.end) && n < 366; d = addDays(d, 1), n++) {
      const day = dayKey(d)
      out.push({ ...base, id: `${item.name}|${day}`, piece: day, fromDate: day, toDate: day, fromTime: '00:00', toTime: '23:59', isFullDay: true })
    }
  }
  return out
})

function open(ev) {
  const item = byName.value[ev.item]
  if (item) emit('open', item)
}

/** frappe-ui moved or resized one event: apply it to the whole item, within the days ERPNext allows. */
let justMoved = false
function moved(ev) {
  // releasing a drag also clicks the cell under it: that click is not a "create here"
  justMoved = true
  setTimeout(() => (justMoved = false), 300)
  const item = byName.value[ev.item]
  const sp = item && span(item)
  if (!sp) return
  let start
  let end
  if (sp.timed && !ev.isFullDay) {
    start = toDate(`${ev.fromDate} ${ev.fromTime}`)
    end = toDate(`${ev.toDate || ev.fromDate} ${ev.toTime}`)
  } else {
    // an all-day piece moved: the item moves by as many days, keeping its length and times
    const shift = diffDays(ev.piece, ev.fromDate)
    start = addDays(sp.start, shift)
    end = addDays(sp.end, shift)
    if (!ev.isFullDay && ev.fromTime) {
      // dropped into the hours: that day and time, for an hour
      start = toDate(`${ev.fromDate} ${ev.fromTime}`)
      end = new Date(start.getTime() + 3600000)
    }
  }
  const p = clampSpan(item, ctx.project, start, end, 'move')
  const patch = { exp_end_date: stampOf(p.end) }
  // an item with only a due date keeps having only a due date when it moves on one day
  if (item.exp_start_date || dayKey(p.start) !== dayKey(p.end)) patch.exp_start_date = stampOf(p.start)
  emit('save', item, patch)
}

/** A click on an empty cell: a new task that day, at that hour for an hour, or all day. */
function createAt({ date, time, isFullDay }) {
  if (justMoved) return
  const day = clampSpan({}, ctx.project, toDate(dayKey(date)), toDate(dayKey(date)), 'span').start
  if (isFullDay || !time) return emit('create', { exp_start_date: `${dayKey(day)} 00:00:00`, exp_end_date: `${dayKey(day)} 00:00:00` })
  const [h, m] = time.split(':').map(Number)
  const start = new Date(day.getFullYear(), day.getMonth(), day.getDate(), h, m || 0)
  emit('create', { exp_start_date: stampOf(start), exp_end_date: stampOf(new Date(start.getTime() + 3600000)) })
}

// first open: this month if it has work, else the month of the item nearest to today
const calendar = ref(null)
onMounted(async () => {
  const now = new Date()
  const dated = props.items.map((i) => toDate(i.exp_start_date) || toDate(i.exp_end_date)).filter(Boolean)
  const sameMonth = (d) => d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth()
  if (!dated.length || dated.some(sameMonth)) return
  await nextTick()
  calendar.value?.setCalendarDate(dated.reduce((a, b) => (Math.abs(b - now) < Math.abs(a - now) ? b : a)))
})
</script>
