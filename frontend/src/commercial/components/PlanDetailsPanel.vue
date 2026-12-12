<template>
  <div>
    <div v-if="!details" class="py-6 text-sm text-ink-gray-6">Loading…</div>

    <!-- the plan's people, tags and files beside its activity, as in Frappe CRM; links live in the Documents tab -->
    <div v-else class="flex flex-col divide-y divide-outline-gray-1">
      <section class="pb-5">
        <h2 class="mb-3 text-base font-semibold text-ink-gray-9">Details</h2>
        <dl class="grid grid-cols-[88px_1fr] items-center gap-x-3 gap-y-2.5 text-sm">
          <dt class="text-ink-gray-6">Plan</dt>
          <dd class="font-mono text-sm text-ink-gray-8">{{ planName }}</dd>
          <dt class="text-ink-gray-6">Stage</dt>
          <dd class="flex gap-1.5">
            <Badge :label="ws.plan.current_stage" theme="blue" />
            <Badge :label="ws.plan.status" theme="gray" />
          </dd>
          <dt class="text-ink-gray-6">Created</dt>
          <dd class="flex items-center gap-2 text-ink-gray-8">
            <Avatar :label="details.created.by_full_name" size="sm" />
            {{ details.created.by_full_name }}
            <span class="text-ink-gray-6" :title="fullDate(details.created.on)">{{ timeAgo(details.created.on) }}</span>
          </dd>
          <dt class="text-ink-gray-6">Last edited</dt>
          <dd class="flex items-center gap-2 text-ink-gray-8">
            <Avatar :label="details.modified.by_full_name" size="sm" />
            {{ details.modified.by_full_name }}
            <span class="text-ink-gray-6" :title="fullDate(details.modified.on)">{{ timeAgo(details.modified.on) }}</span>
          </dd>
        </dl>
      </section>

      <section class="py-5">
        <SectionHead title="Assigned to" :count="details.assignees.length" />
        <ul class="flex flex-col">
          <li v-for="person in details.assignees" :key="person.name" class="group flex h-9 items-center gap-2.5 text-sm">
            <Avatar :label="person.full_name" size="sm" />
            <span class="flex-1 truncate text-ink-gray-8">{{ person.full_name }}</span>
            <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Unassign ${person.full_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="run(() => api.unassign(planName, person.allocated_to))">
              <Icon name="close" :size="12" />
            </Button>
          </li>
          <li v-if="!details.assignees.length" class="pb-2 text-sm text-ink-gray-6">Not assigned to anyone.</li>
        </ul>
        <div v-if="details.can.write" class="mt-2"><LinkField v-model="assignee" label="Assign to" doctype="User" placeholder="Search a user…" /></div>
      </section>

      <section class="py-5">
        <SectionHead title="Shared with" :count="details.shared.length">
          <Button size="sm" variant="ghost" icon-left="lucide-link" label="Copy link" @click="copyLink" />
        </SectionHead>
        <p class="mb-2 text-sm text-ink-gray-6">People you add get a notification with the plan; send them the link too.</p>
        <ul class="flex flex-col">
          <li v-for="person in details.shared" :key="person.user" class="group flex h-9 items-center gap-2.5 text-sm">
            <Avatar :label="person.full_name" size="sm" />
            <span class="flex-1 truncate text-ink-gray-8">{{ person.full_name }}</span>
            <Dropdown v-if="details.can.share" :options="accessMenu(person)" align="end">
              <Button size="sm" variant="ghost" :label="person.write ? 'Can edit' : 'Can view'" icon-right="lucide-chevron-down" />
            </Dropdown>
            <span v-else class="text-sm text-ink-gray-6">{{ person.write ? 'Can edit' : 'Can view' }}</span>
          </li>
          <li v-if="!details.shared.length" class="pb-2 text-sm text-ink-gray-6">Not shared with anyone.</li>
        </ul>
        <div v-if="details.can.share" class="mt-2 flex items-end gap-2">
          <div class="min-w-0 flex-1"><LinkField v-model="shareUser" label="Share with" doctype="User" placeholder="Search a user…" /></div>
          <div class="w-28"><Select v-model="shareAccess" :options="ACCESS" /></div>
        </div>
      </section>

      <section class="py-5">
        <SectionHead title="Tags" :count="details.tags.length" />
        <div class="flex flex-wrap items-center gap-1.5">
          <Badge v-for="name in details.tags" :key="name" theme="gray" size="lg">
            {{ name }}
            <template v-if="details.can.write" #suffix>
              <button type="button" class="text-ink-gray-5 hover:text-ink-gray-8" :aria-label="`Remove tag ${name}`" @click="run(() => api.removeTag(planName, name))">
                <Icon name="close" :size="10" />
              </button>
            </template>
          </Badge>
          <span v-if="!details.tags.length && !details.can.write" class="text-sm text-ink-gray-6">No tags.</span>
          <form v-if="details.can.write" class="w-40" @submit.prevent="addTag">
            <TextInput v-model="tag" size="sm" variant="ghost" placeholder="Add a tag…" aria-label="Add a tag" />
          </form>
        </div>
      </section>

      <section class="pt-5">
        <SectionHead title="Attachments" :count="details.attachments.length">
          <Button v-if="details.can.write" size="sm" :loading="uploading" @click="picker.click()">
            <template #prefix><Icon name="plus" :size="12" /></template>
            Attach
          </Button>
          <input ref="picker" type="file" class="hidden" @change="upload" />
        </SectionHead>
        <ul class="flex flex-col">
          <li v-for="file in details.attachments" :key="file.name" class="group flex h-9 items-center gap-2.5 text-sm">
            <Icon name="paperclip" :size="14" class="shrink-0 text-ink-gray-5" />
            <a :href="file.file_url" target="_blank" class="flex-1 truncate text-ink-gray-8 hover:underline">{{ file.file_name }}</a>
            <Badge v-if="file.is_private" label="Private" theme="gray" />
            <span class="hidden text-sm text-ink-gray-6 sm:inline">{{ file.owner_full_name }} · {{ timeAgo(file.creation) }}</span>
            <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Remove ${file.file_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="removeFile(file)">
              <Icon name="trash" :size="13" />
            </Button>
          </li>
          <li v-if="!details.attachments.length" class="text-sm text-ink-gray-6">No attachments.</li>
        </ul>
      </section>
    </div>
  </div>
</template>

<script setup>
import { h, inject, onMounted, ref, watch } from 'vue'
import { Avatar, Badge, Button, Dropdown, Select, TextInput, toast } from 'frappe-ui'
import Icon from './Icon.vue'
import LinkField from './LinkField.vue'
import { api } from '../api'
import { fullDate, timeAgo } from '../format'
import { readError } from '../useWorkspace'

const { ws, planName } = inject('cp')

// a section title with its count, and room for an action on the right
const SectionHead = (props, { slots }) =>
  h('div', { class: 'mb-2 flex items-center gap-2' }, [
    h('h2', { class: 'text-base font-semibold text-ink-gray-9' }, props.title),
    props.count ? h('span', { class: 'text-sm text-ink-gray-5' }, props.count) : null,
    h('span', { class: 'flex-1' }),
    slots.default?.(),
  ])
SectionHead.props = ['title', 'count']

const details = ref(null)
const assignee = ref('')
const shareUser = ref('')
const ACCESS = [{ label: 'Can view', value: 'view' }, { label: 'Can edit', value: 'edit' }]
const shareAccess = ref('view')
const tag = ref('')
const picker = ref(null)
const uploading = ref(false)

async function run(request) {
  try {
    details.value = await request()
  } catch (err) {
    toast.error(readError(err))
  }
}

const load = () => run(() => api.getDetails(planName))

const accessMenu = (person) => [
  { label: 'Can view', icon: person.write ? null : 'lucide-check', onClick: () => person.write && run(() => api.shareWith(planName, person.user, false)) },
  { label: 'Can edit', icon: person.write ? 'lucide-check' : null, onClick: () => person.write || run(() => api.shareWith(planName, person.user, true)) },
  { label: 'Remove access', theme: 'red', icon: 'lucide-user-x', onClick: () => run(() => api.unshare(planName, person.user)) },
]

async function copyLink() {
  await navigator.clipboard.writeText(`${window.location.origin}/commercial-planning/plan/${encodeURIComponent(planName)}`)
  toast.success('Link copied')
}

watch(assignee, (user) => {
  if (!user) return
  run(() => api.assign(planName, user))
  assignee.value = ''
})

watch(shareUser, (user) => {
  if (!user) return
  run(() => api.shareWith(planName, user, shareAccess.value === 'edit'))
  shareUser.value = ''
})

async function addTag() {
  const value = tag.value.trim()
  if (!value) return
  tag.value = ''
  await run(() => api.addTag(planName, value))
}

async function upload(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    await api.upload(planName, file)
    await load()
  } catch (err) {
    toast.error(readError(err))
  } finally {
    uploading.value = false
  }
}

function removeFile(file) {
  if (window.confirm(`Remove ${file.file_name}?`)) run(() => api.removeAttachment(planName, file.name))
}

onMounted(load)
</script>
