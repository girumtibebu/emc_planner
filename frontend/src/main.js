import './index.css'

import { createApp } from 'vue'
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

// benches other than the first use another socket port (e.g. 9001), so take it from the server
const app = createApp(App)
  .use(FrappeUI, { socketio: { port: Number(window.socketio_port) || 9000 } })
  .use(router)
startLive()
app.mount('#app')
