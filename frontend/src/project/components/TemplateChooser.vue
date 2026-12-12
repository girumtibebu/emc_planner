<template>
  <!-- One gallery for every "new" or template picker: a title with the tag filter and Blank beside it, category pills, then compact cards grouped by category -->
  <div class="mx-auto flex w-full max-w-5xl flex-col gap-5" :class="title ? 'px-6 py-8' : ''">
    <header v-if="title || tags.length || showBlank" class="flex flex-wrap items-center justify-between gap-3">
      <div v-if="title" class="min-w-0">
        <h1 class="flex items-center gap-2 text-xl font-semibold text-ink-gray-9">
          <ItemIcon :icon="icon" class="size-5 text-ink-gray-6" />{{ title }}
        </h1>
        <p v-if="subtitle" class="mt-1.5 text-base text-ink-gray-6">{{ subtitle }}</p>
      </div>
      <div class="ml-auto flex items-center gap-2">
        <Popover v-if="tags.length" align="end">
          <template #trigger>
            <Button icon-left="lucide-tag" :variant="tagFilter.length ? 'subtle' : 'ghost'" :label="tagFilter.length ? 'Tags' : 'Filter by tag'">
              <template v-if="tagFilter.length" #suffix><Badge variant="solid" size="sm" :label="tagFilter.length" /></template>
            </Button>
          </template>
          <template #default>
            <div class="flex w-60 flex-col gap-1 p-2 text-sm">
              <div class="flex items-center justify-between px-1 pb-1">
                <span class="text-ink-gray-6">Show templates with</span>
                <TabButtons v-model="matchAll" :buttons="[{ label: 'Any', value: false }, { label: 'All', value: true }]" />
              </div>
              <label v-for="t in tags" :key="t" class="flex h-7 cursor-pointer items-center gap-2 rounded px-1 hover:bg-surface-gray-2">
                <Checkbox :model-value="tagFilter.includes(t)" @update:model-value="toggleFilter(t)" />
                <span class="min-w-0 flex-1 truncate text-ink-gray-8">{{ t }}</span>
                <span class="text-xs text-ink-gray-5">{{ countOf(t) }}</span>
              </label>
              <Button v-if="tagFilter.length" size="sm" variant="ghost" class="mt-1" label="Clear tags" @click="tagFilter = []" />
            </div>
          </template>
        </Popover>
        <Button v-if="showBlank" icon-left="lucide-plus" :label="blankTitle" :title="blankDescription" :disabled="!canWrite" @click="emit('blank')" />
      </div>
    </header>

    <div v-if="categories.length > 1" class="flex flex-wrap items-center gap-1.5">
      <template v-if="categories.length > 1">
        <button
          v-for="c in ['', ...categories]"
          :key="c"
          class="h-7 rounded-full px-3 text-sm transition"
          :class="category === c ? 'bg-surface-gray-7 text-ink-white' : 'bg-surface-gray-2 text-ink-gray-7 hover:bg-surface-gray-3'"
          :aria-pressed="category === c"
          @click="category = c"
        >{{ c || 'All' }}</button>
      </template>
    </div>

    <section v-for="g in groups" :key="g.name" class="flex flex-col gap-2">
      <h2 v-if="g.name" class="flex items-baseline gap-2 text-sm font-medium text-ink-gray-7">{{ g.name }}<span class="text-ink-gray-5">{{ g.cards.length }}</span></h2>
      <div class="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        <div
          v-for="c in g.cards"
          :key="c.key"
          class="card group"
          :class="!canWrite && 'pointer-events-none opacity-60'"
          role="button"
          :tabindex="canWrite ? 0 : -1"
          :aria-label="c.title"
          @click="emit('pick', c.key)"
          @keydown.enter.prevent="emit('pick', c.key)"
        >
          <span class="tile" :class="tint(c).bg"><ItemIcon :icon="c.icon || 'lucide-file-text'" :fallback-color="tint(c).ink" class="size-[18px]" /></span>
          <span class="flex min-w-0 flex-1 flex-col self-stretch">
            <span class="flex min-w-0 items-center gap-1">
              <span class="min-w-0 flex-1 truncate text-base font-medium text-ink-gray-9" :title="c.title">{{ c.title }}</span>
              <Button
                v-if="canDelete && c.removable"
                class="pointer-events-auto -my-1 opacity-0 focus:opacity-100 group-hover:opacity-100"
                size="sm"
                variant="ghost"
                icon="lucide-trash-2"
                :aria-label="`Delete template ${c.title}`"
                title="Delete template"
                @click.stop="emit('remove', c.key)"
              />
            </span>
            <span v-if="c.description" class="mt-0.5 line-clamp-2 text-sm leading-5 text-ink-gray-6">{{ c.description }}</span>
            <!-- tags at the bottom; a manager adds or removes them here -->
            <span v-if="tagsOf(c).length || canTag" class="mt-auto flex flex-wrap items-center gap-1 pt-2">
              <button
                v-for="t in tagsOf(c)"
                :key="t"
                class="pointer-events-auto rounded-full outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
                :title="tagFilter.includes(t) ? `Stop filtering by ${t}` : `Also filter by ${t}`"
                :aria-pressed="tagFilter.includes(t)"
                @click.stop="toggleFilter(t)"
              >
                <Badge :theme="tagFilter.includes(t) ? 'blue' : 'gray'" :label="t" class="hover:brightness-95" />
              </button>
              <Popover v-if="canTag" align="start" @click.stop>
                <template #trigger>
                  <button
                    class="pointer-events-auto rounded-full outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
                    :class="!tagsOf(c).length && 'opacity-0 focus:opacity-100 group-hover:opacity-100'"
                    :aria-label="`Tags of ${c.title}`"
                    @click.stop="draftTags = [...tagsOf(c)]"
                  >
                    <Badge variant="outline" class="border-dashed text-ink-gray-5 hover:text-ink-gray-7">
                      <template #prefix><span class="lucide-plus size-2.5" /></template>{{ tagsOf(c).length ? 'Edit' : 'Tag' }}
                    </Badge>
                  </button>
                </template>
                <template #default="{ close }">
                  <div class="flex w-64 flex-col gap-3 p-3" @click.stop @keydown.stop>
                    <TagInput v-model="draftTags" />
                    <div class="flex justify-end gap-2">
                      <Button size="sm" label="Cancel" @click="close()" />
                      <Button size="sm" variant="solid" label="Save tags" :loading="savingTags" @click="saveTags(c, close)" />
                    </div>
                  </div>
                </template>
              </Popover>
            </span>
          </span>
        </div>
      </div>
    </section>
    <p v-if="!visible.length && (cards.length || emptyText)" class="py-6 text-center text-sm text-ink-gray-6">{{ cards.length ? 'No templates match.' : emptyText }}</p>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { Badge, Button, Checkbox, Popover, TabButtons } from 'frappe-ui'
import { api } from '../api'
import { fail } from '../store'
import TagInput from './TagInput.vue'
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
  tagKind: { type: String, default: '' }, // page, item, list or project: lets managers tag a card in place
  canTag: Boolean,
})
const emit = defineEmits(['blank', 'pick', 'remove'])

const category = ref('')
const tagFilter = ref([]) // tags picked to filter by
const matchAll = ref(false) // a template needs every picked tag, or any one
const categories = computed(() => [...new Set(props.cards.map((c) => c.category).filter(Boolean))])
// tags saved from a card here show at once, before the page's list is loaded again
const saved = reactive({})
const tagsOf = (c) => saved[c.key] ?? c.tags ?? []
const tags = computed(() => [...new Set(props.cards.flatMap(tagsOf))].sort((a, b) => a.localeCompare(b)))
const visible = computed(() =>
  props.cards.filter((c) => (!category.value || c.category === category.value) && (!tagFilter.value.length || (matchAll.value ? tagFilter.value.every((t) => tagsOf(c).includes(t)) : tagFilter.value.some((t) => tagsOf(c).includes(t))))),
)
const toggleFilter = (t) => (tagFilter.value = tagFilter.value.includes(t) ? tagFilter.value.filter((x) => x !== t) : [...tagFilter.value, t])
const countOf = (t) => props.cards.filter((c) => tagsOf(c).includes(t)).length

// tagging a card in place: the tags are saved on the template and shown on the card at once
const draftTags = ref([])
const savingTags = ref(false)
async function saveTags(card, close) {
  savingTags.value = true
  try {
    saved[card.key] = await api.setTemplateTags(props.tagKind, card.key, draftTags.value)
    close()
  } catch (err) {
    fail(err)
  } finally {
    savingTags.value = false
  }
}
// one section per category (when there are several and none is picked); templates with none come last, under "Other"
const groups = computed(() => {
  if (categories.value.length < 2 || category.value) return visible.value.length ? [{ name: '', cards: visible.value }] : []
  const order = [...categories.value, '']
  return order
    .map((name) => ({ name: name || 'Other', cards: visible.value.filter((c) => (c.category || '') === name) }))
    .filter((g) => g.cards.length)
})

// a soft colour per category (or per title), so the gallery is not all grey
const TINTS = [
  { bg: 'bg-surface-blue-2', ink: 'text-ink-blue-6' },
  { bg: 'bg-surface-green-2', ink: 'text-ink-green-6' },
  { bg: 'bg-surface-amber-2', ink: 'text-ink-amber-6' },
  { bg: 'bg-surface-violet-2', ink: 'text-ink-violet-7' },
]
function tint(c) {
  const s = String((categories.value.length > 1 && c.category) || c.title || '') // one shared category would make them all one colour
  let h = 0
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return TINTS[h % TINTS.length]
}
</script>

<style scoped>
.card {
  @apply flex min-w-0 cursor-pointer items-start gap-3 rounded-lg border border-outline-gray-1 bg-surface-base p-3 text-left outline-none transition-colors hover:border-outline-gray-2 hover:bg-surface-gray-1 focus-visible:ring-2 focus-visible:ring-outline-gray-4;
}
.tile {
  @apply flex size-9 shrink-0 items-center justify-center rounded-lg;
}
</style>
