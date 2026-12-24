<template>
  <PlannerShell
    v-model:collapsed="collapsed"
    :title="ws?.plan.title || 'Commercial planner'"
    :subtitle="['Commercial', ws?.plan.name].filter(Boolean).join(' · ')"
    :logo="LOGO"
    :project="ws?.plan.project || ''"
    module="sales"
    :projects-action="openTechnical"
    :on-desk="goToDesk"
  >
    <template #sidebar>
      <nav aria-label="Plan pages" class="flex flex-1 flex-col gap-0.5 overflow-y-auto overflow-x-hidden px-2 pt-1">
        <!-- SidebarItem draws no keyboard focus of its own -->
        <SidebarItem
          v-for="page in PAGES"
          :key="page.key"
          :label="page.label"
          :icon="page.icon"
          :to="{ name: page.key, params: { plan: planName } }"
          class="has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-ink-gray-5"
        >
          <template v-if="counts[page.key]" #suffix>
            <span class="mr-2 text-sm text-ink-gray-6">{{ counts[page.key] }}</span>
          </template>
        </SidebarItem>
      </nav>
    </template>

    <div class="cp-col flex min-h-0 min-w-0 flex-1 flex-col">
      <!-- 48px top bar lines up with the sidebar header -->
      <header class="flex h-12 shrink-0 items-center gap-2 border-b border-outline-gray-1 bg-surface-base px-3 sm:px-5">
        <h1 class="sr-only">{{ ws?.plan.title || planName }}</h1>
        <!-- the crumb clips first, so the actions never sit on top of it -->
        <!-- phones: the app bar above already names the plan, so only the page is named here -->
        <span class="min-w-0 truncate text-base font-medium text-ink-gray-9 sm:hidden">{{ currentPage?.label }}</span>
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

      <main class="cp-main flex min-h-0 flex-1 flex-col overflow-hidden"><slot /></main>
    </div>
  </PlannerShell>
</template>

<script setup>
import { tabletRail } from '../../shell/appearance'
import { computed, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Breadcrumbs, SidebarItem, useTheme } from 'frappe-ui'
import PlannerShell from '../../shell/PlannerShell.vue'
import AssignButton from './AssignButton.vue'
import SaveStatus from './SaveStatus.vue'
import VersionSwitcher from './VersionSwitcher.vue'
import { PAGES } from '../router'

const { ws, planName, goToDesk } = inject('cp')
const route = useRoute()
const router = useRouter()

const LOGO = '/assets/emc_planner/commercial/images/commercial_planner.svg'

const collapsed = tabletRail()

const counts = computed(() => ({ versions: ws.value?.versions.length || 0 }))

const currentPage = computed(() => PAGES.find((item) => item.key === route.name))
const crumbs = computed(() => {
  const page = currentPage.value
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
