<template>
  <!-- Keep this page as a page template: new pages start from it -->
  <Dialog :model-value="modelValue" :options="{ title: 'Save as page template' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div class="flex flex-col gap-3">
        <div class="flex items-center gap-2">
          <IconField v-model="icon" :fallback="props.page?.page_kind === 'Debrief' ? 'lucide-clipboard-check' : 'lucide-notebook-pen'" />
          <TextInput v-model="name" size="sm" class="flex-1" placeholder="Template name" @keydown.enter="save" />
        </div>
        <TextInput v-model="description" size="sm" placeholder="Description, shown on the card" />
        <Combobox v-model="category" :options="categoryOptions" placeholder="Category" />
        <TagInput v-model="tags" />
        <p class="text-sm text-ink-gray-6">The page's text becomes the template. New pages made from it start with that text.</p>
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2">
        <Button label="Cancel" @click="emit('update:modelValue', false)" />
        <Button variant="solid" label="Save template" :disabled="!name.trim()" :loading="busy" @click="save" />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { Button, Combobox, Dialog, TextInput, toast } from 'frappe-ui'
import { api } from '../api'
import TagInput from './TagInput.vue'
import IconField from './IconField.vue'
import { fail } from '../store'

const props = defineProps({ modelValue: Boolean, page: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue'])

const name = ref('')
const description = ref('')
const category = ref('')
const categoryOptions = ref([])
const tags = ref([])
const icon = ref('')
const busy = ref(false)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    name.value = props.page?.title || ''
    description.value = props.page?.description || ''
    category.value = props.page?.page_category || ''
    tags.value = []
    icon.value = props.page?.icon || ''
    try {
      const lib = await api.library()
      categoryOptions.value = [{ value: '', label: 'No category' }, ...lib.page_categories.map((c) => ({ value: c.name, label: c.name }))]
    } catch (err) {
      fail(err)
    }
  },
)

async function save() {
  if (!name.value.trim() || !props.page) return
  busy.value = true
  try {
    await api.savePageTemplate({
      name: name.value.trim(),
      kind: props.page.page_kind === 'Debrief' ? 'debrief' : 'brief',
      page_category: category.value || null,
      tags: tags.value,
      icon: icon.value,
      description: description.value.trim(),
      content: props.page.content || '',
      is_active: 1,
    })
    toast.success('Page template saved')
    emit('update:modelValue', false)
  } catch (err) {
    fail(err)
  } finally {
    busy.value = false
  }
}
</script>
