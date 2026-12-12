<template>
  <!-- One gallery for every "new" or template picker: a title, search and category pills, then cards -->
  <div class="mx-auto flex w-full max-w-5xl flex-col gap-5" :class="title ? 'px-6 py-8' : ''">
    <header v-if="title || searchable" class="flex flex-wrap items-end justify-between gap-3">
      <div v-if="title" class="min-w-0">
        <h1 class="flex items-center gap-2 text-xl font-semibold text-ink-gray-9">
          <ItemIcon :icon="icon" class="size-5 text-ink-gray-6" />{{ title }}
        </h1>
        <p v-if="subtitle" class="mt-1.5 text-base text-ink-gray-6">{{ subtitle }}</p>
      </div>
      <TextInput v-if="searchable" v-model="query" type="search" placeholder="Search templates" aria-label="Search templates" class="w-full sm:w-60">
        <template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
      </TextInput>
    </header>

    <div v-if="categories.length > 1" class="flex flex-wrap gap-1.5" role="group" aria-label="Category">
      <button
        v-for="c in ['', ...categories]"
        :key="c"
        class="h-7 rounded-full px-3 text-sm transition"
        :class="category === c ? 'bg-surface-gray-7 text-ink-white' : 'bg-surface-gray-2 text-ink-gray-7 hover:bg-surface-gray-3'"
        :aria-pressed="category === c"
        @click="category = c"
      >{{ c || 'All' }}</button>
    </div>

    <div v-if="tags.length" class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Tags">
      <span class="lucide-tag size-4 text-ink-gray-5" />
      <button
        v-for="t in tags"
        :key="t"
        class="h-6 rounded-full border px-2.5 text-xs transition"
        :class="tag === t ? 'border-outline-gray-8 bg-surface-gray-7 text-ink-white' : 'border-outline-gray-2 text-ink-gray-7 hover:bg-surface-gray-2'"
        :aria-pressed="tag === t"
        @click="tag = tag === t ? '' : t"
      >{{ t }}</button>
    </div>

    <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <button v-if="showBlank && !query && !category && !tag" type="button" class="card border-dashed" :disabled="!canWrite" @click="emit('blank')">
        <span class="tile bg-surface-gray-2 text-ink-gray-6"><span class="lucide-plus size-5" /></span>
        <span class="mt-4 truncate text-base font-medium text-ink-gray-9">{{ blankTitle }}</span>
        <span class="mt-1 line-clamp-2 min-h-10 text-sm leading-5 text-ink-gray-6">{{ blankDescription }}</span>
      </button>
      <div
        v-for="c in visible"
        :key="c.key"
        class="card group"
        :class="!canWrite && 'pointer-events-none opacity-60'"
        role="button"
        :tabindex="canWrite ? 0 : -1"
        :aria-label="c.title"
        @click="emit('pick', c.key)"
        @keydown.enter.prevent="emit('pick', c.key)"
      >
        <span class="flex w-full items-start justify-between">
          <span class="tile" :class="tint(c).bg"><ItemIcon :icon="c.icon || 'lucide-file-text'" :fallback-color="tint(c).ink" class="size-5" /></span>
          <Button
            v-if="canDelete && c.removable"
            class="pointer-events-auto opacity-0 focus:opacity-100 group-hover:opacity-100"
            size="sm"
            variant="ghost"
            icon="lucide-trash-2"
            :aria-label="`Delete template ${c.title}`"
            title="Delete template"
            @click.stop="emit('remove', c.key)"
          />
        </span>
        <span class="mt-4 w-full truncate text-base font-medium text-ink-gray-9" :title="c.title">{{ c.title }}</span>
        <span class="mt-1 line-clamp-2 min-h-10 text-sm leading-5 text-ink-gray-6">{{ c.description || 'No description yet.' }}</span>
        <span v-if="c.category || c.tags?.length" class="mt-3 flex flex-wrap gap-1">
          <span v-if="c.category" class="rounded bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-6">{{ c.category }}</span>
          <button
            v-for="t in c.tags || []"
            :key="t"
            class="pointer-events-auto rounded px-1.5 py-0.5 text-xs"
            :class="tag === t ? 'bg-surface-gray-7 text-ink-white' : 'bg-surface-gray-2 text-ink-gray-6 hover:bg-surface-gray-3'"
            :title="`Show templates tagged ${t}`"
            @click.stop="tag = tag === t ? '' : t"
          >#{{ t }}</button>
        </span>
      </div>
    </div>
    <p v-if="!visible.length && (cards.length || emptyText)" class="py-6 text-center text-sm text-ink-gray-6">{{ cards.length ? 'No templates match.' : emptyText }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Button, TextInput } from 'frappe-ui'
import ItemIcon from './ItemIcon.vue'

const props = defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  icon: { type: String, default: 'lucide-file-plus' },
  cards: { type: Array, default: () => [] }, // { key, title, icon, description, category, tags, removable }
  blankTitle: { type: String, default: 'Blank' },
  blankDescription: { type: String, default: '' },
  emptyText: { type: String, default: '' }, // shown when there are no cards at all
  canWrite: Boolean,
  canDelete: Boolean,
  showBlank: { type: Boolean, default: true },
})
const emit = defineEmits(['blank', 'pick', 'remove'])

const query = ref('')
const category = ref('')
const tag = ref('')
const searchable = computed(() => props.cards.length > 6)
const categories = computed(() => [...new Set(props.cards.map((c) => c.category).filter(Boolean))])
const tags = computed(() => [...new Set(props.cards.flatMap((c) => c.tags || []))].sort((a, b) => a.localeCompare(b)))
const visible = computed(() => {
  const q = query.value.trim().toLowerCase()
  return props.cards.filter(
    (c) =>
      (!category.value || c.category === category.value) &&
      (!tag.value || (c.tags || []).includes(tag.value)) &&
      (!q || [c.title, c.description, c.category, ...(c.tags || [])].some((v) => String(v || '').toLowerCase().includes(q))),
  )
})

// a soft colour per category (or per title), so the gallery is not all grey
const TINTS = [
  { bg: 'bg-surface-blue-2', ink: 'text-ink-blue-6' },
  { bg: 'bg-surface-green-2', ink: 'text-ink-green-6' },
  { bg: 'bg-surface-amber-2', ink: 'text-ink-amber-6' },
  { bg: 'bg-surface-violet-2', ink: 'text-ink-violet-7' },
]
function tint(c) {
  const s = String(c.category || c.title || '')
  let h = 0
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return TINTS[h % TINTS.length]
}
</script>

<style scoped>
.card {
  @apply flex min-w-0 cursor-pointer flex-col items-start rounded-xl border border-outline-gray-2 bg-surface-base p-4 text-left shadow-sm outline-none transition duration-150 hover:-translate-y-0.5 hover:border-outline-gray-3 hover:shadow-md focus-visible:ring-2 focus-visible:ring-outline-gray-4 disabled:pointer-events-none disabled:opacity-60;
}
.tile {
  @apply flex size-10 shrink-0 items-center justify-center rounded-lg;
}
</style>
