<template>
  <!-- A template's tags: chips to remove, a field to add one, and the tags other templates use as one-click suggestions -->
  <div class="flex flex-col gap-2">
    <div class="text-sm text-ink-gray-7">Tags</div>
    <div v-if="modelValue.length" class="flex flex-wrap gap-1.5">
      <span v-for="t in modelValue" :key="t" class="inline-flex h-6 items-center gap-1 rounded-full border border-outline-gray-2 bg-surface-base pe-1 ps-2 text-xs text-ink-gray-8">
        {{ t }}
        <button type="button" class="rounded-full p-0.5 text-ink-gray-6 hover:bg-surface-gray-3 hover:text-ink-gray-8" :aria-label="`Remove tag ${t}`" @click="set(modelValue.filter((x) => x !== t))">
          <span class="lucide-x block size-3" />
        </button>
      </span>
    </div>
    <TextInput v-model="draft" size="sm" placeholder="Add a tag, then Enter" aria-label="Add a tag" @keydown.enter.prevent="add(draft)" />
    <div v-if="suggestions.length" class="flex flex-wrap gap-1.5">
      <button
        v-for="t in suggestions"
        :key="t"
        type="button"
        class="rounded-full border border-dashed border-outline-gray-3 px-2 py-0.5 text-xs text-ink-gray-6 hover:bg-surface-gray-2"
        @click="add(t)"
      >+ {{ t }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { TextInput } from 'frappe-ui'
import { api } from '../api'

const props = defineProps({ modelValue: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue'])
const draft = ref('')
const known = ref([])
const suggestions = computed(() => known.value.filter((t) => !props.modelValue.includes(t)))

onMounted(async () => {
  try {
    known.value = await api.templateTags()
  } catch {
    known.value = [] // suggestions only
  }
})

const set = (tags) => emit('update:modelValue', tags)
function add(tag) {
  const t = (tag || '').trim()
  if (t && !props.modelValue.includes(t)) set([...props.modelValue, t])
  draft.value = ''
}
</script>
