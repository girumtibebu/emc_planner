<template>
  <div v-if="!data" class="flex h-full items-center justify-center"><LoadingIndicator class="size-5" /></div>
  <div v-else class="flex h-full min-h-0 flex-col">
    <!-- header -->
    <div class="flex h-11 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-4">
      <span :class="typeIndex[item.type]?.ep_icon || 'lucide-square-check'" class="size-4" :style="{ color: typeIndex[item.type]?.ep_color }" />
      <span class="text-sm text-ink-gray-6">{{ itemId(ctx.project, item) }}</span>
      <span v-if="item.parent_task" class="text-sm text-ink-gray-5">
        · sub-item of
        <button class="hover:underline" @click="emit('navigate', item.parent_task)">{{ parentLabel }}</button>
      </span>
      <div class="ml-auto flex items-center gap-1">
        <PresenceBar :scope="'item:' + item.name" />
        <Tooltip text="Copy link"><Button variant="ghost" icon="lucide-link" @click="copyLink" /></Tooltip>
        <Tooltip v-if="mode !== 'page'" text="Open as page"><Button variant="ghost" icon="lucide-maximize-2" @click="emit('expand', item)" /></Tooltip>
        <Tooltip text="Open in desk"><Button variant="ghost" icon="lucide-external-link" @click="openDesk" /></Tooltip>
        <Dropdown v-if="data.can.write" :options="moreMenu">
          <Button variant="ghost" icon="lucide-ellipsis" />
        </Dropdown>
        <Button v-if="mode !== 'page'" variant="ghost" icon="lucide-x" @click="emit('close')" />
      </div>
    </div>

    <!-- phones stack the properties under the text; wide screens put them beside it -->
    <div class="flex min-h-0 flex-1" :class="mode === 'peek' ? 'flex-col overflow-y-auto' : 'flex-col overflow-y-auto md:flex-row md:overflow-hidden'">
      <!-- main column -->
      <div class="min-w-0 flex-1 px-4 py-5 md:px-6" :class="mode !== 'peek' && 'md:overflow-y-auto'">
        <textarea
          v-model="title"
          rows="1"
          class="w-full resize-none overflow-hidden border-0 bg-transparent p-0 text-xl font-semibold leading-snug text-ink-gray-9 [field-sizing:content] focus:ring-0"
          :disabled="!data.can.write"
          @input="autoGrow"
          @blur="saveTitle"
          @keydown.enter.prevent="$event.target.blur()"
        />
        <TextEditor
          :key="item.name"
          class="mt-2"
          editor-class="prose-sm min-h-[6rem] max-w-none"
          :content="data.item.description"
          :editable="data.can.write"
          placeholder="Add a description…"
          :bubble-menu="true"
          @change="saveDescription"
        />

        <!-- sub-items -->
        <section class="mt-6">
          <div class="mb-1 flex items-center gap-2 text-sm font-medium text-ink-gray-7">
            <span class="lucide-list-tree size-4" /> Sub-tasks
            <span class="text-ink-gray-5">{{ doneSubs }}/{{ data.sub_items.length }}</span>
          </div>
          <div
            v-for="sub in data.sub_items"
            :key="sub.name"
            class="flex h-9 cursor-pointer items-center gap-2 rounded px-2 hover:bg-surface-gray-1"
            @click="emit('navigate', sub.name)"
          >
            <span class="w-14 text-xs text-ink-gray-6">{{ itemId(ctx.project, sub) }}</span>
            <span class="min-w-0 flex-1 truncate text-sm">{{ sub.subject }}</span>
            <ItemProps :item="sub" :fields="['state', 'assignees', 'due_date']" @save="(d) => saveOther(sub, d)" />
          </div>
          <QuickAdd :defaults="{ parent_task: item.name, ep_action_category: item.ep_action_category }" @created="onSubCreated" />
        </section>

        <!-- relations -->
        <section class="mt-6">
          <div class="mb-1 flex items-center gap-2 text-sm font-medium text-ink-gray-7">
            <span class="lucide-git-branch size-4" /> Blocked by
          </div>
          <div v-for="dep in item.depends_on" :key="dep" class="group flex h-8 items-center gap-2 rounded px-2 hover:bg-surface-gray-1">
            <StateIcon :state="stateOf(lookup(dep))" />
            <button class="min-w-0 flex-1 truncate text-left text-sm" @click="emit('navigate', dep)">
              {{ itemId(ctx.project, lookup(dep)) }} {{ lookup(dep).subject || dep }}
            </button>
            <button v-if="data.can.write" class="lucide-x size-4 text-ink-gray-5 opacity-0 group-hover:opacity-100" @click="removeDep(dep)" />
          </div>
          <Picker v-if="data.can.write" :model-value="null" :options="depOptions" label="Tasks" @change="addDep">
            <template #default="{ toggle }">
              <button class="flex items-center gap-2 rounded px-2 py-1.5 text-sm text-ink-gray-6 hover:bg-surface-gray-2" @click="toggle">
                <span class="lucide-plus size-4" /> Add blocking task
              </button>
            </template>
          </Picker>
        </section>

        <!-- department: the head gives the task to a member, or marks it done -->
        <section v-if="isHead" class="mt-6">
          <div class="mb-1 text-sm font-medium text-ink-gray-7">{{ item.department }}</div>
          <div class="flex flex-wrap items-center gap-2">
            <Picker :model-value="null" :options="memberOptions" label="Assign to" @change="assignMember">
              <template #default="{ toggle }">
                <button class="flex items-center gap-2 rounded px-2 py-1.5 text-sm text-ink-gray-6 hover:bg-surface-gray-2" @click="toggle">
                  <span class="lucide-user-plus size-4" /> Assign to a member
                </button>
              </template>
            </Picker>
            <button v-if="item.status !== 'Completed'" class="flex items-center gap-2 rounded px-2 py-1.5 text-sm text-ink-gray-6 hover:bg-surface-gray-2" @click="markDone">
              <span class="lucide-check size-4" /> Mark done
            </button>
          </div>
        </section>

        <!-- attachments -->
        <section class="mt-6">
          <div class="mb-1 flex items-center gap-2 text-sm font-medium text-ink-gray-7">
            <span class="lucide-paperclip size-4" /> Attachments
            <span class="text-ink-gray-5">{{ data.attachments.length }}</span>
          </div>
          <a
            v-for="file in data.attachments"
            :key="file.name"
            :href="file.file_url"
            target="_blank"
            class="flex h-8 items-center gap-2 rounded-lg px-2 text-sm text-ink-gray-7 hover:bg-surface-gray-1"
          ><span class="lucide-file size-4 text-ink-gray-6" /> {{ file.file_name }}</a>
          <FileUploader
            v-if="data.can.write"
            :upload-args="{ doctype: 'Task', docname: item.name, private: true }"
            @success="load"
          >
            <template #default="{ openFileSelector, uploading, progress }">
              <button class="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-ink-gray-6 hover:bg-surface-gray-2" :disabled="uploading" @click="openFileSelector">
                <span class="lucide-upload size-4" /> {{ uploading ? `Uploading ${progress}%` : 'Attach a file' }}
              </button>
            </template>
          </FileUploader>
        </section>

        <ItemProperties
          :item="item"
          class="mt-6 border-t border-outline-gray-1 pt-5"
          :class="mode !== 'peek' && 'md:hidden'"
          @save="save"
        />

        <!-- activity -->
        <section class="mt-8">
          <div class="mb-3 text-sm font-medium text-ink-gray-7">Activity</div>
          <div class="mb-4 rounded-md border border-outline-gray-2">
            <TextEditor
              ref="commentEditor"
              :key="commentKey"
              editor-class="prose-sm min-h-[3rem] max-w-none px-3 py-2"
              placeholder="Add a comment…"
              :content="''"
              @change="(html) => (comment = html)"
            />
            <div class="flex justify-end border-t border-outline-gray-1 p-1.5">
              <Button variant="solid" size="sm" label="Comment" :loading="posting" :disabled="!hasComment" @click="postComment" />
            </div>
          </div>
          <div class="flex flex-col gap-3">
            <div v-for="event in timeline" :key="event.name" class="flex gap-2 text-sm">
              <Avatar :label="who(event)" :image="memberIndex[event.user]?.user_image" size="sm" />
              <div class="min-w-0 flex-1">
                <div class="text-ink-gray-6">
                  <span class="font-medium text-ink-gray-8">{{ who(event) }}</span>
                  <template v-if="event.kind === 'change'">
                    <span v-for="(c, i) in event.changes" :key="i">
                      {{ i ? ',' : '' }} set {{ c.field }} to <span class="text-ink-gray-8">{{ changeValue(c) }}</span>
                    </span>
                  </template>
                  <template v-else-if="event.kind === 'event'">{{ ' ' + stripHtml(event.content) }}</template>
                  <template v-else-if="event.kind === 'stamp'">{{ ' ' + event.text }}</template>
                  <span class="ml-1 text-xs text-ink-gray-6" :title="exactTime(event.at)">· {{ timeAgo(event.at) }}</span>
                </div>
                <div v-if="event.kind === 'comment'" class="prose-sm mt-1 rounded-md border border-outline-gray-1 bg-surface-gray-1 px-3 py-2" v-html="event.content" />
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- wide page: properties in their own column -->
      <aside v-if="mode !== 'peek'" class="hidden shrink-0 border-l border-outline-gray-1 px-4 py-5 md:block md:w-80 md:overflow-y-auto">
        <ItemProperties :item="item" @save="save" />
      </aside>
    </div>
    <SaveItemTemplateDialog v-model="saveTemplateOpen" :item="item" :sub-count="subCount" />
  </div>
</template>

<script setup>
import PresenceBar from './PresenceBar.vue'
import { computed, ref, watch } from 'vue'
import { Avatar, Button, Dropdown, FileUploader, LoadingIndicator, TextEditor, Tooltip, toast } from 'frappe-ui'
import ItemProps from './ItemProps.vue'
import SaveItemTemplateDialog from './SaveItemTemplateDialog.vue'
import ItemProperties from './ItemProperties.vue'
import Picker from './Picker.vue'
import QuickAdd from './QuickAdd.vue'
import StateIcon from './StateIcon.vue'
import { api } from '../api'
import { ctx, fail, memberIndex, memberName, stateIndex, stateOf, typeIndex } from '../store'
import { confirmAction } from '../confirm'
import { formatDate, itemId, timeAgo, toDate } from '../utils'

const props = defineProps({
  name: { type: String, required: true },
  items: { type: Array, default: () => [] }, // the project's loaded items, for relation labels
  mode: { type: String, default: 'peek' }, // peek | page
})
const emit = defineEmits(['close', 'expand', 'navigate', 'changed', 'deleted'])

const data = ref(null)
const title = ref('')
const comment = ref('')
const commentKey = ref(0)
const posting = ref(false)
const item = computed(() => data.value?.item)

async function load() {
  try {
    data.value = await api.item(props.name)
    title.value = data.value.item.subject
  } catch (err) {
    fail(err)
    emit('close')
  }
}
watch(() => props.name, load, { immediate: true })

const lookup = (name) => props.items.find((i) => i.name === name) || data.value.sub_items.find((i) => i.name === name) || { name }
const parentLabel = computed(() => {
  const parent = lookup(item.value.parent_task)
  return parent.subject ? `${itemId(ctx.project, parent)} ${parent.subject}` : item.value.parent_task
})
// as in the Frappe desk: the comment box on top, then newest first, ending with "created this"
const timeline = computed(() => {
  const it = item.value
  const stamp = (name, user, userName, text, at) => ({ name, kind: 'stamp', user, user_name: userName, text, at })
  const events = [stamp('created', it.owner, it.owner_name, 'created this', it.creation), ...data.value.activity]
  if (toDate(it.modified) - toDate(it.creation) > 60000) {
    events.push(stamp('edited', it.modified_by, it.modified_by_name, 'last edited this', it.modified))
  }
  return events.reverse()
})
const who = (event) => event.user_name || memberName(event.user)
const exactTime = (value) => toDate(value)?.toLocaleString() || ''
const doneSubs = computed(() => data.value.sub_items.filter((s) => s.status === 'Completed').length)
const depOptions = computed(() =>
  props.items
    .filter((i) => i.name !== item.value.name && !item.value.depends_on.includes(i.name))
    .map((i) => ({ value: i.name, label: `${itemId(ctx.project, i)} ${i.subject}` })),
)
const hasComment = computed(() => stripHtml(comment.value).trim().length > 0)

async function save(patch) {
  try {
    const updated = await api.updateItem(item.value.name, patch)
    data.value.item = { ...data.value.item, ...updated }
    emit('changed', updated)
    if (!('description' in patch)) refreshActivity()
  } catch (err) {
    fail(err)
    load()
  }
}

async function saveOther(sub, patch) {
  try {
    const updated = await api.updateItem(sub.name, patch)
    Object.assign(sub, updated)
    emit('changed', updated)
  } catch (err) {
    fail(err)
  }
}

async function refreshActivity() {
  const fresh = await api.item(props.name)
  data.value.activity = fresh.activity
}

function saveTitle() {
  const subject = title.value.trim()
  if (!subject) title.value = item.value.subject
  else if (subject !== item.value.subject) save({ subject })
}

let descTimer = null
function saveDescription(html) {
  clearTimeout(descTimer)
  descTimer = setTimeout(() => {
    if (html !== item.value.description) save({ description: html })
  }, 800)
}

function autoGrow(event) {
  event.target.style.height = 'auto'
  event.target.style.height = `${event.target.scrollHeight}px`
}

function onSubCreated(sub) {
  data.value.sub_items.push(sub)
  emit('changed', sub)
  load()
}

// the department head acts on the department's tasks; the department's members are offered for assignment
const headOf = ref([])
const members = ref([])
api.headDepartments().then((list) => (headOf.value = list)).catch(() => {})
const isHead = computed(() => !!item.value && headOf.value.includes(item.value.department))
watch(
  isHead,
  async (yes) => {
    if (yes) members.value = await api.departmentMembers(item.value.department).catch(() => [])
  },
  { immediate: true },
)
const memberOptions = computed(() => members.value.map((m) => ({ value: m, label: m })))
async function assignMember(user) {
  if (!user) return
  try {
    await api.assignTask(item.value.name, user)
    toast.success(`Assigned to ${user}`)
    emit('changed')
  } catch (e) {
    fail(e)
  }
}
async function markDone() {
  try {
    const done = await api.completeTask(item.value.name)
    data.value.item = { ...data.value.item, status: done.status }
    toast.success('Marked done')
    emit('changed')
  } catch (e) {
    fail(e)
  }
}
const addDep = (name) => name && save({ depends_on: [...item.value.depends_on, name] })
const removeDep = (name) => save({ depends_on: item.value.depends_on.filter((d) => d !== name) })

async function postComment() {
  posting.value = true
  try {
    await api.comment(item.value.name, comment.value)
    comment.value = ''
    commentKey.value++
    await refreshActivity()
  } catch (err) {
    fail(err)
  } finally {
    posting.value = false
  }
}

const saveTemplateOpen = ref(false)
// its sub-items at any depth go into the template with it
const subCount = computed(() => {
  const below = new Set((data.value.sub_items || []).map((s) => s.name))
  let grew = true
  while (grew) {
    grew = false
    for (const i of props.items || []) if (below.has(i.parent_task) && !below.has(i.name)) { below.add(i.name); grew = true }
  }
  return below.size
})
const moreMenu = [
  { label: 'Save as template', icon: 'lucide-layout-template', onClick: () => (saveTemplateOpen.value = true) },
  {
    label: 'Delete task',
    icon: 'lucide-trash-2',
    theme: 'red',
    onClick: async () => {
      const ok = await confirmAction({
        title: `Delete "${item.value.subject}"?`,
        message: 'The task, its comments and attachments will be deleted. This cannot be undone.',
        action: 'Delete',
        danger: true,
      })
      if (!ok) return
      try {
        await api.deleteItem(item.value.name)
        emit('deleted', item.value.name)
      } catch (err) {
        fail(err)
      }
    },
  },
]

function copyLink() {
  const url = `${window.location.origin}/project-planner/${encodeURIComponent(ctx.project.name)}/item/${itemId(ctx.project, item.value)}`
  navigator.clipboard?.writeText(url)
  toast.success('Link copied')
}

function openDesk() {
  window.open(`/app/task/${encodeURIComponent(item.value.name)}`, '_blank')
}

function stripHtml(html) {
  return String(html || '').replace(/<[^>]+>/g, '')
}

function changeValue(change) {
  if (change.field === 'state') return stateIndex.value[change.to]?.title || change.to || 'none'
  if (['start date', 'due date'].includes(change.field)) return formatDate(change.to) || 'none'
  if (change.field === 'milestone') return change.to ? 'yes' : 'no'
  return change.to ?? 'none'
}
</script>
