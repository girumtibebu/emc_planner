<template>
  <div class="grid gap-6">
    <section class="grid gap-3">
      <div>
        <h3 class="text-base font-medium text-ink-gray-9">Theme</h3>
        <p class="text-sm text-ink-gray-6">Switch between light, dark, or system theme.</p>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <button
          v-for="opt in THEMES"
          :key="opt.value"
          type="button"
          class="choice"
          :class="{ 'is-on': currentTheme === opt.value }"
          :aria-pressed="currentTheme === opt.value"
          @click="pickTheme(opt.value)"
        >
          <div class="preview" :style="{ background: opt.preview }" />
          <div class="flex items-center justify-between px-3 py-2.5 text-sm text-ink-gray-8">
            <span>{{ opt.label }}</span>
            <span class="radio" :class="{ on: currentTheme === opt.value }" />
          </div>
        </button>
      </div>
    </section>

    <section class="grid gap-3 border-t border-outline-gray-1 pt-6">
      <div>
        <h3 class="text-base font-medium text-ink-gray-9">Layout</h3>
        <p class="text-sm text-ink-gray-6">Choose whether technical pages use the full screen width, or the narrower desk width.</p>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <button
          v-for="opt in LAYOUTS"
          :key="opt.value"
          type="button"
          class="choice"
          :class="{ 'is-on': layout === opt.value }"
          :aria-pressed="layout === opt.value"
          @click="pickLayout(opt.value)"
        >
          <div class="preview flex justify-center bg-surface-gray-1 p-3">
            <div class="h-full rounded bg-surface-base" :style="{ width: opt.width }" />
          </div>
          <div class="flex items-center justify-between px-3 py-2.5 text-sm text-ink-gray-8">
            <span>{{ opt.label }}</span>
            <span class="radio" :class="{ on: layout === opt.value }" />
          </div>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup>
// Theme is shared with the desk: a choice here is saved to the user, as the desk's own switch does.
import { ref } from 'vue'
import { call, useTheme } from 'frappe-ui'
import { showOnDesk } from '../embed'
import { applyLayout, savedLayout } from './appearance'

const { currentTheme, setTheme } = useTheme()
const DESK_THEME = { light: 'Light', dark: 'Dark', system: 'Automatic' }
const THEMES = [
  { value: 'system', label: 'Automatic', preview: 'linear-gradient(90deg, #ffffff 50%, #1c1c1c 50%)' },
  { value: 'light', label: 'Light', preview: '#ffffff' },
  { value: 'dark', label: 'Dark', preview: '#1c1c1c' },
]
const LAYOUTS = [
  { value: 'compact', label: 'Compact', width: '64%' },
  { value: 'full', label: 'Full Width', width: '100%' },
]
const layout = ref(savedLayout())

function pickTheme(mode) {
  setTheme(mode)
  showOnDesk(mode)
  call('frappe.core.doctype.user.user.switch_theme', { theme: DESK_THEME[mode] }).catch(() => {})
}

function pickLayout(value) {
  layout.value = value
  applyLayout(value)
}
</script>

<style scoped>
.choice {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--outline-gray-2, #e5e5e5);
  border-radius: 0.75rem;
  text-align: left;
  background: var(--surface-base, #fff);
}
.choice.is-on {
  border-color: var(--ink-gray-9, #171717);
  box-shadow: 0 0 0 1px var(--ink-gray-9, #171717);
}
.preview {
  height: 6.5rem;
  border-bottom: 1px solid var(--outline-gray-1, #eee);
}
.radio {
  width: 1rem;
  height: 1rem;
  border: 1px solid var(--outline-gray-4, #bbb);
  border-radius: 9999px;
}
.radio.on {
  border: 4px solid var(--ink-gray-9, #171717);
}
</style>
