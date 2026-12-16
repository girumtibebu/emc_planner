<template>
  <div class="mx-auto max-w-3xl space-y-8 p-6">
    <h1 class="text-lg font-semibold text-ink-gray-9">My workspace</h1>

    <!-- tasks: what is assigned to you, or filed under your departments, across the jobs you can open -->
    <section>
      <h2 class="mb-2 text-sm font-medium text-ink-gray-7">My tasks</h2>
      <p v-if="loading" class="text-sm text-ink-gray-5">Loading your tasks…</p>
      <p v-else-if="error" class="text-sm text-ink-red-3">{{ error }}</p>
      <p v-else-if="!groups.length" class="text-sm text-ink-gray-5">Nothing is assigned to you or your department yet.</p>
      <div v-for="group in groups" :key="group.project" class="mb-6">
        <h3 class="mb-2 text-sm text-ink-gray-6">{{ group.project_name }}</h3>
        <ul class="divide-y divide-outline-gray-1 rounded border border-outline-gray-1">
          <li v-for="task in group.tasks" :key="task.name">
            <router-link
              :to="{ path: `/project-planner/${task.project}/items`, query: { item: task.name } }"
              class="flex items-center justify-between gap-3 px-3 py-2 text-sm hover:bg-surface-gray-2"
            >
              <span class="text-ink-gray-9">{{ task.subject }}</span>
              <span class="shrink-0 text-ink-gray-5">{{ [task.department, task.ep_state || task.status].filter(Boolean).join(' · ') }}</span>
            </router-link>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { call } from 'frappe-ui'

const rows = ref([])
const loading = ref(true)
const error = ref('')

// the tasks grouped by job, in the order the server sends them
const groups = computed(() => {
  const byProject = new Map()
  for (const task of rows.value) {
    if (!byProject.has(task.project)) byProject.set(task.project, { project: task.project, project_name: task.project_name, tasks: [] })
    byProject.get(task.project).tasks.push(task)
  }
  return [...byProject.values()]
})

onMounted(async () => {
  try {
    rows.value = await call('emc_planner.planner.my_tasks.my_tasks')
  } catch (err) {
    error.value = err?.messages?.[0] || err?.message || 'Could not load your tasks.'
  } finally {
    loading.value = false
  }
})
</script>
