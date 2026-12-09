// Embedded mode: the planner runs in the desk's overlay. Links inside either planner stay in the overlay;
// other links open in the whole window. The appearance choice is shown on the desk underneath.
export const embedded = window.self !== window.top

const BASES = ['/emc-planner', '/commercial-planning', '/project-planner']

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
    const inside = BASES.some((base) => url.pathname.startsWith(base))
    if (url.origin === window.location.origin && !inside) link.target = '_top'
  })
}
