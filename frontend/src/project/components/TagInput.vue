<template>
  <!-- A template's tags: every tag in use as a toggle (pick as many as fit), and a field for a new one -->
  <div class="flex flex-col gap-2">
    <div class="flex items-baseline justify-between text-sm text-ink-gray-7">
      Tags
      <span v-if="modelValue.length" class="text-xs text-ink-gray-5">{{ modelValue.length }} picked</span>
    </div>
    <div v-if="options.length" class="flex flex-wrap gap-1.5" role="group" aria-label="Tags">
      <button
        v-for="t in options"
        :key="t"
        type="button"
        class="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
        :aria-pressed="picked(t)"
        @click="toggle(t)"
      >
        <Badge size="lg" :variant="picked(t) ? 'solid' : 'outline'" :label="t" class="cursor-pointer">
          <template #prefix><span :class="picked(t) ? 'lucide-check' : 'lucide-plus'" class="size-3" /></template>
        </Badge>
      </button>
    </div>
    <TextInput v-model="draft" size="sm" placeholder="New tag, then Enter" aria-label="New tag" @keydown.enter.prevent="add(draft)" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Badge, TextInput } from 'frappe-ui'
import { api } from '../api'

const props = defineProps({ modelValue: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue'])
const draft = ref('')
const known = ref([])
// the tags in use and this template's own, in a steady order
const options = computed(() => [...new Set([...known.value, ...props.modelValue])].sort((a, b) => a.localeCompare(b)))
const picked = (t) => props.modelValue.includes(t)

onMounted(async () => {
  try {
    known.value = await api.templateTags()
  } catch {
    known.value = [] // only the options
  }
})

const set = (tags) => emit('update:modelValue', tags)
const toggle = (t) => set(picked(t) ? props.modelValue.filter((x) => x !== t) : [...props.modelValue, t])
function add(tag) {
  const t = (tag || '').trim()
  if (t && !picked(t)) set([...props.modelValue, t])
  draft.value = ''
}
</script>
