/**
 * Which details rows, columns and cards show. Chosen per view and per layout in Display, saved in the view's
 * `display.layout_fields` ({ List: [...], Kanban: [...] }). `display.card_fields` is the older shared choice
 * (and the one server-made views carry): it still applies to every layout that has no choice of its own.
 */

export const CARD_FIELDS = [
  { value: 'id', label: 'ID' },
  { value: 'type', label: 'Type' },
  { value: 'state', label: 'State' },
  { value: 'priority', label: 'Priority' },
  { value: 'assignees', label: 'Assignees' },
  { value: 'start_date', label: 'Start date' },
  { value: 'due_date', label: 'Due date' },
  { value: 'time', label: 'Time' },
  { value: 'labels', label: 'Labels' },
  { value: 'group', label: 'Category' },
  { value: 'estimate', label: 'Estimate' },
  { value: 'sub_items', label: 'Sub-item count' },
  { value: 'properties', label: 'Type properties' },
]

export const DEFAULT_CARD_FIELDS = ['id', 'type', 'priority', 'assignees', 'due_date', 'labels', 'group']
export const DEFAULT_LIST_FIELDS = ['id', 'type', 'state', 'priority', 'assignees', 'due_date', 'labels', 'group']
// timeline bars and calendar events are small: the essentials only
export const DEFAULT_COMPACT_FIELDS = ['id', 'state', 'assignees']
const DEFAULTS = { List: DEFAULT_LIST_FIELDS, Gantt: DEFAULT_COMPACT_FIELDS, Calendar: DEFAULT_COMPACT_FIELDS }

/** The fields a layout shows. `oneType`: one type is in view, so its own properties may show (on by default). */
export function fieldsFor(display = {}, layout, oneType = false) {
  const chosen = display.layout_fields?.[layout] || display.card_fields
  const fields = chosen || [...(DEFAULTS[layout] || DEFAULT_CARD_FIELDS), ...(oneType ? ['properties'] : [])]
  return oneType ? fields : fields.filter((f) => f !== 'properties')
}

/** `display` with `field` switched on or off for this layout only. */
export function toggleField(display = {}, layout, field, oneType = false) {
  const current = display.layout_fields?.[layout] || display.card_fields || fieldsFor(display, layout, oneType)
  const next = current.includes(field) ? current.filter((f) => f !== field) : [...current, field]
  return { ...display, layout_fields: { ...display.layout_fields, [layout]: next } }
}
