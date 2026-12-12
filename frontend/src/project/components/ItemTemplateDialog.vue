<template>
  <!-- New → From template: make a saved work item and its sub-items in this project, in the view on screen -->
  <Dialog :model-value="modelValue" :options="{ title: 'New from template', size: '3xl' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div v-if="templates === null" class="flex justify-center py-10"><LoadingIndicator class="size-5" /></div>
      <div v-else-if="!templates.length" class="flex flex-col items-center gap-2 px-6 py-10 text-center">
        <span class="lucide-layout-template size-8 text-ink-gray-5" />
        <p class="text-sm font-medium text-ink-gray-8">No work item templates yet</p>
        <p class="max-w-sm text-sm text-ink-gray-6">Save a view and its work items from the view menu (the bookmark), or one work item and its sub-items from the item's menu.</p>
      </div>
      <TemplateChooser v-else :cards="cards" :show-blank="false" :can-write="!busy" tag-kind="item" :can-tag="ctx.can.manage" @pick="apply" />
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Dialog, LoadingIndicator, toast } from 'frappe-ui'
import { api } from '../api'
import { ctx, fail } from '../store'
import TemplateChooser from './TemplateChooser.vue'

const props = defineProps({ modelValue: Boolean, defaults: { type: Object, default: () => ({}) } })
const emit = defineEmits(['update:modelValue', 'created'])

const templates = ref(null)
const busy = ref(false)
const cards = computed(() =>
  (templates.value || []).map((t) => ({
    key: t.name,
    title: t.name,
    icon: t.view ? 'lucide-layout-dashboard' : 'lucide-layout-template',
    description: [t.view && `${t.view} view`, `${t.count} work item${t.count === 1 ? '' : 's'}`, t.description].filter(Boolean).join(' · '),
    tags: t.tags,
  })),
)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    templates.value = null
    try {
      templates.value = await api.itemTemplates()
    } catch (err) {
      templates.value = []
      fail(err)
    }
  },
)

async function apply(name) {
  if (busy.value) return
  busy.value = true
  try {
    const { items, view } = await api.applyItemTemplate(ctx.project.name, name, props.defaults)
    toast.success(`${items.length} work item${items.length === 1 ? '' : 's'}${view ? ' and a view' : ''} added from ${name}`)
    emit('created', { items, view })
    emit('update:modelValue', false)
  } catch (err) {
    fail(err)
  } finally {
    busy.value = false
  }
}
</script>
