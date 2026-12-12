<template>
  <!-- who works on the plan, as in Frappe CRM's header: their avatars, or Assign; both open the dialog -->
  <div v-if="details">
    <Button variant="ghost" size="sm" :aria-label="label" :title="label" @click="open = true">
      <span v-if="people.length" class="flex items-center">
        <span class="flex -space-x-1.5">
          <Avatar v-for="person in people.slice(0, 3)" :key="person.name" :label="person.full_name" size="sm" class="ring-2 ring-surface-base" />
        </span>
        <span v-if="people.length > 3" class="ml-1 text-xs text-ink-gray-6">+{{ people.length - 3 }}</span>
      </span>
      <span v-else class="flex items-center gap-1.5 text-ink-gray-6"><span class="lucide-user-plus size-3.5" />Assign</span>
    </Button>

    <Dialog v-model="open" :options="{ title: 'Assign to', size: 'md' }">
      <template #body-content>
        <div class="flex flex-col gap-3">
          <LinkField v-if="details.can.write" v-model="adding" doctype="User" placeholder="Search a user…" />
          <ul class="flex flex-col">
            <li v-for="person in people" :key="person.name" class="flex h-10 items-center gap-2.5 text-base">
              <Avatar :label="person.full_name" size="sm" />
              <span class="flex-1 truncate text-ink-gray-8">{{ person.full_name }}</span>
              <Badge v-if="person.allocated_to === details.owner?.user" label="Owner" theme="gray" />
              <Button v-if="details.can.write" variant="ghost" size="sm" :aria-label="`Unassign ${person.full_name}`" @click="runDetails(() => api.unassign(planName, person.allocated_to))">
                <span class="lucide-x size-3.5" />
              </Button>
            </li>
            <li v-if="!people.length" class="text-base text-ink-gray-6">No one is assigned.</li>
          </ul>
          <p class="text-sm text-ink-gray-6">Each person gets a ToDo and a notification. The plan's owner is assigned when set.</p>
        </div>
      </template>
    </Dialog>
  </div>
</template>

<script setup>
import { computed, inject, onMounted, ref, watch } from 'vue'
import { Avatar, Badge, Button, Dialog } from 'frappe-ui'
import LinkField from './LinkField.vue'
import { api } from '../api'
import { details, loadDetails, runDetails } from '../details'

const { planName } = inject('cp')
const open = ref(false)
const adding = ref('')
const people = computed(() => details.value?.assignees || [])
const label = computed(() => (people.value.length ? `Assigned to ${people.value.map((p) => p.full_name).join(', ')}` : 'Assign this plan'))

watch(adding, (user) => {
  if (!user) return
  runDetails(() => api.assign(planName, user))
  adding.value = ''
})

onMounted(() => loadDetails(planName))
</script>
