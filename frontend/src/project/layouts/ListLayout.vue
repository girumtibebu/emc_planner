<template>
  <div class="h-full overflow-y-auto px-3 pb-6">
    <section v-for="[key, rows] in groups" :key="key" class="mt-3">
      <header class="sticky top-0 z-10 flex h-9 items-center gap-2 bg-surface-base/95 px-2 backdrop-blur">
        <button class="text-ink-gray-6 hover:text-ink-gray-7" :aria-label="collapsed.has(key) ? 'Expand group' : 'Collapse group'" :aria-expanded="!collapsed.has(key)" @click="toggle(key)">
          <span :class="collapsed.has(key) ? 'lucide-chevron-right' : 'lucide-chevron-down'" class="size-4" />
        </button>
        <GroupHeader :grouper="g" :group-by="groupBy" :k="key" :count="rows.length" />
      </header>
      <template v-if="!collapsed.has(key)">
        <div
          v-for="item in rows"
          :key="item.name"
          data-row
          class="group relative flex h-10 cursor-pointer flex-wrap items-center gap-2.5 rounded-lg pl-0.5 pr-2 hover:bg-surface-gray-1 max-md:h-auto max-md:gap-x-2 max-md:gap-y-1 max-md:py-2"
          :class="[selected.includes(item.name) && 'bg-surface-gray-2', dragging?.name === item.name && 'opacity-40']"
          @click="emit('open', item)"
          @dragover="(e) => canDrop(key, item) && (e.preventDefault(), (over = item.name))"
          @dragleave="over === item.name && (over = null)"
          @drop.prevent="drop(item)"
        >
          <!-- where the row lands -->
          <div v-if="over === item.name" class="pointer-events-none absolute inset-x-2 z-10 h-0.5 rounded bg-surface-gray-7" :class="dropBelow(item) ? '-bottom-px' : '-top-px'" />
          <span
            :draggable="ctx.can.write"
            class="flex h-6 w-3.5 shrink-0 items-center justify-center rounded text-ink-gray-5 max-md:hidden"
            :class="ctx.can.write ? 'cursor-grab opacity-0 hover:bg-surface-gray-3 hover:text-ink-gray-7 active:cursor-grabbing group-hover:opacity-100' : 'invisible'"
            title="Drag to reorder; sub-items move with their parent"
            @click.stop
            @dragstart="(e) => startDrag(key, item, e)"
            @dragend="dragging = over = null"
          ><span class="lucide-grip-vertical size-3.5" /></span>
          <Checkbox
            v-if="ctx.can.write"
            class="opacity-0 group-hover:opacity-100 max-md:opacity-100"
            :class="selected.includes(item.name) && 'opacity-100'"
            :model-value="selected.includes(item.name)"
            :aria-label="`Select ${item.subject}`"
            @click.stop
            @update:model-value="(v) => emit('select', item.name, v)"
          />
          <span v-if="show('id')" class="shrink-0 whitespace-nowrap text-xs tabular-nums text-ink-gray-6" :style="{ width: idWidth }">{{ itemId(ctx.project, item) }}</span>
          <span v-if="depth.get(item.name)" class="shrink-0" :style="{ width: `${(depth.get(item.name) - 1) * 18}px` }" />
          <span v-if="item.parent_task" class="lucide-corner-down-right size-3.5 shrink-0 text-ink-gray-5" title="Sub-item" />
          <span
            v-if="show('type')"
            :class="typeIndex[item.type]?.ep_icon || 'lucide-square-check'"
            class="size-4 shrink-0"
            :style="{ color: typeIndex[item.type]?.ep_color || 'var(--ink-gray-5)' }"
          />
          <!-- on phones the title takes its own line; the id and properties sit under it -->
          <button type="button" class="min-w-0 flex-1 truncate rounded text-left text-sm leading-5 text-ink-gray-8 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 max-md:order-first max-md:basis-full" :title="item.subject" @click.stop="emit('open', item)">{{ item.subject }}</button>
          <span v-if="item.is_milestone" class="lucide-diamond size-3.5 text-ink-amber-3" title="Milestone" />
          <template v-if="show('labels')">
            <span
              v-for="label in item.labels.slice(0, 2)"
              :key="label"
              class="hidden rounded-full bg-surface-gray-2 px-2 py-0.5 text-xs text-ink-gray-6 lg:inline"
            >{{ label }}</span>
          </template>
          <span v-if="show('group') && groupBy !== 'group' && item.ep_action_category" class="hidden items-center gap-1 text-xs text-ink-gray-6 md:inline-flex">
            <span class="size-2 rounded-full" :style="{ background: groupIndex[item.ep_action_category]?.color || '#9CA3AF' }" />
            {{ groupIndex[item.ep_action_category]?.title }}
          </span>
          <span v-if="show('estimate') && item.expected_time" class="text-xs text-ink-gray-6">{{ item.expected_time }}h</span>
          <span v-if="show('start_date') && item.exp_start_date" class="text-xs text-ink-gray-6">{{ formatDate(item.exp_start_date) }} →</span>
          <ItemProps :item="item" :fields="propFields" @save="(data) => emit('save', item, data)" />
        </div>
        <div class="px-1 pt-0.5">
          <QuickAdd :defaults="{ ...listDefaults, ...(g.patch(key, {}, null) || {}) }" @created="(item) => emit('created', item)" />
        </div>
      </template>
    </section>
    <div v-if="groupBy === 'group' && ctx.can.write" class="mt-4 px-2">
      <TextInput
        v-model="newGroup"
        variant="outline"
        size="sm"
        class="w-72"
        placeholder="+ New category, e.g. Pre-production"
        aria-label="New category"
        @keydown.enter="addGroup"
      />
    </div>
    <div v-else-if="!items.length" class="p-10 text-center text-sm text-ink-gray-6">No tasks match this view.</div>
  </div>
</template>

<script setup>
import { TextInput } from 'frappe-ui'
import { computed, reactive, ref } from 'vue'
import { Checkbox } from 'frappe-ui'
import GroupHeader from '../components/GroupHeader.vue'
import ItemProps from '../components/ItemProps.vue'
import QuickAdd from '../components/QuickAdd.vue'
import { grouper } from '../grouping'
import { createCategory, ctx, groupIndex, typeIndex } from '../store'
import { formatDate, groupItems, itemId, treeOrder } from '../utils'

const props = defineProps({
  listDefaults: { type: Object, default: () => ({}) }, // the list's own type: every new item gets it
  items: { type: Array, default: () => [] },
  groupBy: { type: String, default: 'state' },
  selected: { type: Array, default: () => [] },
  cardFields: { type: Array, default: () => ['id', 'type', 'state', 'priority', 'assignees', 'due_date', 'labels'] },
})
const emit = defineEmits(['open', 'save', 'created', 'select', 'reorder'])

// sub-item depth for indenting (items come in tree order from WorkItems)
const depth = computed(() => treeOrder(props.items).depth)

// drag a row among its siblings in the same group; its sub-items follow it
const dragging = ref(null) // { key, name, parent }
const over = ref(null)
function startDrag(key, item, event) {
  dragging.value = { key, name: item.name, parent: item.parent_task || '' }
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', item.subject)
  const el = event.target.closest('[data-row]')
  if (el) event.dataTransfer.setDragImage(el, 16, el.offsetHeight / 2)
}
const canDrop = (key, item) => dragging.value && dragging.value.key === key && dragging.value.parent === (item.parent_task || '') && dragging.value.name !== item.name
const order = computed(() => props.items.map((i) => i.name))
const dropBelow = (item) => order.value.indexOf(dragging.value?.name) < order.value.indexOf(item.name)
function drop(target) {
  const moved = dragging.value?.name
  dragging.value = over.value = null
  if (!moved || moved === target.name) return
  const names = [...order.value]
  const from = names.indexOf(moved)
  names.splice(from, 1)
  const to = names.indexOf(target.name)
  names.splice(from <= to ? to + 1 : to, 0, moved)
  emit('reorder', names)
}
defineOptions({ inheritAttrs: false })

const show = (field) => props.cardFields.includes(field)
// one width for every ID in the list, so long ERPNext names (TASK-2022-00006) stay on one line and the lanes line up
const idWidth = computed(() => `${Math.max(4, ...props.items.map((i) => itemId(ctx.project, i).length)) + 1}ch`)
const propFields = computed(() => ['state', 'priority', 'assignees', 'due_date'].filter(show))

const g = computed(() => grouper(props.groupBy))
const groups = computed(() => {
  const all = groupItems(props.items, g.value.keyOf, g.value.keys())
  // hide empty groups, but keep one so quick add stays reachable
  // categories stay visible while empty, so a new one can get its first item
  const entries = [...all.entries()].filter(([key, rows]) => rows.length || (props.groupBy === 'group' && key))
  return entries.length ? entries : [...all.entries()].slice(0, 1)
})

const newGroup = ref('')
async function addGroup() {
  const title = newGroup.value.trim()
  if (title && (await createCategory(title))) newGroup.value = ''
}

const collapsed = reactive(new Set())
const toggle = (key) => (collapsed.has(key) ? collapsed.delete(key) : collapsed.add(key))
</script>
