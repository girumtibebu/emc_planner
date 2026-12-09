// Project Planner routes. The merged router (src/router.js) mounts them under /project-planner, the URL the desk uses.
const P = '/project-planner'

export const routes = [
  { path: P, redirect: '/emc-planner' },
  { path: `${P}/:project`, redirect: (to) => ({ name: 'items', params: to.params }) },
  { path: `${P}/:project/items`, name: 'items', component: () => import('./pages/WorkItems.vue') },
  { path: `${P}/:project/new-work-item`, name: 'new-work-item', component: () => import('./pages/NewWorkItem.vue') },
  { path: `${P}/:project/types/:type`, name: 'type', component: () => import('./pages/WorkItems.vue') },
  { path: `${P}/:project/item/:id`, name: 'item', component: () => import('./pages/ItemPage.vue') },
  { path: `${P}/:project/new-page`, name: 'new-page', component: () => import('./pages/NewPage.vue') },
  { path: `${P}/:project/pages/:page?`, name: 'pages', component: () => import('./pages/Pages.vue') },
  { path: `${P}/:project/settings`, name: 'settings', component: () => import('./pages/Settings.vue') },
  { path: `${P}/:project/datasheets/:name?`, name: 'datasheets', component: () => import('./pages/Datasheets.vue') },
  { path: `${P}/:project/schedule`, name: 'schedule', component: () => import('./pages/Schedule.vue') },
]
