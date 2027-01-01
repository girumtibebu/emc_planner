import './index.css'

import { createApp, defineAsyncComponent } from 'vue'
import { FrappeUI, setConfig, frappeRequest, useTheme } from 'frappe-ui'
import App from './App.vue'
import router from './router'
import { startLive } from './project/live'
import { setupEmbed, deskTheme } from './embed'

setConfig('resourceFetcher', frappeRequest)
setupEmbed()
// apply the saved (or the system's) light or dark theme before the first screen
const theme = useTheme()
if (deskTheme()) theme.setTheme(deskTheme())

// a shared schedule is this page with only that screen: www/emc_planner.py
const sharedSchedule = window.shared_schedule

// benches other than the first use another socket port (e.g. 9001), so take it from the server
const app = createApp(sharedSchedule ? defineAsyncComponent(() => import('./project/schedule/SharedSchedule.vue')) : App, sharedSchedule && { data: sharedSchedule })
  .use(FrappeUI, { socketio: !sharedSchedule && { port: Number(window.socketio_port) || 9000 } })
if (!sharedSchedule) {
  app.use(router)
  startLive()
}
app.mount('#app')
