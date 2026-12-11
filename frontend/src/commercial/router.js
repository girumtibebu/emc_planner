// Commercial Planner routes. The merged router (src/router.js) mounts them under /commercial-planning.
const C = '/commercial-planning'

const PlanPage = () => import('./pages/PlanPage.vue')
const VersionsPage = () => import('./pages/VersionsPage.vue')
const ActivityPage = () => import('./pages/ActivityPage.vue')
const DetailsPage = () => import('./pages/DetailsPage.vue')
const SourcingPage = () => import('./pages/SourcingPage.vue')
const FinancePage = () => import('./pages/FinancePage.vue')

export const PAGES = [
  { key: 'plan', label: 'Cost plan', icon: 'lucide-table-2' },
  { key: 'sourcing', label: 'Sourcing', icon: 'lucide-truck' },
  { key: 'finance', label: 'Finance', icon: 'lucide-wallet' },
  { key: 'documents', label: 'Documents', icon: 'lucide-files' },
  { key: 'versions', label: 'Versions', icon: 'lucide-layers' },
  { key: 'activity', label: 'Activity', icon: 'lucide-history' },
  { key: 'details', label: 'Details', icon: 'lucide-info' },
]

export const routes = [
  // the bare URL has no plan: the Desk lists the plans
  { path: C, component: { render: () => null }, beforeEnter: () => { window.location.replace('/app/commercial-planner'); return false } },
  { path: `${C}/plan/:plan`, redirect: (to) => `${C}/plan/${to.params.plan}/plan` },
  { path: `${C}/plan/:plan/plan`, name: 'plan', component: PlanPage },
  { path: `${C}/plan/:plan/sourcing`, name: 'sourcing', component: SourcingPage },
  { path: `${C}/plan/:plan/finance`, name: 'finance', component: FinancePage },
  { path: `${C}/plan/:plan/versions`, name: 'versions', component: VersionsPage },
  { path: `${C}/plan/:plan/activity`, name: 'activity', component: ActivityPage },
  { path: `${C}/plan/:plan/comments`, redirect: (to) => `${C}/plan/${to.params.plan}/activity` },
  { path: `${C}/plan/:plan/documents`, name: 'documents', component: () => import('./pages/DocumentsPage.vue') },
  { path: `${C}/plan/:plan/details`, name: 'details', component: DetailsPage },
]

