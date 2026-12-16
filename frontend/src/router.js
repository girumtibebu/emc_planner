import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from './pages/Dashboard.vue'
import { routes as commercialRoutes } from './commercial/router'
import { routes as projectRoutes } from './project/router'
import { access, plannerOf } from './shell/access'

// One router for both planners. Each planner keeps its own URLs, so desk links and overlays still work.
const routes = [
  { path: '/emc-planner', name: 'dashboard', component: Dashboard },
  ...commercialRoutes,
  { path: '/project-planner/my-workspace', name: 'my-workspace', component: () => import('./pages/MyWorkspace.vue') },
  ...projectRoutes,
  { path: '/no-access', name: 'no-access', component: () => import('./pages/NoAccess.vue') },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./pages/NotFound.vue') },
]

const router = createRouter({ history: createWebHistory(), routes })

// the All-pages list is gone: a page list with no page chosen opens the project overview
router.beforeEach((to) => {
  const planner = plannerOf(to.path)
  if (planner && !access[planner]) return { name: 'no-access', query: { planner } }
  if (to.name === 'pages' && !to.params.page) return { name: 'items', params: { project: to.params.project } }
})

export default router
