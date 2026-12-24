/** Small pure helpers shared by the layouts. */

export const STATE_GROUPS = ['Backlog', 'Unstarted', 'Started', 'Completed', 'Cancelled']
/** Units of an item: the options of `unit` on EMC Planner List Line. */
export const UNITS = ['pcs', 'sqm', 'm', 'pair', 'set', 'kit', 'lot']
export const PRIORITIES = ['Urgent', 'High', 'Medium', 'Low']
export const PRIORITY_ICON = {
  Urgent: 'lucide-circle-alert',
  High: 'lucide-signal-high',
  Medium: 'lucide-signal-medium',
  Low: 'lucide-signal-low',
}
export const PRIORITY_COLOR = { Urgent: 'text-ink-red-5', High: 'text-ink-amber-7', Medium: 'text-ink-gray-7', Low: 'text-ink-gray-5' }

// The icons a task type may use. Listed here as literals so Tailwind builds their mask classes.
export const TYPE_ICONS = [
  'lucide-square-check', 'lucide-flag', 'lucide-milestone', 'lucide-calendar-clock', 'lucide-truck',
  'lucide-video', 'lucide-camera', 'lucide-clapperboard', 'lucide-mic', 'lucide-music', 'lucide-lightbulb',
  'lucide-palette', 'lucide-pen-tool', 'lucide-package', 'lucide-map-pin', 'lucide-users', 'lucide-phone',
  'lucide-file-text', 'lucide-receipt', 'lucide-hammer', 'lucide-wrench', 'lucide-sparkles', 'lucide-bug',
  'lucide-star', 'lucide-circle-dot', 'lucide-phone-call', 'lucide-package-search',
]

export const COLORS = ['#6B7280', '#EF4444', '#F59E0B', '#10B981', '#3B82F6', '#8B5CF6', '#EC4899', '#14B8A6', '#9CA3AF']

export function itemId(project, item) {
  return project?.key && item?.ep_sequence ? `${project.key}-${item.ep_sequence}` : item?.name
}

export function toDate(value) {
  if (!value) return null
  if (value instanceof Date) return new Date(value.getTime())
  // date-only strings are local days, not UTC midnight
  const text = String(value)
  const d = new Date(text.length === 10 ? `${text}T00:00:00` : text.replace(' ', 'T'))
  return Number.isNaN(d.getTime()) ? null : d
}

export function dayKey(date) {
  const d = toDate(date)
  if (!d) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function addDays(date, days) {
  const d = new Date(toDate(date))
  d.setDate(d.getDate() + days)
  return d
}

export function diffDays(a, b) {
  const start = toDate(dayKey(a))
  const end = toDate(dayKey(b))
  return Math.round((end - start) / 86400000)
}

/** Datetime string ERPNext accepts, keeping the time of day of `original` when there is one. */
export function withDay(day, original) {
  const time = original && String(original).length > 10 ? String(original).slice(11, 19) : '00:00:00'
  return `${dayKey(day)} ${time}`
}

export function formatDate(value, opts = { day: 'numeric', month: 'short' }) {
  const d = toDate(value)
  return d ? d.toLocaleDateString(undefined, opts) : ''
}

export function isOverdue(item) {
  const end = toDate(item.exp_end_date)
  return Boolean(end) && !['Completed', 'Cancelled'].includes(item.status) && dayKey(end) < dayKey(new Date())
}

export function timeAgo(value) {
  const d = toDate(value)
  if (!d) return ''
  const s = Math.round((Date.now() - d.getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`
  return formatDate(d, { day: 'numeric', month: 'short', year: 'numeric' })
}

/**
 * Put each sub-item right after its parent (and its parent's earlier sub-items), keeping the
 * given order among siblings. A sub-item whose parent is not in the list stays where it is.
 * Returns the items in that order, and a Map of name -> depth for indenting.
 */
export function treeOrder(items) {
  const present = new Set(items.map((i) => i.name))
  const children = new Map()
  const roots = []
  for (const item of items) {
    if (item.parent_task && present.has(item.parent_task) && item.parent_task !== item.name) {
      if (!children.has(item.parent_task)) children.set(item.parent_task, [])
      children.get(item.parent_task).push(item)
    } else roots.push(item)
  }
  const out = []
  const depth = new Map()
  const seen = new Set()
  const walk = (item, level) => {
    if (seen.has(item.name)) return // a parent loop in bad data
    seen.add(item.name)
    out.push(item)
    depth.set(item.name, level)
    for (const child of children.get(item.name) || []) walk(child, level + 1)
  }
  roots.forEach((item) => walk(item, 0))
  items.forEach((item) => walk(item, 0)) // items in a parent loop have no root: list them flat
  return { items: out, depth }
}

/** Group items by a key function, keeping the order of `keys` and adding unknown keys at the end. */
export function groupItems(items, keyOf, keys = []) {
  const groups = new Map(keys.map((k) => [k, []]))
  for (const item of items) {
    const values = [].concat(keyOf(item))
    for (const value of values.length ? values : ['']) {
      if (!groups.has(value)) groups.set(value, [])
      groups.get(value).push(item)
    }
  }
  return groups
}

export function escapeHtml(text) {
  return String(text ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
}

/** The days an item's start and end may take, as ERPNext checks them: inside the project's dates,
 *  start on or before end, a sub-item's end not after its parent's, a parent's end not before its sub-items'.
 *  Returns YYYY-MM-DD strings, or undefined where there is no limit. */
export function dateBounds(item, project) {
  const day = (v) => (v ? dayKey(v) : undefined)
  const latest = (...v) => v.filter(Boolean).sort().pop()
  const earliest = (...v) => v.filter(Boolean).sort()[0]
  const pStart = day(project?.expected_start_date)
  const pEnd = day(project?.expected_end_date)
  return {
    start: { min: pStart, max: earliest(pEnd, day(item.exp_end_date)) },
    end: { min: latest(pStart, day(item.exp_start_date), day(item.children_end)), max: earliest(pEnd, day(item.parent_end)) },
  }
}

/** `date` moved onto the nearest day in min..max (YYYY-MM-DD, either may be missing), keeping its time of day. */
function clampDay(date, min, max) {
  if (min && dayKey(date) < min) return addDays(date, diffDays(date, min))
  if (max && dayKey(date) > max) return addDays(date, diffDays(date, max))
  return date
}

/** A dragged span (Dates) held to the days dateBounds allows.
 *  mode: 'move' shifts both ends together, 'start' / 'end' resize one end, 'span' places both (drawing a new span). */
export function clampSpan(item, project, start, end, mode) {
  // the item's own dates are what is being dragged, so they set no limit here
  const b = dateBounds({ ...item, exp_start_date: null, exp_end_date: null }, project)
  if (mode === 'move') {
    let lo = -Infinity
    let hi = Infinity
    if (b.start.min) lo = Math.max(lo, diffDays(start, b.start.min))
    if (b.end.min) lo = Math.max(lo, diffDays(end, b.end.min))
    if (b.end.max) hi = Math.min(hi, diffDays(end, b.end.max))
    const shift = lo > hi ? 0 : Math.min(hi, Math.max(lo, 0)) // 0 = the span already moved by the caller
    return { start: addDays(start, shift), end: addDays(end, shift) }
  }
  const s = mode === 'end' ? start : clampDay(start, b.start.min, b.end.max)
  const endMin = [dayKey(s), b.end.min].filter(Boolean).sort().pop()
  const e = mode === 'start' ? end : clampDay(end, endMin, b.end.max)
  return { start: mode === 'end' ? s : clampDay(s, b.start.min, dayKey(e)), end: e }
}

// frappe-ui's Calendar has seven colours, by hue
const CALENDAR_HUES = { orange: 25, amber: 40, green: 150, cyan: 190, blue: 210, violet: 255, pink: 325 }

/** The frappe-ui Calendar colour nearest to a hex colour; greys become blue. */
export function calendarColor(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '')
  if (!m) return 'blue'
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255)
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  if (max - min < 0.15) return 'blue'
  const d = max - min
  let h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4
  h = (h * 60 + 360) % 360
  const dist = (a) => Math.min(Math.abs(a - h), 360 - Math.abs(a - h))
  return Object.keys(CALENDAR_HUES).reduce((best, name) => (dist(CALENDAR_HUES[name]) < dist(CALENDAR_HUES[best]) ? name : best))
}
