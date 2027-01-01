<template>
  <!-- a section of the Schedule settings: the app's, which every project has, and this project's own -->
  <LoadingIndicator v-if="!types" class="size-5" />
  <section v-else class="flex flex-col gap-4">
    <h2 class="text-sm font-semibold text-ink-gray-9">Activity types</h2>
    <div v-for="group in groups" :key="group.title" class="flex flex-col gap-1">
      <h3 class="mb-1 text-sm text-ink-gray-6">{{ group.title }}</h3>
      <template v-for="t in group.types" :key="t.id">
        <div v-if="editing === t.id" class="rounded-xl border border-outline-gray-2 p-3">
          <TypeForm :type="t" :project="group.project" @saved="saved" @cancel="editing = null" />
        </div>
        <div v-else class="flex min-h-10 items-center gap-2 rounded-xl border border-outline-gray-1 px-3 py-1.5">
          <span class="flex size-7 items-center justify-center"><span class="size-4" :class="t.icon" :style="{ color: t.color }" aria-hidden="true" /></span>
          <span class="min-w-0 flex-1 truncate text-sm text-ink-gray-8">{{ t.label }}</span>
          <span class="text-xs tabular-nums text-ink-gray-6">{{ formatDuration(t.duration) }}</span>
          <span v-if="group.canEdit" class="flex w-16 justify-end">
            <Button size="sm" variant="ghost" icon="lucide-pencil" :aria-label="`Edit ${t.label}`" @click="editing = t.id" />
            <Button v-if="t.can_delete" size="sm" variant="ghost" icon="lucide-trash-2" :aria-label="`Delete ${t.label}`" @click="remove(t)" />
          </span>
        </div>
      </template>
      <p v-if="!group.types.length" class="text-sm text-ink-gray-6">No types yet</p>
      <div v-if="editing === group.title" class="rounded-xl border border-outline-gray-2 p-3">
        <TypeForm :project="group.project" @saved="saved" @cancel="editing = null" />
      </div>
      <div v-else-if="group.canEdit" class="mt-2"><Button label="Add type" icon-left="lucide-plus" @click="editing = group.title" /></div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Button, LoadingIndicator } from 'frappe-ui'
import { access } from '../../shell/access'
import { api } from '../api'
import { confirmAction } from '../confirm'
import { ctx, fail } from '../store'
import TypeForm from '../schedule/TypeForm.vue'
import { formatDuration, setTypes } from '../schedule/state'

const project = useRoute().params.project
const types = ref(null)
const editing = ref(null) // the id of the type being edited, or the title of the group that gets a new one

const groups = computed(() => [
  { title: 'All projects', types: types.value.filter((type) => !type.custom), canEdit: access.manager },
  ...(project ? [{ title: 'This project', project, types: types.value.filter((type) => type.custom), canEdit: ctx.can.write }] : []),
])

// an open schedule behind the settings follows too
async function load(renamed) {
  try {
    types.value = await api.activityTypes(project)
    setTypes(types.value, renamed)
  } catch (err) {
    fail(err)
  }
}
onMounted(() => load())

function saved(list, renamed) {
  editing.value = null
  load(renamed)
}

async function remove(type) {
  const message = `${type.custom ? 'This project loses' : 'All projects lose'} it. This cannot be undone.`
  if (!(await confirmAction({ title: `Delete ${type.label}?`, message, action: 'Delete', danger: true }))) return
  try {
    await api.deleteActivityType(type.id)
    load()
  } catch (err) {
    fail(err)
  }
}
</script>
