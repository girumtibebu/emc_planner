<template>
  <!-- one sidebar row, the same in both planners: how far this job is from closed -->
  <SidebarItem
    v-bind="$attrs"
    label="Closing"
    icon="lucide-circle-check"
    class="has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-ink-gray-5"
    @click="show"
  >
    <template v-if="state" #suffix><span class="mr-2 text-sm text-ink-gray-6">{{ state.stage }}</span></template>
  </SidebarItem>

  <Dialog v-model="open" :options="{ title: 'Closing', size: 'lg' }">
    <template #body-content>
      <div v-if="!state" class="flex justify-center py-8"><LoadingIndicator v-if="busy" class="size-5" /><span v-else class="text-sm text-ink-gray-6">The closing state could not be loaded.</span></div>
      <div v-else class="text-base text-ink-gray-8">
        <ol class="flex gap-2" aria-label="Stages">
          <li v-for="(stage, i) in STAGES" :key="stage" class="min-w-0 flex-1 text-xs sm:text-sm" :class="i === at ? 'font-medium text-ink-gray-9' : 'text-ink-gray-6'" :aria-current="i === at ? 'step' : undefined">
            <span class="mb-1.5 block h-1 rounded-full" :class="i <= at ? 'bg-surface-gray-7' : 'bg-surface-gray-3'" />{{ stage }}
          </li>
        </ol>

        <section v-if="state.checks.length" class="mt-6">
          <h3 class="text-sm text-ink-gray-6">Required, {{ state.done }} of {{ state.total }} done</h3>
          <ul class="mt-1 divide-y divide-outline-gray-1">
            <li v-for="check in ordered" :key="check.key" class="flex items-start gap-2.5 py-2.5">
              <span class="mt-0.5 size-4 shrink-0" :class="check.done ? 'lucide-circle-check text-ink-green-6' : 'lucide-circle text-ink-amber-6'" role="img" :aria-label="check.done ? 'Done' : 'Open'" />
              <CheckLine :check="check" />
            </li>
          </ul>
        </section>
        <p v-else class="mt-6 text-sm text-ink-gray-6">This project has no tasks, orders or bills to check.</p>

        <section v-if="state.reminders.length" class="mt-5">
          <h3 class="text-sm text-ink-gray-6">Reminders, these do not stop closing</h3>
          <ul class="mt-1 divide-y divide-outline-gray-1">
            <li v-for="check in state.reminders" :key="check.key" class="flex items-start gap-2.5 py-2.5">
              <span class="lucide-info mt-0.5 size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
              <CheckLine :check="check" />
            </li>
          </ul>
        </section>

        <label v-if="asking" class="mt-5 grid gap-1.5 text-sm">
          <span class="text-ink-gray-7">{{ closed ? 'Why is this job reopened?' : 'Why close it with money still open?' }}</span>
          <FormControl v-model="reason" type="textarea" :rows="2" />
        </label>
      </div>
    </template>
    <template #actions>
      <div v-if="state && action" class="flex justify-end gap-2">
        <Button v-if="asking" label="Cancel" @click="asking = false" />
        <Button :variant="ready || asking ? 'solid' : 'subtle'" :label="action" :loading="busy" :disabled="asking && !reason.trim()" @click="act" />
      </div>
      <p v-else-if="state && !state.can_close && !closed" class="text-sm text-ink-gray-6">An Accounts Manager closes the job.</p>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, h, ref, watch } from 'vue'
import { Button, Dialog, FormControl, LoadingIndicator, SidebarItem, call, toast } from 'frappe-ui'
import { readError } from '../commercial/useWorkspace'

defineOptions({ inheritAttrs: false })
const props = defineProps({ project: { type: String, required: true } })
const emit = defineEmits(['changed'])
const API = 'emc_planner.commercial.api.job.'
const STAGES = ['In progress', 'Completed', 'Settling', 'Ready to close', 'Closed']

const CheckLine = ({ check }) => [
  h('div', { class: 'min-w-0 flex-1' }, [
    h('div', check.label),
    check.links.length
      ? h('div', { class: 'mt-0.5 flex flex-wrap gap-x-3 text-sm' }, check.links.map((link) => h('a', { href: link.url, target: '_blank', class: 'text-ink-gray-6 underline hover:text-ink-gray-8' }, link.name)))
      : null,
  ]),
  h('span', { class: ['max-w-[55%] shrink-0 text-right tabular-nums', check.done ? 'text-ink-gray-6' : 'text-ink-gray-9'] }, check.detail),
]
CheckLine.props = ['check']

const open = ref(false)
const state = ref(null)
const busy = ref(false)
const asking = ref(false)
const reason = ref('')

const at = computed(() => STAGES.indexOf(state.value?.stage))
const closed = computed(() => state.value?.stage === 'Closed')
const ordered = computed(() => [...state.value.checks].sort((a, b) => a.done - b.done)) // what is left comes first
const workOpen = computed(() => state.value.checks.some((check) => check.key === 'work' && !check.done))
const ready = computed(() => state.value?.done === state.value?.total)
const action = computed(() => {
  if (!state.value.can_close || state.value.stage === 'Cancelled') return ''
  if (closed.value) return 'Reopen'
  if (workOpen.value) return '' // finish the tasks first: no reason closes unfinished work
  return ready.value ? 'Close project' : asking.value ? 'Close with this reason' : 'Close with a reason'
})

async function run(method, args = {}) {
  busy.value = true
  try {
    state.value = await call(API + method, { project: props.project, ...args })
    return true
  } catch (err) {
    toast.error(readError(err))
    return false
  } finally {
    busy.value = false
  }
}

function show() {
  asking.value = false
  reason.value = ''
  open.value = true
  run('closing_state')
}

async function act() {
  if (!asking.value && (closed.value || !ready.value)) return (asking.value = true)
  const reopening = closed.value
  if (!(await run(reopening ? 'reopen' : 'close', { reason: reason.value }))) return
  asking.value = false
  reason.value = ''
  toast.success(reopening ? 'Project reopened' : 'Project closed')
  emit('changed')
}

watch(() => props.project, () => ((state.value = null), run('closing_state')), { immediate: true })
</script>
