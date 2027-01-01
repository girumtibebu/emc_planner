<template>
  <!-- the look of the task list (layouts/ListLayout.vue): quiet rows -->
  <div>
    <!-- the same widths as the cells below; a phone stacks each row, so it has no column titles -->
    <div v-if="rows.length" class="mb-1 flex h-8 items-center gap-2 border-b border-outline-gray-1 px-2 text-xs text-ink-gray-5 max-lg:hidden" aria-hidden="true">
      <span class="w-32 shrink-0 px-1.5">Type</span>
      <span class="min-w-0 flex-1">Activity</span>
      <span class="w-36 shrink-0 px-1.5 xl:w-44">Done by</span>
      <span class="w-32 shrink-0 px-1.5 xl:w-40">Team</span>
      <span class="w-44 shrink-0 px-2">From</span>
      <span class="w-32 shrink-0 px-2 xl:w-40">To</span>
      <span v-if="state.canWrite" class="w-4 shrink-0" />
    </div>
    <div
      v-for="activity in rows"
      :key="activity.id"
      class="group relative flex min-h-10 items-center gap-2 rounded-lg px-2 hover:bg-surface-gray-1 max-lg:flex-wrap max-lg:py-2"
      :class="state.canWrite && 'cursor-pointer'"
      @click="open(activity)"
    >
      <Picker :model-value="activity.type" :options="typeOptions()" label="Type" @change="(type) => updateActivity(activity.id, { type })">
        <button class="chip w-32 shrink-0" :class="!activity.type && !state.canWrite && 'max-lg:!hidden'" :disabled="!state.canWrite" :aria-label="`Type: ${typeLabel(activity) || 'none'}`" @click.stop>
          <span v-if="activity.type || state.canWrite" class="size-4 shrink-0" :class="findType(activity.type)?.icon || 'lucide-circle-dashed'" :style="{ color: colorOf(activity) }" aria-hidden="true" />
          <span class="truncate" :class="!activity.type && 'text-ink-gray-5'">{{ typeLabel(activity) || hint('Type') }}</span>
        </button>
      </Picker>
      <button type="button" class="min-w-0 flex-1 truncate rounded text-left text-sm leading-5 text-ink-gray-8 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 max-lg:order-first max-lg:basis-full" :title="titleOf(activity)" @click.stop="open(activity)">
        {{ titleOf(activity) }}<span v-if="activity.remark" class="ml-2 text-ink-gray-5">{{ activity.remark }}</span>
      </button>
      <span v-if="!uses(activity, 'party')" class="w-36 shrink-0 max-lg:hidden xl:w-44" />
      <PartyPicker v-else :activity="activity">
        <button class="chip w-36 shrink-0 xl:w-44" :class="!activity.party && !state.canWrite && 'max-lg:!hidden'" :disabled="!state.canWrite" :aria-label="`${activity.kind}: ${activity.partyName || 'nobody'}`" :title="`${activity.kind}: ${activity.partyName || 'nobody yet'}`" @click.stop>
          <span v-if="activity.party || state.canWrite" class="size-4 shrink-0 text-ink-gray-6" :class="KIND_ICON[activity.kind]" aria-hidden="true" />
          <span class="truncate" :class="!activity.party && 'text-ink-gray-5'">{{ activity.partyName || hint('Done by') }}</span>
        </button>
      </PartyPicker>
      <span v-if="!uses(activity, 'team')" class="w-32 shrink-0 max-lg:hidden xl:w-40" />
      <Picker v-else-if="activity.kind === 'Internal'" :model-value="activity.team" multiple :options="teamOptions(activity.party)" label="Employees" @change="(team) => updateActivity(activity.id, { team })">
        <button class="chip w-32 shrink-0 xl:w-40" :class="!activity.team.length && !state.canWrite && 'max-lg:!hidden'" :disabled="!state.canWrite" :title="teamLabel(activity)" :aria-label="`Team: ${teamLabel(activity) || 'nobody'}`" @click.stop>
          <span v-if="activity.team.length" class="flex shrink-0 -space-x-1">
            <Avatar v-for="id in activity.team.slice(0, 3)" :key="id" :label="state.people[id] || id" size="xs" class="ring-2 ring-[color:var(--surface-base)]" />
          </span>
          <span v-else-if="state.canWrite" class="lucide-user-round-plus size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
          <span class="truncate" :class="!activity.team.length && 'text-ink-gray-5'">{{ teamLabel(activity) || hint('Team') }}</span>
        </button>
      </Picker>
      <span v-else class="flex w-32 shrink-0 items-center rounded-md px-1.5 xl:w-40" :class="state.canWrite ? 'hover:bg-surface-gray-2' : activity.contact ? 'max-lg:w-auto max-lg:max-w-full' : 'max-lg:hidden'" @click.stop>
        <span v-if="activity.contact || state.canWrite" class="lucide-user-round size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
        <!-- a reader must see the whole phone number, so it wraps -->
        <span v-if="!state.canWrite" class="min-w-0 break-words px-1.5 text-sm text-ink-gray-7">{{ activity.contact }}</span>
        <input v-else class="h-7 w-full min-w-0 border-0 bg-transparent px-1.5 text-sm text-ink-gray-7 placeholder:text-ink-gray-5 focus:ring-0" :value="activity.contact" placeholder="Name, phone" aria-label="Contact" @change="updateActivity(activity.id, { contact: $event.target.value.trim() })" />
      </span>
      <span class="flex shrink-0 items-center gap-2" @click.stop>
        <DateChip :value="activity.from" class="!justify-start lg:w-44" icon="lucide-clock" time :disabled="!state.canWrite" label="From" placeholder="From" @change="(value) => changeTime(activity, 'from', value)" />
        <DateChip :value="activity.to" class="!justify-start lg:w-32 xl:w-40" icon="lucide-arrow-right" :day="activity.from.slice(0, 10)" time :disabled="!state.canWrite" label="To" placeholder="To" @change="(value) => changeTime(activity, 'to', value)" />
      </span>
      <button v-if="state.canWrite" class="lucide-x size-4 shrink-0 text-ink-gray-5 opacity-0 hover:text-ink-red-5 focus:opacity-100 group-hover:opacity-100 max-lg:opacity-100" :aria-label="`Remove ${titleOf(activity)}`" title="Remove" @click.stop="removeActivity(activity.id)" />
    </div>
    <div v-if="state.canWrite" class="px-1 pt-0.5">
      <button v-if="!adding" class="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-7" @click="start">
        <span class="lucide-plus size-4" aria-hidden="true" /> New activity
      </button>
      <div v-else class="flex items-center gap-2 rounded-xl border border-outline-gray-2 bg-surface-base px-2.5 py-1 shadow-sm">
        <span class="lucide-circle-dashed size-4 text-ink-gray-5" aria-hidden="true" />
        <input ref="input" v-model="title" class="h-7 flex-1 border-0 bg-transparent p-0 text-sm focus:ring-0" placeholder="What happens" aria-label="New activity" @keydown.enter.prevent="add" @keydown.esc="adding = false" @blur="!title && (adding = false)" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { Avatar, toast } from 'frappe-ui'
import DateChip from '../components/DateChip.vue'
import Picker from '../components/Picker.vue'
import PartyPicker from './PartyPicker.vue'
import {
  state, colorOf, findType, uses, titleOf, typeLabel, teamLabel, typeOptions, teamOptions, listRows,
  addActivity, updateActivity, removeActivity, setTime,
} from './state'

const KIND_ICON = { Internal: 'lucide-users', Vendor: 'lucide-truck', External: 'lucide-building-2' }

const rows = computed(listRows)
const hint = (text) => (state.canWrite ? text : '') // an empty field asks for a value only where it can be given
const open = (activity) => state.canWrite && (state.dialog = { ...activity })

function changeTime(activity, field, value) {
  if (setTime(activity.id, field, value?.slice(0, 16)) === false) toast.error('The end must be after the start.')
}

const adding = ref(false)
const title = ref('')
const input = ref(null)
async function start() {
  adding.value = true
  title.value = ''
  await nextTick()
  input.value?.focus()
}
function add() {
  if (!title.value.trim()) return
  addActivity({ detail: title.value.trim() })
  title.value = ''
}
</script>

<style scoped>
.chip {
  @apply inline-flex h-7 items-center gap-1.5 rounded-md px-1.5 text-sm text-ink-gray-7 hover:bg-surface-gray-2 disabled:cursor-default disabled:hover:bg-transparent;
}
</style>
