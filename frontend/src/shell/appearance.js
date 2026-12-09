// The planners' layout choice: Full Width (default) or Compact, as the desk offers. Kept in this browser.
const KEY = 'planner-layout'

export function savedLayout() {
  try {
    return localStorage.getItem(KEY) === 'compact' ? 'compact' : 'full'
  } catch {
    return 'full'
  }
}

export function applyLayout(value) {
  try {
    localStorage.setItem(KEY, value)
  } catch {
    // private windows may refuse storage; the choice still applies for this visit
  }
  document.documentElement.dataset.layout = value
}
