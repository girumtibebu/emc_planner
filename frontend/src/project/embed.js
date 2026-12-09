// Embedded mode: the planner runs in the desk's overlay (emc_utils planner_overlay.js). Links that leave the planner
// open in the whole window, and the planner's appearance choice is shown on the desk underneath.
export const embedded = window.self !== window.top

const BASE = '/project-planner'

// The desk's appearance (light, dark or automatic) when the planner runs in the desk's overlay; null otherwise.
export function deskTheme() {
  if (!embedded) return null
  try {
    const mode = window.parent.document.documentElement.getAttribute('data-theme-mode')
    return { light: 'light', dark: 'dark', automatic: 'system' }[mode] || null
  } catch {
    return null
  }
}

// mode: 'light' | 'dark' | 'system'. The desk keeps its own names: light, dark, automatic.
export function showOnDesk(mode) {
  if (!embedded) return
  try {
    const desk = window.parent
    desk.document.documentElement.setAttribute('data-theme-mode', mode === 'system' ? 'automatic' : mode)
    desk.frappe?.ui?.set_theme?.()
  } catch {
    // the desk is not reachable from here; the choice is still saved to the user
  }
}

export function setupEmbed() {
  if (!embedded) return
  document.documentElement.classList.add('embedded')
  document.addEventListener('click', (event) => {
    const link = event.target.closest?.('a[href]')
    if (!link || link.target || event.defaultPrevented) return
    const url = new URL(link.href, window.location.origin)
    if (url.origin === window.location.origin && !url.pathname.startsWith(BASE)) link.target = '_top'
  })
}
