<template>
  <div class="flex min-h-0 flex-1 flex-col overflow-auto">
    <TemplateChooser
      title="New page"
      icon="lucide-file-plus"
      :default-color="PAGE_INK"
      :cards="cards"
      blank-title="Blank page"
      blank-description="Notes, a run sheet or a call sheet from scratch."
      :can-write="ctx.can.write"
      :can-delete="false"
      @blank="create(null)"
      @pick="create"
    />
  </div>
</template>

<script setup>
import { PAGE_INK } from '../icons'
// New page: the page templates to start from, or a blank page (as New datasheet does for datasheets).
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import TemplateChooser from '../components/TemplateChooser.vue'
import { api, tagList } from '../api'
import { ctx, fail, loadProject } from '../store'

const route = useRoute()
const router = useRouter()
const cards = ref([])

onMounted(async () => {
  try {
    const templates = await api.pageTemplates()
    cards.value = templates.map((t) => ({
      key: t.name,
      title: t.template_name,
      icon: t.icon || (t.kind === 'debrief' ? 'lucide-clipboard-check' : 'lucide-notebook-pen'),
      description: t.description,
      category: t.page_category,
      tags: tagList(t.tags),
    }))
  } catch (err) {
    fail(err)
  }
})

async function create(template) {
  try {
    const project = route.params.project
    const doc = await api.createPage({ project, template, parent_page: null })
    await loadProject(project)
    router.push({ name: 'pages', params: { project, page: doc.name } })
  } catch (err) {
    fail(err)
  }
}
</script>
