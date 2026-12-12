<template>
  <!-- Keep this project's board (categories, checklist, pages, list lines, views, sidebar order) as a new template, or as an existing one's new content -->
  <Dialog :model-value="modelValue" title="Save as template" @update:model-value="(v) => emit('update:modelValue', v)">
    <div class="flex flex-col gap-3">
      <TabButtons
        v-if="templates.length"
        v-model="mode"
        :buttons="[
          { label: 'Save as new', value: 'new' },
          { label: 'Update template', value: 'replace' },
        ]"
      />
      <div v-if="mode === 'new'" class="flex items-end gap-2">
        <IconField v-model="icon" fallback="lucide-folder-kanban" />
        <FormControl v-model="title" class="flex-1" label="Title" placeholder="e.g. Corporate launch, full production" />
      </div>
      <div v-else class="flex items-end gap-2">
        <IconField v-model="icon" fallback="lucide-folder-kanban" />
        <FormControl v-model="replace" class="flex-1" type="select" label="Template to replace" :options="templates.map((t) => ({ label: t.template_name, value: t.name }))" />
      </div>
      <FormControl v-model="description" type="textarea" label="Description" placeholder="When to use it. Shown on the template card." />
      <TagInput v-model="tags" />
      <p class="text-xs text-ink-gray-6">
        Keeps categories, work items as a checklist (no dates or people), pages, list lines (warehouse columns empty), views and the sidebar order.
        <template v-if="mode === 'replace'"><br /><b class="text-ink-gray-7">The template's old content is replaced.</b> Projects already made from it don't change.</template>
      </p>
    </div>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button label="Cancel" @click="emit('update:modelValue', false)" />
        <Button
          variant="solid"
          :label="mode === 'replace' ? 'Update template' : 'Save as new template'"
          :loading="saving"
          :disabled="mode === 'replace' ? !replace : !title.trim()"
          @click="save"
        />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { Button, Dialog, FormControl, TabButtons, toast } from 'frappe-ui'
import { api, tagList } from '../api'
import TagInput from './TagInput.vue'
import IconField from './IconField.vue'
import { ctx, fail } from '../store'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])
const mode = ref('new')
const title = ref('')
const description = ref('')
const tags = ref([])
const icon = ref('')
const replace = ref('')
const templates = ref([])
const saving = ref(false)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    title.value = description.value = ''
    tags.value = []
    icon.value = ''
    // a project made from a template updates that template by default
    replace.value = ctx.project?.template || ''
    mode.value = replace.value ? 'replace' : 'new'
    try {
      templates.value = (await api.newProjectOptions()).templates
    } catch (err) {
      fail(err)
    }
  },
)
// picking the template to replace shows its description, to keep or change
watch(replace, (name) => {
  const t = templates.value.find((x) => x.name === name)
  description.value = t?.description || ''
  tags.value = tagList(t?.tags)
  icon.value = t?.icon || ''
})

async function save() {
  saving.value = true
  try {
    const replacing = mode.value === 'replace'
    await api.saveAsTemplate(ctx.project.name, replacing ? null : title.value.trim(), description.value.trim(), replacing ? replace.value : null, tags.value, icon.value)
    emit('update:modelValue', false)
    toast.success(replacing ? 'Template replaced' : 'Template saved')
  } catch (err) {
    fail(err)
  } finally {
    saving.value = false
  }
}
</script>
