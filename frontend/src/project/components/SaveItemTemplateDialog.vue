<template>
  <!-- Keep a work item and its sub-items as a template: New → From template makes them again in any project -->
  <Dialog :model-value="modelValue" :options="{ title: viewConfig ? 'Save view as template' : 'Save as work item template' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div class="flex flex-col gap-3">
        <TextInput v-model="name" size="sm" placeholder="Template name" aria-label="Template name" @keydown.enter="save()" />
        <TextInput v-model="description" size="sm" placeholder="Description, shown on the card" aria-label="Description" />
        <TagInput v-model="tags" />
        <p v-if="viewConfig" class="text-sm text-ink-gray-6">
          Saves the view (layout, filters, grouping and fields) and the {{ subCount }} work item{{ subCount === 1 ? '' : 's' }} it shows, with their sub-items:
          titles, types, priorities, categories and properties. Dates, people and comments are not saved. Using the template adds the view and its items to a project.
        </p>
        <p v-else class="text-sm text-ink-gray-6">
          Saves this work item<template v-if="subCount"> and its {{ subCount }} sub-item{{ subCount === 1 ? '' : 's' }}</template>:
          titles, types, priorities, categories and properties. Dates, people and comments are not saved.
        </p>
        <p v-if="exists" class="text-sm text-ink-amber-7">A template called {{ name.trim() }} already exists. Saving replaces it.</p>
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button label="Cancel" @click="emit('update:modelValue', false)" />
        <Button variant="solid" :label="exists ? 'Replace template' : 'Save template'" :disabled="!name.trim()" :loading="busy" @click="save()" />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Dialog, TextInput, toast } from 'frappe-ui'
import { api } from '../api'
import TagInput from './TagInput.vue'
import { fail } from '../store'

const props = defineProps({
  modelValue: Boolean,
  item: { type: Object, default: null },
  subCount: { type: Number, default: 0 }, // a view: the work items it shows
  viewConfig: { type: Object, default: null }, // saving a view: its setup, title included
  project: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const name = ref('')
const description = ref('')
const tags = ref([])
const saved = ref([]) // the templates there are, to warn before replacing one and keep its tags
const names = computed(() => saved.value.map((t) => t.name))
const busy = ref(false)
const exists = computed(() => names.value.includes(name.value.trim()))

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    name.value = props.viewConfig?.title || props.item?.subject || ''
    description.value = ''
    tags.value = []
    try {
      saved.value = await api.itemTemplates()
    } catch {
      saved.value = []
    }
  },
)

// replacing a template keeps its tags unless they are changed here
watch(exists, (yes) => {
  if (yes && !tags.value.length) tags.value = [...(saved.value.find((t) => t.name === name.value.trim())?.tags || [])]
})

async function save() {
  if (!name.value.trim() || !(props.item || props.viewConfig) || busy.value) return
  busy.value = true
  try {
    if (props.viewConfig) await api.saveViewTemplate(props.project, props.viewConfig, name.value.trim(), description.value.trim(), exists.value, tags.value)
    else await api.saveItemTemplate(props.item.name, name.value.trim(), description.value.trim(), exists.value, tags.value)
    toast.success('Work item template saved')
    emit('update:modelValue', false)
  } catch (err) {
    fail(err)
  } finally {
    busy.value = false
  }
}
</script>
