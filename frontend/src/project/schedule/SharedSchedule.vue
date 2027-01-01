<template>
  <!-- a shared schedule: the planner's own views without the planner, and nothing can change -->
  <div v-if="data.error" class="flex h-full items-center justify-center p-6 text-center text-base text-ink-gray-7">{{ data.error }}</div>
  <div v-else class="flex h-full flex-col bg-surface-base">
    <header class="mx-auto flex w-full max-w-6xl shrink-0 flex-wrap items-end justify-between gap-x-6 gap-y-4 px-6 pb-5 pt-8 max-md:px-4 max-md:pb-4 max-md:pt-5">
      <div class="min-w-0">
        <h1 class="text-2xl font-semibold text-ink-gray-9">{{ data.title }}</h1>
        <ul class="mt-2 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-ink-gray-6">
          <li v-for="fact in facts" :key="fact.icon" class="flex items-center gap-1.5"><span class="size-4 shrink-0" :class="fact.icon" aria-hidden="true" />{{ fact.text }}</li>
        </ul>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <Button v-if="data.open_url" variant="ghost" label="Open in planner" @click="openPlanner" />
        <TabButtons v-model="state.view" :options="VIEWS" />
      </div>
    </header>
    <div class="min-h-0 flex-1" :class="state.view === 'list' && 'overflow-y-auto'">
      <div class="mx-auto flex max-w-6xl flex-col gap-6 px-6 pb-8 max-md:px-4 max-md:pb-4" :class="state.view !== 'list' && 'h-full'">
        <div v-if="!state.activities.length" class="rounded-xl border border-outline-gray-2 p-6 text-sm text-ink-gray-6">Nothing is scheduled yet.</div>
        <template v-else-if="state.view === 'list'">
          <ActivityList class="border-outline-gray-2 md:rounded-xl md:border md:p-2" />
          <section v-if="data.note" class="flex flex-col gap-2">
            <h2 class="text-sm font-semibold text-ink-gray-8">Note</h2>
            <NoteEditor :model-value="data.note" :editable="false" />
          </section>
        </template>
        <div v-else class="relative min-h-0 flex-1 overflow-hidden rounded-xl border border-outline-gray-2">
          <CalendarView v-if="state.view === 'calendar'" />
          <GanttView v-else />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Button, TabButtons } from 'frappe-ui'
import ActivityList from './ActivityList.vue'
import CalendarView from './CalendarView.vue'
import GanttView from './GanttView.vue'
import NoteEditor from './NoteEditor.vue'
import { VIEWS, load, state } from './state'

const props = defineProps({ data: { type: Object, required: true } })
const openPlanner = () => window.location.assign(props.data.open_url)

if (!props.data.error) load(props.data)
const longDay = (day) => new Date(`${day}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const facts = computed(() => {
  const [first, last, count] = [state.days[0], state.days.at(-1), state.activities.length]
  return [
    count && { icon: 'lucide-calendar-days', text: first === last ? longDay(first) : `${longDay(first)} – ${longDay(last)}` },
    props.data.location && { icon: 'lucide-map-pin', text: props.data.location },
    count && { icon: 'lucide-list-checks', text: `${count} ${count === 1 ? 'activity' : 'activities'}` },
  ].filter(Boolean)
})
document.title = props.data.title || 'Schedule'
</script>
