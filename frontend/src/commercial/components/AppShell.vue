<template>
  <PlannerShell
    v-model:collapsed="collapsed"
    :title="ws?.plan.title || 'Commercial planner'"
    :subtitle="['Commercial', ws?.plan.name].filter(Boolean).join(' · ')"
    :logo="LOGO"
    module="sales"
    :projects-action="openTechnical"
    :on-desk="goToDesk"
  >
    <template #sidebar>
      <div class="flex-1 overflow-y-auto overflow-x-hidden px-2 pt-1">
        <div v-if="ws && !collapsed" class="mt-2 flex flex-col gap-2">
          <SidebarLabel divider>Linked documents</SidebarLabel>
          <button
            v-for="doc in ws.plan.linked"
            :key="doc.doctype + doc.name"
            class="group rounded-xl border bg-surface-base px-3 py-2.5 text-left shadow-2xs transition-colors hover:border-outline-gray-4"
            :class="isOrigin(doc) ? 'border-outline-blue-3' : 'border-outline-gray-2'"
            @click="openDoc(doc)"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs text-ink-gray-6">{{ doc.doctype }}</span>
              <span class="lucide-external-link size-3 text-ink-gray-5 group-hover:text-ink-gray-7" />
            </div>
            <div class="mt-0.5 truncate font-mono text-xs text-ink-gray-9">{{ doc.name }}</div>
            <div class="mt-1.5 flex items-center gap-1.5">
              <Badge v-if="doc.status" :label="doc.status" theme="gray" size="sm" />
              <Badge v-if="isOrigin(doc)" label="Opened from" theme="blue" size="sm" />
            </div>
          </button>
          <div v-if="!ws.plan.linked.length" class="px-2 text-xs text-ink-gray-6">Nothing linked yet.</div>
        </div>
      </div>
    </template>

    <div class="cp-col flex min-h-0 min-w-0 flex-1 flex-col">
      <!-- 48px top bar lines up with the sidebar header -->
      <header class="flex h-12 shrink-0 items-center gap-2 border-b border-outline-gray-1 bg-surface-base px-3 sm:px-5">
        <h1 class="sr-only">{{ ws?.plan.title || planName }}</h1>
        <!-- the crumb clips first, so the actions never sit on top of it -->
        <!-- phones: the app bar above already names the plan and the tabs name the page -->
        <Breadcrumbs :items="crumbs" class="min-w-0 flex-1 overflow-hidden max-sm:hidden" />

        <div class="ml-auto flex shrink-0 items-center gap-2">
          <AssignButton v-if="ws" />
          <SaveStatus v-if="ws" />
          <template v-if="ws">
            <span
              v-if="ws.columns.length > 1"
              class="hidden items-center gap-1 rounded-md bg-surface-gray-2 px-2 py-1 text-xs text-ink-gray-7 md:flex"
            >
              <span class="lucide-columns-2 size-3" /> Comparing {{ ws.columns.length }}
            </span>
            <VersionSwitcher />
          </template>
        </div>
      </header>

      <!-- Page tabs, as in Frappe CRM -->
      <!-- below lg the strip can overflow: its right edge fades so the cut-off tabs read as "more" -->
      <nav aria-label="Plan pages" class="no-scrollbar flex h-11 shrink-0 items-stretch gap-1 overflow-x-auto border-b border-outline-gray-1 bg-surface-base px-3 max-lg:[mask-image:linear-gradient(to_right,black_85%,transparent)] sm:px-5">
        <router-link
          v-for="page in PAGES"
          :key="page.key"
          :to="{ name: page.key, params: { plan: planName } }"
          class="relative flex shrink-0 items-center gap-1.5 rounded-none px-2.5 text-sm outline-none focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ink-gray-5 sm:text-base"
          :class="route.name === page.key ? 'font-medium text-ink-gray-9' : 'text-ink-gray-6 hover:text-ink-gray-8'"
          :aria-current="route.name === page.key ? 'page' : undefined"
        >
          <span v-if="route.name === page.key" class="absolute inset-x-0 bottom-0 h-0.5 bg-ink-gray-9" />
          <span :class="page.icon" class="size-4" />
          {{ page.label }}
          <span v-if="counts[page.key]" class="rounded-full bg-surface-gray-3 px-1.5 text-xs text-ink-gray-6">{{ counts[page.key] }}</span>
        </router-link>
      </nav>

      <main class="cp-main flex min-h-0 flex-1 flex-col overflow-hidden"><slot /></main>
    </div>
  </PlannerShell>
</template>

<script setup>
import { tabletRail } from '../../shell/appearance'
import { computed, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Breadcrumbs, SidebarLabel, useTheme } from 'frappe-ui'
import PlannerShell from '../../shell/PlannerShell.vue'
import AssignButton from './AssignButton.vue'
import SaveStatus from './SaveStatus.vue'
import VersionSwitcher from './VersionSwitcher.vue'
import { PAGES } from '../router'

const { ws, planName, origin, goToDesk, openPanel, openSettings } = inject('cp')
const route = useRoute()
const router = useRouter()

const LOGO = '/assets/emc_planner/commercial/images/commercial_planner.svg'

const collapsed = tabletRail()

const isOrigin = (doc) => origin.doctype === doc.doctype && origin.name === doc.name
const counts = computed(() => ({ versions: ws.value?.versions.length || 0 }))
const openDoc = (doc) => openPanel(doc.doctype, doc.name)

const crumbs = computed(() => {
  const page = PAGES.find((item) => item.key === route.name)
  return [
    { label: ws.value?.plan.title || planName, route: { name: 'plan', params: { plan: planName } } },
    ...(page && page.key !== 'plan' ? [{ label: page.label }] : []),
  ]
})

// Theme starts from the user's Desk theme; the shared shell's Appearance menu saves changes back to it.
const { currentTheme, setTheme } = useTheme()
setTheme({ Light: 'light', Dark: 'dark', Automatic: 'system' }[window.desk_theme] || currentTheme.value)

// Sales module: from a plan, the same project opens in the Projects module.
const technicalProject = computed(() => ws.value?.plan?.project || null)
function openTechnical() {
  router.push(technicalProject.value ? `/project-planner/${encodeURIComponent(technicalProject.value)}` : '/project-planner')
}
</script>
