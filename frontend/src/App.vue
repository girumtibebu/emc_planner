<template>
  <!-- Commercial plans get their own shell; project pages get the project shell; the rest (dashboard, library) get no shell -->
  <CommercialRoot v-if="isCommercial" :key="route.params.plan" />
  <ProjectShell v-else-if="projectName">
    <RouterView />
  </ProjectShell>
  <PlannerShell v-else module="home">
    <RouterView />
  </PlannerShell>
  <ToastProvider />
</template>

<script setup>
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ToastProvider } from 'frappe-ui'
import CommercialRoot from './commercial/CommercialRoot.vue'
import ProjectShell from './project/components/ProjectShell.vue'
import PlannerShell from './shell/PlannerShell.vue'
import { ctx, loadProject } from './project/store'

const route = useRoute()
const isCommercial = computed(() => route.path.startsWith('/commercial-planning'))
const projectName = computed(() => (isCommercial.value ? null : route.params.project))

watch(
  projectName,
  (name) => {
    if (name && ctx.project?.name !== name) loadProject(name)
  },
  { immediate: true },
)
</script>
