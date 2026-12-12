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
        <Dropdown v-if="tags.length" :options="tagMenu" align="end">
          <Button icon-left="lucide-tag" :variant="tag ? 'subtle' : 'ghost'" :label="tag ? `#${tag}` : 'Filter by tag'">
            <template v-if="tag" #suffix><span class="lucide-x size-3.5 text-ink-gray-5" role="button" aria-label="Clear tag filter" @click.stop="tag = ''" /></template>
          </Button>
        </Dropdown>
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
                class="pointer-events-auto rounded px-1.5 py-0.5 text-xs"
                :class="tag === t ? 'bg-surface-gray-7 text-ink-white' : 'bg-surface-gray-2 text-ink-gray-6 hover:bg-surface-gray-3'"
                :title="`Show templates tagged ${t}`"
                @click.stop="tag = tag === t ? '' : t"
              >#{{ t }}</button>
              <Popover v-if="canTag" align="start" @click.stop>
                <template #trigger>
                  <button
                    class="pointer-events-auto rounded px-1.5 py-0.5 text-xs text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-7"
                    :class="!tagsOf(c).length && 'opacity-0 focus:opacity-100 group-hover:opacity-100'"
                    :aria-label="`Tags of ${c.title}`"
                    @click.stop="draftTags = [...tagsOf(c)]"
                  >+ Tag</button>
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
import { Button, Dropdown, Popover } from 'frappe-ui'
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
const tag = ref('')
const categories = computed(() => [...new Set(props.cards.map((c) => c.category).filter(Boolean))])
// tags saved from a card here show at once, before the page's list is loaded again
const saved = reactive({})
const tagsOf = (c) => saved[c.key] ?? c.tags ?? []
const tags = computed(() => [...new Set(props.cards.flatMap(tagsOf))].sort((a, b) => a.localeCompare(b)))
const visible = computed(() =>
  props.cards.filter((c) => (!category.value || c.category === category.value) && (!tag.value || tagsOf(c).includes(tag.value))),
)
const tagMenu = computed(() => [
  { label: 'All templates', icon: tag.value ? 'lucide-circle' : 'lucide-circle-check', onClick: () => (tag.value = '') },
  ...tags.value.map((t) => ({ label: `#${t}`, icon: tag.value === t ? 'lucide-circle-check' : 'lucide-circle', onClick: () => (tag.value = t) })),
])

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
