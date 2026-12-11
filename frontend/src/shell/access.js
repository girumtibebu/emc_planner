// Which planners this user may open, from the page's boot (www/emc_planner.py). The server checks every call anyway.
const given = window.planner_access || {}
export const access = { technical: Boolean(given.technical), commercial: Boolean(given.commercial), manager: Boolean(given.manager) }

// the planner a path belongs to, or null for shared pages
export function plannerOf(path) {
  if (path.startsWith('/project-planner')) return 'technical'
  if (path.startsWith('/commercial-planning')) return 'commercial'
  return null
}
