import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from './pages/Dashboard.vue'
import { routes as commercialRoutes } from './commercial/router'
import { routes as projectRoutes } from './project/router'

// One router for both planners. Each planner keeps its own URLs, so desk links and overlays still work.
const routes = [
  { path: '/emc-planner', name: 'dashboard', component: Dashboard },
  ...commercialRoutes,
  ...projectRoutes,
  // unknown URLs go to the dashboard, which lists both planners
  { path: '/:pathMatch(.*)*', redirect: '/emc-planner' },
]

const router = createRouter({ history: createWebHistory(), routes })

// the All-pages list is gone: a page list with no page chosen opens the project overview
router.beforeEach((to) => {
  if (to.name === 'pages' && !to.params.page) return { name: 'items', params: { project: to.params.project } }
})

export default router
