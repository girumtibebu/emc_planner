<template>
  <div>
    <div v-if="!details" class="py-6 text-sm text-ink-gray-6">Loading…</div>

    <!-- the plan's record and files beside its activity; people are assigned from the header, links live in Documents -->
    <div v-else class="flex flex-col divide-y divide-outline-gray-1">
      <section class="pb-5">
        <h2 class="mb-3 text-base font-semibold text-ink-gray-9">Details</h2>
        <dl class="grid grid-cols-[88px_minmax(0,1fr)] items-center gap-x-3 gap-y-2.5 text-sm">
          <dt class="text-ink-gray-6">Plan</dt>
          <dd class="font-mono text-ink-gray-8">{{ planName }}</dd>
          <dt class="text-ink-gray-6">Stage</dt>
          <dd class="flex gap-1.5">
            <Badge :label="ws.plan.current_stage" theme="blue" />
            <Badge :label="ws.plan.status" theme="gray" />
          </dd>
          <dt class="text-ink-gray-6">Owner</dt>
          <dd>
            <!-- the Combobox sizes to its text: stretch it to the column -->
            <div v-if="details.can.write" class="[&_.relative.inline-flex]:w-full">
              <Combobox :model-value="details.owner?.user || null" :options="userOptions" placeholder="Choose an owner…" open-on-focus open-on-click @update:model-value="setOwner" />
            </div>
            <span v-else class="text-ink-gray-8">{{ details.owner?.full_name || '—' }}</span>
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

      <section class="pt-5">
        <div class="mb-2 flex items-center gap-2">
          <h2 class="text-base font-semibold text-ink-gray-9">Attachments</h2>
          <span v-if="details.attachments.length" class="text-sm text-ink-gray-5">{{ details.attachments.length }}</span>
          <span class="flex-1" />
          <Button v-if="details.can.write" size="sm" variant="ghost" icon-left="lucide-plus" label="Attach" :loading="uploading" @click="picker.click()" />
          <input ref="picker" type="file" class="hidden" @change="upload" />
        </div>
        <ul class="flex flex-col">
          <li v-for="file in details.attachments" :key="file.name" class="group flex h-9 items-center gap-2.5 text-sm">
            <span class="lucide-paperclip size-3.5 shrink-0 text-ink-gray-5" />
            <a :href="file.file_url" target="_blank" class="flex-1 truncate text-ink-gray-8 hover:underline" :title="`${file.owner_full_name} · ${timeAgo(file.creation)}`">{{ file.file_name }}</a>
            <Badge v-if="file.is_private" label="Private" theme="gray" />
            <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Remove ${file.file_name}`" class="opacity-0 group-hover:opacity-100 focus:opacity-100" @click="removeFile(file)">
              <span class="lucide-trash-2 size-3.5" />
            </Button>
          </li>
          <li v-if="!details.attachments.length" class="text-sm text-ink-gray-6">No attachments.</li>
        </ul>
      </section>
    </div>
  </div>
</template>

<script setup>
import { inject, onMounted, ref } from 'vue'
import { Avatar, Badge, Button, Combobox, toast } from 'frappe-ui'
import { api } from '../api'
import { details, loadDetails, loadUsers, runDetails, userOptions } from '../details'
import { fullDate, timeAgo } from '../format'
import { readError } from '../useWorkspace'

const { ws, planName } = inject('cp')
const picker = ref(null)
const uploading = ref(false)

// the owner is assigned the plan, so the header's avatars follow
const setOwner = (user) => runDetails(() => api.setOwner(planName, user))

async function upload(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    await api.upload(planName, file)
    await loadDetails(planName)
  } catch (err) {
    toast.error(readError(err))
  } finally {
    uploading.value = false
  }
}

function removeFile(file) {
  if (window.confirm(`Remove ${file.file_name}?`)) runDetails(() => api.removeAttachment(planName, file.name))
}

onMounted(() => {
  loadDetails(planName)
  loadUsers()
})
</script>
