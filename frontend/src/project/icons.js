// Icons for views, pages, lists and groups: every Lucide icon Frappe UI ships, stored as its class name (e.g. lucide-star).
// An icon can carry a colour after a #, e.g. lucide-star#text-ink-green-7. Older items may still hold an emoji.
export function splitIcon(icon = '') {
  const [name = '', color = ''] = String(icon || '').split('#')
  return { name, color }
}
export const joinIcon = (name, color) => (!name ? '' : color ? `${name}#${color}` : name)
export const isLucide = (icon) => splitIcon(icon).name.startsWith('lucide-')

// emoji saved before the icons were Lucide, shown as the Lucide icon closest to them
const EMOJI = {
  '🎤': 'mic', '📺': 'monitor', '💡': 'lightbulb', '⚡': 'zap', '🪝': 'anchor', '📦': 'package', '📝': 'notebook-pen', '🔁': 'repeat',
  '✅': 'circle-check', '🗒': 'sticky-note', '⚠': 'triangle-alert', '📄': 'file-text', '📋': 'clipboard-list', '📅': 'calendar', '🗓': 'calendar-days',
  '📊': 'chart-bar', '📈': 'chart-line', '📌': 'map-pin', '📎': 'paperclip', '📁': 'folder', '📂': 'folder-open', '🔊': 'volume-2', '🎧': 'headphones',
  '🎥': 'video', '📷': 'camera', '🎬': 'clapperboard', '🎵': 'music', '🎶': 'music', '🔌': 'zap', '🔧': 'wrench', '🛠': 'hammer', '🚚': 'truck',
  '🍽': 'utensils', '☕': 'coffee', '👥': 'users', '👤': 'user', '💰': 'banknote', '💵': 'banknote', '🧾': 'receipt', '⭐': 'star', '🔥': 'flame',
  '🎯': 'target', '🏁': 'flag', '🚩': 'flag', '❗': 'circle-alert', '❓': 'circle-help', '🔒': 'lock', '🔑': 'key', '🏢': 'building-2', '🏠': 'house',
  '📍': 'map-pin', '🗺': 'map', '✈': 'plane', '🚗': 'car', '📞': 'phone', '✉': 'mail', '📧': 'mail', '💬': 'message-square', '🖥': 'monitor',
  '💻': 'laptop', '📱': 'smartphone', '🎉': 'party-popper', '🎪': 'tent', '🎭': 'sparkles', '🏆': 'trophy', '✏': 'pencil', '🗑': 'trash-2', '🔍': 'search',
}
/** The icon to draw: a Lucide icon as it is, a known emoji as its Lucide match, anything else unchanged. */
export function lucideOf(icon) {
  if (!icon || isLucide(icon)) return icon
  const name = EMOJI[String(icon).replace(/[\uFE0F\u200D]/g, '')]
  return name ? `lucide-${name}` : icon
}

// a page with no icon of its own shows its kind's; pages are violet and lists amber, in the sidebar and the page header alike
export const PAGE_KIND_ICON = {
  List: 'lucide-table',
  Notes: 'lucide-file-text',
  Brief: 'lucide-notebook-pen',
  Debrief: 'lucide-clipboard-check',
  'Call Sheet': 'lucide-phone-call',
  'Run Sheet': 'lucide-list-ordered',
}
export const pageKindIcon = (page) => PAGE_KIND_ICON[page?.page_kind] || 'lucide-file-text'
export const PAGE_INK = 'text-ink-violet-7'
export const LIST_INK = 'text-ink-amber-7'
export const pageColor = (page) => (page?.page_kind === 'List' ? LIST_INK : PAGE_INK)
