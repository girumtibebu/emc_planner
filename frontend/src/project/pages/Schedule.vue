<template>
  <div class="flex h-full flex-col">
    <header class="flex min-h-12 shrink-0 flex-wrap items-center gap-2 border-b border-outline-gray-1 px-4 py-1">
      <span class="lucide-calendar-days size-4 text-ink-gray-6 max-md:hidden" />
      <h1 class="text-base font-semibold text-ink-gray-9 max-md:hidden">Schedule</h1>
      <TabButtons v-model="state.view" :options="VIEWS" class="md:ml-2" />
      <span v-if="message" class="text-sm" :class="error ? 'text-ink-red-5' : 'text-ink-gray-6'" role="alert">{{ message }}</span>
      <span v-else class="text-xs text-ink-gray-6 max-md:hidden">{{ saveStatus }}</span>
      <div class="ml-auto flex items-center gap-2">
        <Button v-if="state.canWrite" size="sm" variant="ghost" icon="lucide-undo-2" aria-label="Undo" title="Undo" :disabled="!undoCount" @click="undo" />
        <Button v-if="loaded" size="sm" variant="ghost" icon="lucide-share-2" title="Share or print the schedule" aria-label="Share or print the schedule" @click="share" />
      </div>
    </header>

    <div v-if="loaded && state.view !== 'list'" class="relative min-h-0 flex-1">
      <CalendarView v-if="state.view === 'calendar'" />
      <GanttView v-else />
      <MobilePalette v-if="isMobile && state.canWrite" />
    </div>
    <DragLayer />
    <ActivityDialog />
    <LaneDialog />
    <TypeDialog />
    <ShareDialog v-model="shareOpen" source="Schedule" :source-name="project" :view="() => ({ layout: state.view })" />

    <div v-if="!loaded || state.view === 'list'" class="min-h-0 flex-1 overflow-y-auto">
    <div class="mx-auto flex max-w-6xl flex-col gap-6 p-6 max-md:px-3">
      <LoadingIndicator v-if="!loaded" class="size-5" />

      <template v-if="loaded">
        <!-- Schedule on (left) and Send / Update (right) -->
        <section class="flex items-center justify-between gap-4 pb-2">
          <div class="flex items-center gap-3">
            <Switch v-model="s.on" aria-label="Ready to share" @update:modelValue="changed" />
            <span class="text-sm text-ink-gray-8">Ready to share</span>
          </div>
          <div v-if="s.on" class="flex items-center gap-3">
            <span v-if="sentNote" class="text-xs text-ink-gray-6">{{ sentNote }}</span>
            <Button :variant="sendLabel === 'Sent' ? 'subtle' : 'solid'" :label="sendLabel" icon-left="lucide-send" :disabled="sendLabel === 'Sent' || sending" :loading="sending" @click="send" />
          </div>
        </section>

        <!-- Title and location -->
        <section class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <FormControl v-model="s.title" label="Title" placeholder="Event name" @change="changed" />
          <FormControl v-model="s.location" label="Event location" placeholder="Venue" @change="changed" />
        </section>

        <section class="flex flex-col gap-1">
          <h2 class="text-sm font-semibold text-ink-gray-8">Activities</h2>
          <ActivityList />
        </section>

        <!-- Note -->
        <section class="flex flex-col gap-2">
          <h2 class="text-sm font-semibold text-ink-gray-8">Note</h2>
          <NoteEditor v-model="s.note" :editable="state.canWrite" @change="changed" />
        </section>

        <!-- What the team gets on Send / Update -->
        <section class="flex flex-col gap-2">
          <h2 class="text-sm font-semibold text-ink-gray-8">Notification preview</h2>
          <!-- the server escapes the text and adds only the message's own tags -->
          <pre class="whitespace-pre-wrap font-sans text-xs text-ink-gray-5" v-html="s.preview" />
        </section>
      </template>
    </div>
    </div>
  </div>
</template>

<script setup>
import { Button, FormControl, LoadingIndicator, Switch, TabButtons } from 'frappe-ui'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import ActivityDialog from '../schedule/ActivityDialog.vue'
import ActivityList from '../schedule/ActivityList.vue'
import CalendarView from '../schedule/CalendarView.vue'
import DragLayer from '../schedule/DragLayer.vue'
import GanttView from '../schedule/GanttView.vue'
import LaneDialog from '../schedule/LaneDialog.vue'
import NoteEditor from '../schedule/NoteEditor.vue'
import MobilePalette from '../schedule/MobilePalette.vue'
import TypeDialog from '../schedule/TypeDialog.vue'
import { isMobile } from '../schedule/device'
import { findActivity, load as loadActivities, nudge, setOptions, state, toSave, undo, undoCount, unschedule, VIEWS } from '../schedule/state'
import { drag } from '../schedule/useDrag'
import ShareDialog from '../components/ShareDialog.vue'

const AUTOSAVE_MS = 800

const route = useRoute()
const project = computed(() => route.params.project)

const s = reactive({ title: '', location: '', on: false, note: '', sent_at: null, changed: false, preview: '' })
const loaded = ref(false)
const saving = ref(false)
const sending = ref(false)
const pending = ref(false)
const dirtyAt = ref(0)
const message = ref('')
const sentNote = ref('')
const error = ref(false)
const shareOpen = ref(false)
let timer = null
let ready = false
let shown = '' // the project on screen; the route may already name the next one

const sendLabel = computed(() => {
  if (!s.sent_at) return 'Send'
  return s.changed ? 'Update' : 'Sent'
})

const saveStatus = computed(() => {
  if (error.value) return ''
  if (saving.value) return 'Saving…'
  if (pending.value) return 'Unsaved changes'
  return loaded.value ? 'All changes saved' : ''
})

function changed() {
  if (!ready) return
  pending.value = true
  dirtyAt.value = Date.now()
  message.value = ''
  sentNote.value = ''
  clearTimeout(timer)
  timer = setTimeout(save, AUTOSAVE_MS)
}

function apply(data) {
  s.title = data.title || ''
  s.location = data.location || ''
  s.on = !!data.on
  loadActivities(data)
  s.note = data.note || ''
  s.sent_at = data.sent_at || null
  s.changed = !!data.changed
  s.preview = data.preview_html || ''
}

function payload() {
  return {
    ...toSave(),
    note: s.note,
    title: s.title,
    location: s.location,
    on: s.on,
  }
}

async function save() {
  clearTimeout(timer)
  if (saving.value) return
  saving.value = true
  error.value = false
  const sentAt = dirtyAt.value
  try {
    const data = await api.saveSchedule(shown, payload())
    // Rows are not rebuilt after a save: rebuilding them moved the table while typing.
    s.sent_at = data.sent_at || null
    s.changed = !!data.changed
    s.preview = data.preview_html || ''
    if (dirtyAt.value === sentAt) {
      pending.value = false
    } else {
      changed()
    }
  } catch (e) {
    error.value = true
    message.value = e.messages?.[0] || e.message || 'Could not save the schedule'
  } finally {
    saving.value = false
  }
}

// a link and a print show what is saved
async function share() {
  if (pending.value) await save()
  if (!error.value) shareOpen.value = true
}

async function send() {
  sending.value = true
  error.value = false
  try {
    if (pending.value) await save()
    ready = false
    apply(await api.sendSchedule(project.value))
    await nextTick()
    sentNote.value = 'Sent to the team'
  } catch (e) {
    error.value = true
    message.value = e.messages?.[0] || e.message || 'Could not send the schedule'
  } finally {
    ready = true
    sending.value = false
  }
}

async function load() {
  if (pending.value) await save()
  ready = false
  loaded.value = false
  try {
    const name = project.value
    apply(await api.schedule(name))
    shown = name
    pending.value = false
    if (state.canWrite) setOptions(await api.scheduleOptions(name))
  } catch (e) {
    error.value = true
    message.value = e.messages?.[0] || e.message || 'Could not load the schedule'
  } finally {
    loaded.value = true
    await nextTick() // the load itself is not a change
    ready = true
  }
}

const NUDGE = { ArrowUp: -5, ArrowLeft: -5, ArrowDown: 5, ArrowRight: 5 }
function onKey(event) {
  if (!state.canWrite || drag.mode || event.target.closest?.('input, textarea, select, [contenteditable], [role=dialog], [role=menu]')) return
  if ((event.metaKey || event.ctrlKey) && event.key === 'z') return (event.preventDefault(), undo())
  const activity = state.view === 'list' ? null : findActivity(state.selectedId)
  if (!activity) return
  if (event.key in NUDGE) return (event.preventDefault(), nudge(activity.id, NUDGE[event.key], event.shiftKey))
  if (event.key === 'Backspace' || event.key === 'Delete') return unschedule(activity.id)
  if (event.key === 'Enter') return (event.preventDefault(), (state.dialog = { ...activity }))
  if (event.key === 'Escape') state.selectedId = null
}

onMounted(() => {
  load()
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  state.dialog = state.laneDialog = state.typeDialog = null
  if (pending.value) save() // do not lose the last change when the page closes
})
watch(project, load)
watch(() => [state.activities, state.lanes, state.extraDays], changed, { deep: true })
</script>
