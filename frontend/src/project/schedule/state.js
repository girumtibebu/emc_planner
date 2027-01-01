import { reactive, ref } from 'vue'

export const DAY_MINUTES = 24 * 60
export const SNAP_MINUTES = 5
export const MIN_LENGTH = 10
export const FIRST_VISIBLE_HOUR = 7

export const VIEWS = [
  { label: 'List', value: 'list', iconLeft: 'lucide-list' },
  { label: 'Schedule', value: 'calendar', iconLeft: 'lucide-calendar-days' },
  { label: 'Gantt', value: 'gantt', iconLeft: 'lucide-chart-gantt' },
]

export const KINDS = ['Internal', 'Vendor', 'External']

let counter = 100
export const newId = (prefix) => `${prefix}-${++counter}`
export const snap = (minutes) => Math.round(minutes / SNAP_MINUTES) * SNAP_MINUTES
export const clamp = (value, min, max) => Math.min(max, Math.max(min, value))

const PARTY_FIELD = { Internal: 'department', Vendor: 'vendor', External: 'company_name' }

export const state = reactive({
  view: 'list',
  canWrite: false,
  day: '',
  days: [], // every day that has a tab
  lanes: [], // { kind, party, name, manual: added by hand, hidden: removed by hand }
  activities: [],
  extraDays: [], // the days added by hand
  types: [],
  options: { departments: [], vendors: [], employees: [] },
  people: {}, // employee id -> name
  selectedId: null,
  dialog: null, // the activity being added or edited: a copy, so Cancel changes nothing
  typeDialog: null,
  laneDialog: null,
  paletteOpen: false,
})

// ---- the server's rows ----
const minuteStamp = (value) => (value ? String(value).replace('T', ' ').slice(0, 16) : '')

function toActivity(row) {
  const kind = row.done_by || 'Internal'
  return {
    id: newId('act'), row, type: row.activity_type || '', detail: row.event_activity || '', kind, party: row[PARTY_FIELD[kind]] || '', partyName: row.party_name || '',
    team: row.team || [], contact: row.contact || '', from: minuteStamp(row.from_datetime), to: minuteStamp(row.to_datetime), remark: row.remark || '',
  }
}

// `row` keeps the fields the schedule does not show (person, location, tag)
const toRow = ({ row, type, detail, kind, party, team, contact, from, to, remark }) => ({
  ...row, activity_type: type, event_activity: detail, done_by: kind, department: '', vendor: '', company_name: '', [PARTY_FIELD[kind]]: party, team, contact,
  from_datetime: from && `${from}:00`, to_datetime: to && `${to}:00`, remark,
})

export const toSave = () => ({
  time: state.activities.map(toRow),
  layout: { lanes: state.lanes, days: state.days.filter((day) => state.extraDays.includes(day)) },
})

const MAX_PROJECT_DAYS = 14 // a longer project gets a tab only for the days it uses
export function load(data) {
  history.length = 0
  undoCount.value = 0
  Object.assign(state, {
    canWrite: data.can_write, types: data.types, people: data.people, activities: data.time.map(toActivity), lanes: data.layout.lanes, extraDays: data.layout.days,
    selectedId: null, dialog: null, typeDialog: null, laneDialog: null, paletteOpen: false,
  })
  const [first, last] = [data.project_days[0], data.project_days.at(-1)]
  const days = new Set(state.extraDays)
  if (first && minutesFrom(first, last) < MAX_PROJECT_DAYS * DAY_MINUTES) for (let day = first; day <= last; day = addDays(day, 1)) days.add(day)
  state.days = [...days].sort()
  state.activities.forEach((activity) => {
    ensureDays(activity)
    ensureLane(activity, false)
  })
  if (!state.days.length) state.days = [first || localDay()]
  if (!state.days.includes(state.day)) state.day = state.days[0]
}

export function setOptions(options) {
  state.options = options
  state.people = { ...state.people, ...Object.fromEntries(options.employees.map((employee) => [employee.value, employee.label])) }
}

// ---- undo ----
const history = []
export const undoCount = ref(0)
let lastTag = ''
let lastAt = 0

// typing in one cell is one undo step, not one per letter
function remember(tag = '') {
  const now = Date.now()
  const same = tag && tag === lastTag && now - lastAt < 1500
  lastTag = tag
  lastAt = now
  if (same) return
  history.push(JSON.stringify({ activities: state.activities, lanes: state.lanes, days: state.days, extraDays: state.extraDays }))
  if (history.length > 50) history.shift()
  undoCount.value = history.length
}

export function undo() {
  if (!history.length) return
  Object.assign(state, JSON.parse(history.pop()))
  lastTag = ''
  undoCount.value = history.length
  if (!state.days.includes(state.day)) state.day = state.days[0]
}

// ---- time: 'YYYY-MM-DD HH:mm', and minutes counted from a day's midnight ----
const parse = (stamp) => Date.parse(`${stamp.slice(0, 10)}T${stamp.slice(11, 16) || '00:00'}:00Z`) / 60000
export const minutesFrom = (day, stamp) => parse(stamp) - parse(day)
export const stampAt = (day, minutes) => new Date((parse(day) + minutes) * 60000).toISOString().slice(0, 16).replace('T', ' ')
const localDay = () => new Date().toLocaleDateString('en-CA')
const addDays = (day, count) => stampAt(day, count * DAY_MINUTES).slice(0, 10)

export function formatTime(minutes) {
  const value = ((minutes % DAY_MINUTES) + DAY_MINUTES) % DAY_MINUTES
  return `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`
}
export const formatRange = (start, end) => `${formatTime(start)} – ${formatTime(end)}`
export function formatDuration(minutes) {
  if (minutes < 60) return `${minutes}m`
  return minutes % 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes / 60}h`
}
export const formatDay = (day) => new Date(`${day}T00:00:00Z`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })

// ---- lookups ----
export const NO_PARTY = 'none' // the column of scheduled work with no department
export const NO_PARTY_NAME = 'General'
export const laneKey = (lane) => (lane.party ? `${lane.kind}:${lane.party}` : NO_PARTY)
export const findLane = (key) => state.lanes.find((lane) => laneKey(lane) === key)
// a column shows while an activity uses it, or when it was added by hand
export function visibleLanes() {
  const used = new Set(state.activities.filter((activity) => activity.party || isScheduled(activity)).map(laneKey))
  return state.lanes.filter((lane) => !lane.hidden && (lane.manual || used.has(laneKey(lane))))
}
export function partyName(kind, party) {
  const options = { Internal: state.options.departments, Vendor: state.options.vendors }[kind]
  return options?.find((option) => option.value === party)?.label || party
}
export const findActivity = (id) => state.activities.find((activity) => activity.id === id)
export const findType = (id) => state.types.find((type) => type.id === id)
export const typeLabel = (activity) => findType(activity?.type)?.label || activity?.type || ''
export const colorOf = (activity) => findType(activity?.type)?.color || '#6B7280'
// the fields a type does not need: 'party', 'team', 'remark'
export const skipsOf = (id) => findType(id)?.skips || []
// a value an activity already has still shows, so nothing is in the message that the page hides
export const uses = (activity, field) => !skipsOf(activity.type).includes(field) || Boolean(activity[field].length || (field === 'team' && activity.contact))
export const titleOf = (activity) => activity.detail || typeLabel(activity) || 'Untitled activity'
export const isScheduled = (activity) => Boolean(activity.from && activity.to && parse(activity.to) > parse(activity.from))
export const lengthOf = (activity) => (activity.from && activity.to ? Math.max(MIN_LENGTH, parse(activity.to) - parse(activity.from)) : findType(activity.type)?.duration || 60)
export const unscheduled = () => state.activities.filter((activity) => !isScheduled(activity))
export function teamLabel(activity) {
  if (activity.kind !== 'Internal') return activity.contact
  return activity.team.map((id) => state.people[id] || id).join(', ')
}

// The blocks of one column on one day. Work that overlaps sits side by side; work past midnight shows on both days.
export function blocksIn(key, day) {
  const blocks = state.activities
    .filter((activity) => isScheduled(activity) && laneKey(activity) === key)
    .map((activity) => ({ activity, start: minutesFrom(day, activity.from), end: minutesFrom(day, activity.to) }))
    .filter((block) => block.start < DAY_MINUTES && block.end > 0)
    .sort((a, b) => a.start - b.start || b.end - a.end)
  let group = []
  let groupEnd = -Infinity
  const close = () => group.forEach((block) => (block.columns = Math.max(...group.map((other) => other.column)) + 1))
  for (const block of blocks) {
    if (block.start >= groupEnd) {
      close()
      group = []
      groupEnd = -Infinity
    }
    const taken = group.filter((other) => other.end > block.start).map((other) => other.column)
    block.column = 0
    while (taken.includes(block.column)) block.column++
    group.push(block)
    groupEnd = Math.max(groupEnd, block.end)
  }
  close()
  return blocks
}

// ---- changes ----
// `show` brings back a column that was removed, because someone uses it again
function ensureLane({ kind, party, partyName: name }, show = true) {
  const lane = findLane(laneKey({ kind, party }))
  if (!lane) state.lanes.push({ kind, party, name: party ? name || partyName(kind, party) : NO_PARTY_NAME })
  else if (show && lane.hidden) lane.hidden = false
}

function ensureDays({ from, to }) {
  for (const stamp of [from, to]) {
    const day = stamp?.slice(0, 10)
    // ending at midnight does not open the next day
    if (!day || state.days.includes(day) || (stamp === to && stamp.slice(11, 16) === '00:00')) continue
    state.days = [...state.days, day].sort()
  }
}

// A different party means different people; moving between our own departments keeps the team.
function withParty(activity, patch) {
  const kind = patch.kind ?? activity.kind
  const party = patch.party ?? activity.party
  if (kind === activity.kind && party === activity.party) return patch
  const named = { ...patch, partyName: partyName(kind, party) }
  if (kind !== activity.kind) return { team: [], contact: '', ...named, party: patch.party ?? '' }
  return kind === 'Internal' ? named : { contact: '', ...named }
}

const BLANK = { party: { kind: 'Internal', party: '' }, team: { team: [], contact: '' }, remark: { remark: '' } }
const blankFor = (type) => Object.assign({}, ...skipsOf(type).map((field) => BLANK[field]))

export const blankActivity = (fields = {}) => ({ type: '', detail: '', kind: 'Internal', party: '', team: [], contact: '', from: '', to: '', remark: '', ...fields })

export function addActivity(fields) {
  remember()
  const activity = { ...blankActivity(fields), ...blankFor(fields.type), id: newId('act') }
  activity.partyName = partyName(activity.kind, activity.party)
  state.activities.push(activity)
  ensureLane(activity)
  ensureDays(activity)
  return activity
}

export function updateActivity(id, patch) {
  const activity = findActivity(id)
  if (!activity || Object.entries(patch).every(([key, value]) => activity[key] === value)) return
  if ('type' in patch && patch.type !== activity.type) patch = { ...patch, ...blankFor(patch.type) }
  remember(`${id}:${Object.keys(patch).join()}`)
  Object.assign(activity, withParty(activity, patch))
  ensureLane(activity)
  ensureDays(activity)
}

/** Moving the start keeps the length. Clearing one time clears both. Returns false when the end is not after the start. */
export function setTime(id, field, stamp) {
  const activity = findActivity(id)
  if (!stamp) return unschedule(id)
  if (field === 'to' && activity.from && parse(stamp) <= parse(activity.from)) return false
  const length = lengthOf(activity)
  if (field === 'from') return updateActivity(id, { from: stamp, to: stampAt(stamp.slice(0, 10), minutesFrom(stamp.slice(0, 10), stamp) + length) })
  updateActivity(id, activity.from ? { to: stamp } : { from: stampAt(stamp.slice(0, 10), minutesFrom(stamp.slice(0, 10), stamp) - length), to: stamp })
}
export const unschedule = (id) => updateActivity(id, { from: '', to: '' })

export function removeActivity(id) {
  remember()
  state.activities = state.activities.filter((activity) => activity.id !== id)
  if (state.selectedId === id) state.selectedId = null
}

export function nudge(id, delta, resize) {
  const activity = findActivity(id)
  if (!activity || !isScheduled(activity)) return
  const day = activity.from.slice(0, 10)
  const start = minutesFrom(day, activity.from)
  const length = lengthOf(activity)
  if (resize) return updateActivity(id, { to: stampAt(day, start + Math.max(MIN_LENGTH, length + delta)) })
  updateActivity(id, { from: stampAt(day, start + delta), to: stampAt(day, start + delta + length) })
}

export function addLane({ kind, party }) {
  remember()
  ensureLane({ kind, party })
  findLane(laneKey({ kind, party })).manual = true
}

export function removeLane(key) {
  remember()
  state.activities.filter((activity) => laneKey(activity) === key).forEach((activity) => Object.assign(activity, { from: '', to: '' }))
  Object.assign(findLane(key), { manual: false, hidden: true })
}

export function shiftLane(key, direction) {
  const lanes = visibleLanes()
  const lane = findLane(key)
  const neighbour = lanes[lanes.indexOf(lane) + direction]
  if (!neighbour) return
  remember()
  const from = state.lanes.indexOf(lane)
  const to = state.lanes.indexOf(neighbour)
  state.lanes.splice(to, 0, state.lanes.splice(from, 1)[0])
}

export function addDay(day) {
  if (!state.days.includes(day)) {
    remember()
    state.extraDays = [...state.extraDays, day]
    state.days = [...state.days, day].sort()
  }
  state.day = day
}
export const nextDay = () => addDays(state.days.at(-1), 1)

export const typeUsage = (id) => state.activities.filter((activity) => activity.type === id).length
// the server saved the types; `renamed` is [old name, new name]
export function setTypes(types, renamed) {
  state.types = types
  if (renamed) state.activities.filter((activity) => activity.type === renamed[0]).forEach((activity) => (activity.type = renamed[1]))
}

// ---- options for the pickers ----
export const typeOptions = () => state.types.map((type) => ({ value: type.id, label: type.label, iconClass: type.icon, color: type.color }))
export const partyOptions = (kind) => (kind === 'Vendor' ? state.options.vendors : state.options.departments)
// the department's own people first
export const teamOptions = (department) => [...state.options.employees].sort((a, b) => (b.department === department) - (a.department === department))

// a card is a light tint of its type's color, in light and dark mode
const tint = (color, share) => `color-mix(in srgb, ${color} ${share}%, var(--surface-base))`
export const cardStyle = (color) => ({ backgroundColor: tint(color, 14), borderColor: tint(color, 35) })

// ---- the list: by start time, then what waits for one ----
export const listRows = () => [...[...state.activities].filter((activity) => activity.from).sort((a, b) => a.from.localeCompare(b.from)), ...state.activities.filter((activity) => !activity.from)]
