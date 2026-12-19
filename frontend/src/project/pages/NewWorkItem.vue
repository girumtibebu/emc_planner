<template>
  <!-- New task: a card per task template. Picking one makes a task list of the project and opens it. -->
  <div class="h-full overflow-y-auto">
    <TemplateChooser
      title="New task"
      icon="lucide-plus"
      subtitle="Pick the kind of task. It becomes a list in Tasks, with its own columns and layout."
      :cards="cards"
      blank-title="Blank"
      blank-description="An empty task list of the default kind."
      empty-text="No task templates yet. Set them up in the Library."
      :can-write="ctx.can.write && !busy"
      @blank="create(null)"
      @pick="create"
    />
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import TemplateChooser from '../components/TemplateChooser.vue'
import { ctx, fail, loadProject } from '../store'

const route = useRoute()
const router = useRouter()
const busy = ref(false)
const iconOf = (t) => ((t.ep_icon || '').startsWith('lucide-') ? t.ep_icon : `lucide-${t.ep_icon || 'list-todo'}`)
const cards = computed(() =>
  (ctx.task_types || []).map((t) => ({ key: t.name, title: t.name, icon: iconOf(t), description: t.description || 'Tasks of this kind.' })),
)

async function create(itemType) {
  busy.value = true
  try {
    const { view } = await api.createItemList(ctx.project.name, itemType)
    await loadProject(ctx.project.name)
    router.push({ name: 'items', params: { project: route.params.project }, query: { view } })
  } catch (err) {
    fail(err)
  } finally {
    busy.value = false
  }
}
</script>
