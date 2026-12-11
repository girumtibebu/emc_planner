import { onScopeDispose, ref } from 'vue'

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

// Tablets (768-1099px) show the sidebar as an icon rail, following the window as it is resized.
// The collapse button still changes it in between.
export function tabletRail() {
  const query = window.matchMedia('(min-width: 768px) and (max-width: 1099px)')
  const collapsed = ref(query.matches)
  const follow = (e) => (collapsed.value = e.matches)
  query.addEventListener('change', follow)
  onScopeDispose(() => query.removeEventListener('change', follow))
  return collapsed
}
