<template>
  <!-- A template's tags: frappe-ui's MultiSelect over the tags in use; typing a new name offers to add it -->
  <MultiSelect
    v-model="tags"
    v-model:query="query"
    label="Tags"
    :options="options"
    placeholder="Add tags"
    empty-text="Type to add a tag"
  >
    <template #summary="{ summary }">
      <span class="truncate">{{ modelValue.length ? modelValue.join(', ') : summary }}</span>
    </template>
  </MultiSelect>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { MultiSelect } from 'frappe-ui'
import { api } from '../api'

const props = defineProps({ modelValue: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue'])
const query = ref('')
const known = ref([])

const tags = computed({
  get: () => props.modelValue,
  set: (value) => {
    query.value = ''
    emit('update:modelValue', value)
  },
})
const typed = computed(() => query.value.trim())
// the tags in use and this template's own, plus the typed name when it is new
const options = computed(() => {
  const all = [...new Set([...known.value, ...props.modelValue])].sort((a, b) => a.localeCompare(b))
  const rows = all.map((t) => ({ label: t, value: t }))
  if (typed.value && !all.some((t) => t.toLowerCase() === typed.value.toLowerCase()))
    rows.unshift({ label: `Add "${typed.value}"`, value: typed.value, icon: 'lucide-plus' })
  return rows
})

onMounted(async () => {
  try {
    known.value = await api.templateTags()
  } catch {
    known.value = [] // only the options
  }
})
</script>
