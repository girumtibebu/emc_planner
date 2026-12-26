<template>
  <!-- Saved boards to start a project from, as cards; Blank first. A saved one can be deleted, asked on the card itself. -->
  <div v-if="tags.length" class="mb-2 flex flex-wrap items-center gap-1.5" role="group" aria-label="Tags">
    <span class="lucide-tag size-4 text-ink-gray-5" />
    <button
      v-for="g in tags"
      :key="g"
      class="h-6 rounded-full border px-2.5 text-xs transition"
      :class="tag === g ? 'border-outline-gray-8 bg-surface-gray-9 text-ink-base' : 'border-outline-gray-2 text-ink-gray-7 hover:bg-surface-gray-2'"
      :aria-pressed="tag === g"
      @click="tag = tag === g ? '' : g"
    >{{ g }}</button>
  </div>
  <div class="grid gap-3 sm:grid-cols-3">
    <div v-for="t in shown" :key="t.name" class="group relative min-w-0">
      <div v-if="confirming === t.name" class="card card-on justify-between">
        <span class="text-xs text-ink-gray-8">Delete <b>{{ t.template_name }}</b>? Projects made from it keep their content.</span>
        <span class="flex gap-1.5">
          <Button size="sm" theme="red" variant="solid" label="Delete" :loading="deleting" @click="remove(t.name)" />
          <Button size="sm" label="Cancel" @click="confirming = null" />
        </span>
      </div>
      <button v-else class="card w-full" :class="modelValue === t.name && 'card-on'" @click="emit('update:modelValue', t.name)">
        <span class="flex size-8 items-center justify-center rounded-lg" :class="t.name ? 'bg-surface-blue-2 text-ink-blue-6' : 'bg-surface-gray-2 text-ink-gray-6'">
          <span :class="t.name ? 'lucide-layout-template' : 'lucide-plus'" class="size-4" />
        </span>
        <span class="mt-2 w-full min-w-0 truncate pr-5 font-medium text-ink-gray-9" :title="t.template_name">{{ t.template_name }}</span>
        <span class="line-clamp-2 w-full text-xs text-ink-gray-6">{{ t.description || (t.name ? 'Saved board' : 'Start empty and add parts from the sidebar.') }}</span>
        <span v-if="tagList(t.tags).length" class="mt-auto flex flex-wrap gap-1 pt-1">
          <span v-for="g in tagList(t.tags)" :key="g" class="rounded bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-6">#{{ g }}</span>
        </span>
      </button>
      <button
        v-if="canDelete && t.name && confirming !== t.name"
        class="absolute right-1.5 top-1.5 rounded p-1 text-ink-gray-5 opacity-0 hover:bg-surface-gray-3 hover:text-ink-red-4 focus:opacity-100 group-hover:opacity-100"
        :aria-label="`Delete template ${t.template_name}`"
        title="Delete template"
        @click="confirming = t.name"
      >
        <span class="lucide-trash-2 block size-3.5" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Button } from 'frappe-ui'
import { api, tagList } from '../api'
import { fail } from '../store'

const props = defineProps({ modelValue: { type: String, default: '' }, templates: { type: Array, default: () => [] }, canDelete: Boolean })
const emit = defineEmits(['update:modelValue', 'deleted'])
const cards = computed(() => [{ name: '', template_name: 'Blank' }, ...props.templates])
const tag = ref('')
const tags = computed(() => [...new Set(props.templates.flatMap((t) => tagList(t.tags)))].sort((a, b) => a.localeCompare(b)))
// Blank stays; a tag shows only the templates that have it
const shown = computed(() => (tag.value ? cards.value.filter((t) => !t.name || tagList(t.tags).includes(tag.value)) : cards.value))
const confirming = ref(null)
const deleting = ref(false)

async function remove(name) {
  deleting.value = true
  try {
    await api.deleteTemplate(name)
    if (props.modelValue === name) emit('update:modelValue', '')
    emit('deleted', name)
    confirming.value = null
  } catch (err) {
    fail(err)
  } finally {
    deleting.value = false
  }
}
</script>

<style scoped>
.card {
  @apply flex min-h-[7rem] min-w-0 flex-col items-start gap-1 overflow-hidden rounded-xl border border-outline-gray-2 bg-surface-base p-3 text-left text-sm shadow-sm transition duration-150 hover:-translate-y-0.5 hover:border-outline-gray-3 hover:shadow-md;
}
.card-on {
  @apply border-outline-gray-8 ring-1 ring-outline-gray-8;
}
</style>
