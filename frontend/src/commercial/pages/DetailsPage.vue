<template>
  <PageFrame>
    <div v-if="!details" class="p-10 text-center text-sm text-ink-gray-6">Loading…</div>

    <!-- one column of plain sections, as on a frappe-ui side panel; links and documents live in the Documents tab -->
    <div v-else class="mx-auto flex w-full max-w-3xl flex-col divide-y divide-outline-gray-1">
      <section class="pb-6">
        <h2 class="mb-3 text-base font-semibold text-ink-gray-9">About</h2>
        <dl class="grid grid-cols-[140px_1fr] items-center gap-x-4 gap-y-3 text-base">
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

      <section class="py-6">
        <SectionHead title="Assigned to" :count="details.assignees.length" />
        <ul class="flex flex-col">
          <li v-for="person in details.assignees" :key="person.name" class="group flex h-10 items-center gap-2.5 text-base">
            <Avatar :label="person.full_name" size="sm" />
            <span class="flex-1 truncate text-ink-gray-8">{{ person.full_name }}</span>
            <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Unassign ${person.full_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="run(() => api.unassign(planName, person.allocated_to))">
              <Icon name="close" :size="12" />
            </Button>
          </li>
          <li v-if="!details.assignees.length" class="pb-2 text-base text-ink-gray-6">Not assigned to anyone.</li>
        </ul>
        <div v-if="details.can.write" class="mt-2 max-w-sm"><LinkField v-model="assignee" label="Assign to" doctype="User" placeholder="Search a user…" /></div>
      </section>

      <section class="py-6">
        <SectionHead title="Shared with" :count="details.shared.length" />
        <ul class="flex flex-col">
          <li v-for="person in details.shared" :key="person.user" class="group flex h-10 items-center gap-2.5 text-base">
            <Avatar :label="person.full_name" size="sm" />
            <span class="flex-1 truncate text-ink-gray-8">{{ person.full_name }}</span>
            <Badge :label="person.write ? 'Can edit' : 'Can view'" theme="gray" />
            <Button v-if="details.can.share" variant="ghost" size="sm" :aria-label="`Stop sharing with ${person.full_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="run(() => api.unshare(planName, person.user))">
              <Icon name="close" :size="12" />
            </Button>
          </li>
          <li v-if="!details.shared.length" class="pb-2 text-base text-ink-gray-6">Not shared with anyone.</li>
        </ul>
        <div v-if="details.can.share" class="mt-2 flex max-w-md items-end gap-3">
          <div class="flex-1"><LinkField v-model="shareUser" label="Share with" doctype="User" placeholder="Search a user…" /></div>
          <div class="flex h-7 items-center"><Checkbox v-model="shareWrite" label="Can edit" /></div>
        </div>
      </section>

      <section class="py-6">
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
          <span v-if="!details.tags.length && !details.can.write" class="text-base text-ink-gray-6">No tags.</span>
          <form v-if="details.can.write" class="w-40" @submit.prevent="addTag">
            <TextInput v-model="tag" size="sm" variant="ghost" placeholder="Add a tag…" aria-label="Add a tag" />
          </form>
        </div>
      </section>

      <section class="pt-6">
        <SectionHead title="Attachments" :count="details.attachments.length">
          <Button v-if="details.can.write" size="sm" :loading="uploading" @click="picker.click()">
            <template #prefix><Icon name="plus" :size="12" /></template>
            Attach
          </Button>
          <input ref="picker" type="file" class="hidden" @change="upload" />
        </SectionHead>
        <ul class="flex flex-col">
          <li v-for="file in details.attachments" :key="file.name" class="group flex h-10 items-center gap-2.5 text-base">
            <Icon name="paperclip" :size="14" class="shrink-0 text-ink-gray-5" />
            <a :href="file.file_url" target="_blank" class="flex-1 truncate text-ink-gray-8 hover:underline">{{ file.file_name }}</a>
            <Badge v-if="file.is_private" label="Private" theme="gray" />
            <span class="hidden text-sm text-ink-gray-6 sm:inline">{{ file.owner_full_name }} · {{ timeAgo(file.creation) }}</span>
            <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Remove ${file.file_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="removeFile(file)">
              <Icon name="trash" :size="13" />
            </Button>
          </li>
          <li v-if="!details.attachments.length" class="text-base text-ink-gray-6">No attachments.</li>
        </ul>
      </section>
    </div>
  </PageFrame>
</template>

<script setup>
import PageFrame from '../components/PageFrame.vue'
import { h, inject, onMounted, ref, watch } from 'vue'
import { Avatar, Badge, Button, Checkbox, TextInput, toast } from 'frappe-ui'
import Icon from '../components/Icon.vue'
import LinkField from '../components/LinkField.vue'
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
const shareWrite = ref(false)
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

watch(assignee, (user) => {
  if (!user) return
  run(() => api.assign(planName, user))
  assignee.value = ''
})

watch(shareUser, (user) => {
  if (!user) return
  run(() => api.shareWith(planName, user, shareWrite.value))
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
