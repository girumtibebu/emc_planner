<template>
  <div class="flex h-full overflow-hidden bg-surface-base text-ink-gray-8">
    <div v-if="drawerOpen" class="fixed inset-0 z-40 bg-black/30 md:hidden" @click="drawerOpen = false" />

    <!-- one sidebar for both planners: the header and menu are the same; the body comes from the module -->
    <aside
      :class="['relative z-50 flex h-full shrink-0 border-r border-outline-gray-1 max-md:!fixed max-md:inset-y-0 max-md:left-0 max-md:bg-surface-base max-md:shadow-xl max-md:transition-transform', drawerOpen ? 'max-md:translate-x-0' : 'max-md:-translate-x-full']"
    >
      <Sidebar v-model:collapsed="collapsed">
        <div class="planner-head px-2">
          <SidebarHeader :title="title" :subtitle="subtitle" :logo="logo" :menu-items="menu" />
        </div>
        <div class="flex min-h-0 flex-1 flex-col">
          <slot name="sidebar" />
        </div>
        <div class="mt-auto flex flex-col gap-0.5 px-2 pb-2 pt-1">
          <ClosingPanel v-if="project" :project="project" :class="module === 'projects' && !collapsed && 'pl-3'" @changed="onClosed?.()" />
          <slot name="footer" />
        </div>
      </Sidebar>
      <!-- the sidebar's edge: a click folds or opens it -->
      <div
        class="peer group absolute inset-y-0 -right-1 z-10 w-2 cursor-pointer"
        :style="{ cursor: collapsed ? 'e-resize' : 'w-resize' }"
        :title="collapsed ? 'Open sidebar' : 'Collapse sidebar'"
        @click="collapsed = !collapsed"
      >
        <span class="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-surface-gray-3 group-hover:w-0.5 group-hover:bg-surface-gray-8" />
      </div>
      <button
        type="button"
        class="absolute -right-3 bottom-[14px] z-20 flex size-6 items-center justify-center rounded-full border border-outline-gray-2 bg-surface-base text-ink-gray-6 shadow-sm"
        :title="collapsed ? 'Open sidebar' : 'Collapse sidebar'"
        @click="collapsed = !collapsed"
      >
        <span class="lucide-chevron-left size-3.5 transition-transform" :class="collapsed && 'rotate-180'" />
      </button>
    </aside>

    <div class="flex min-w-0 flex-1 flex-col" :class="module === 'projects' && 'max-md:pb-14'">
      <div class="flex h-12 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-3 md:hidden">
        <Button variant="ghost" icon="lucide-menu" title="Menu" @click="drawerOpen = true" />
        <span class="truncate text-sm font-medium text-ink-gray-9">{{ title }}</span>
      </div>
      <component :is="module === 'sales' ? 'div' : 'main'" :class="['flex min-h-0 flex-1 flex-col', module === 'projects' && 'planner-main']">
        <slot />
      </component>
    </div>

    <SettingsDialog v-model="settingsOpen" />
    <ConfirmDialog />

    <Dialog v-model="aboutOpen" title="About">
      <div class="flex items-center gap-3">
        <img v-if="logo" :src="logo" class="size-10 rounded-md" alt="" />
        <div>
          <div class="text-base-medium text-ink-gray-9">EMC Planner</div>
          <div class="text-sm text-ink-gray-6">Commercial plans and project planning in one app.</div>
        </div>
      </div>
    </Dialog>
  </div>
</template>

<script setup>
import { access } from './access'
import { computed, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Button, Dialog, Sidebar, SidebarHeader, call, useTheme } from 'frappe-ui'
import { embedded, showOnDesk } from '../embed'
import ClosingPanel from './ClosingPanel.vue'
import ConfirmDialog from '../project/components/ConfirmDialog.vue'
import SettingsDialog from '../commercial/components/SettingsDialog.vue'
import { applyLayout, savedLayout } from './appearance'

// The shared frame for both planners. A module passes its title, its sidebar body (slot "sidebar"),
// its footer rows (slot "footer") and the few actions that differ, such as Settings.
const props = defineProps({
  title: { type: String, default: 'EMC Planner' },
  subtitle: { type: String, default: '' },
  // the job on screen: shows its Closing row; onClosed runs after it is closed or reopened
  project: { type: String, default: '' },
  onClosed: { type: Function, default: null },
  logo: { type: String, default: '/assets/frappe/images/frappe-framework-logo.svg' },
  // 'sales' | 'projects' | 'home': the module on screen, so its entry in the Module menu is disabled
  module: { type: String, default: 'home' },
  salesAction: { type: Function, default: null },
  projectsAction: { type: Function, default: null },
  onDesk: { type: Function, default: null },
  // module-only preference rows, e.g. "Save as template"
  preferences: { type: Array, default: () => [] },
  deskHref: { type: String, default: '/desk' },
})

const collapsed = defineModel('collapsed', { type: Boolean, default: false })
const router = useRouter()
const route = useRoute()
const drawerOpen = defineModel('drawerOpen', { type: Boolean, default: false })
const aboutOpen = ref(false)
const settingsOpen = ref(false)
watch(() => route.fullPath, () => (drawerOpen.value = false))

applyLayout(savedLayout())
function go(url) {
  router.push(url)
}

// opened as an overlay on the desk document: close it, the desk is already underneath
function backToDesk() {
  if (embedded) return window.parent.postMessage({ type: 'cp:close' }, window.location.origin)
  window.location.href = props.deskHref
}

const menu = computed(() => [
  {
    group: 'Module',
    hideLabel: true,
    options: [
      // only the planners this user may open
      ...(access.commercial ? [{ label: 'Commercial', icon: 'lucide-receipt', disabled: props.module === 'sales', onClick: props.salesAction || (() => go('/emc-planner')) }] : []),
      ...(access.technical ? [{ label: 'Technical', icon: 'lucide-wrench', disabled: props.module === 'projects', onClick: props.projectsAction || (() => go('/project-planner')) }] : []),
      { label: 'Back to Desk', icon: 'lucide-arrow-left', onClick: props.onDesk || backToDesk },
    ],
  },
  {
    group: 'Preferences',
    hideLabel: true,
    options: [
      { label: 'Settings', icon: 'lucide-settings', onClick: () => (settingsOpen.value = true) },
      ...props.preferences,
      {
        label: 'Help',
        icon: 'lucide-circle-help',
        submenu: [
          { label: 'About', icon: 'lucide-info', onClick: () => (aboutOpen.value = true) },
          ...(window.help_links || []).map((item) => ({ label: item.label, icon: 'lucide-external-link', onClick: () => window.open(item.route, '_blank') })),
        ],
      },
    ],
  },
  {
    group: 'Account',
    hideLabel: true,
    options: [{ label: 'Log out', icon: 'lucide-log-out', theme: 'red', onClick: () => (window.location.href = '/?cmd=web_logout') }],
  },
])
</script>
