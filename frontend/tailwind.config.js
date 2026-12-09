import path from 'node:path'
import frappeUIPreset from 'frappe-ui/tailwind'
import { iconPackPlugin } from './icon-pack-plugin.js'

// frappe-ui's preset emits a class for every Lucide icon in the package (about 3 MB of CSS).
// Its Lucide plugin is the last preset plugin, so drop it and emit only lucide-picked/ instead.
export default {
  presets: [{ ...frappeUIPreset, plugins: frappeUIPreset.plugins.slice(0, -1) }],
  content: [
    './index.html',
    './src/**/*.{vue,js,ts}',
    './node_modules/frappe-ui/src/**/*.{vue,js,ts,jsx,tsx}',
    './node_modules/frappe-ui/frappe/**/*.{vue,js,ts,jsx,tsx}',
  ],
  theme: { extend: {} },
  plugins: [
    iconPackPlugin({
      prefix: 'lucide',
      // run from frontend/ (the build script does); import.meta is not available in this config
      iconsDir: path.resolve(process.cwd(), 'lucide-picked'),
      normalizeStrokeWidth: 1.5,
    }),
  ],
}
