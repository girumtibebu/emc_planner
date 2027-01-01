<template>
  <Dialog v-model="open" :options="{ title: form?.id ? 'Edit activity' : 'New activity' }">
    <template #body-content>
      <form v-if="form" class="space-y-4" @submit.prevent="save">
        <FormControl v-model="form.type" type="select" label="Activity type" :options="types" />
        <FormControl v-model="form.detail" type="textarea" :rows="2" label="Activity" placeholder="What happens" />
        <PartyFields v-if="shown('party')" v-model="state.dialog" />
        <template v-if="shown('team')">
          <div v-if="form.kind === 'Internal' || !shown('party')" class="flex flex-col gap-1.5">
            <span class="text-sm text-ink-gray-7">Assigned team</span>
            <Picker v-model="form.team" multiple :options="teamOptions(form.party)" label="Employee">
              <button type="button" class="min-h-7 w-full rounded-md bg-surface-gray-2 px-2 py-1 text-left text-base hover:bg-surface-gray-3" :class="form.team.length ? 'text-ink-gray-8' : 'text-ink-gray-4'">{{ teamLabel(form) || 'Pick people' }}</button>
            </Picker>
          </div>
          <FormControl v-else v-model="form.contact" label="Assigned person" placeholder="Name, phone" />
        </template>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="flex flex-col gap-1.5 text-sm text-ink-gray-7">From<DateTimePicker v-model="form.from" format="DD MMM YYYY, HH:mm" /></label>
          <label class="flex flex-col gap-1.5 text-sm text-ink-gray-7">To<DateTimePicker v-model="form.to" format="DD MMM YYYY, HH:mm" /></label>
        </div>
        <FormControl v-if="shown('remark')" v-model="form.remark" label="Remark" />
        <p v-if="error" class="text-p-sm text-ink-red-5" role="alert">{{ error }}</p>
        <div class="flex items-center gap-2 pt-2">
          <Button v-if="form.id" type="button" theme="red" variant="subtle" label="Delete" @click="remove" />
          <Button v-if="form.id && form.from" type="button" variant="subtle" label="Unschedule" @click="clearTime" />
          <Button type="button" class="ml-auto" label="Cancel" @click="open = false" />
          <Button type="submit" variant="solid" :label="form.id ? 'Save' : 'Add'" />
        </div>
      </form>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, DateTimePicker, Dialog, FormControl } from 'frappe-ui'
import { state, findActivity, skipsOf, uses, teamLabel, teamOptions, addActivity, updateActivity, removeActivity, unschedule } from './state'
import PartyFields from './PartyFields.vue'
import Picker from '../components/Picker.vue'

const form = computed(() => state.dialog)
const open = computed({ get: () => Boolean(state.dialog), set: (value) => !value && (state.dialog = null) })
const error = ref('')
watch(open, () => (error.value = ''))

const types = computed(() => [{ label: 'Pick a type', value: '' }, ...state.types.map((type) => ({ label: type.label, value: type.id }))])
// what a new type does not need is hidden here and emptied on save
const shown = (field) => {
  const before = findActivity(form.value.id)
  return before?.type === form.value.type ? uses(before, field) : !skipsOf(form.value.type).includes(field)
}
const stamp = (value) => (value ? String(value).replace('T', ' ').slice(0, 16) : '')

function save() {
  const { id, ...fields } = { ...form.value, party: (form.value.party || '').trim(), from: stamp(form.value.from), to: stamp(form.value.to) }
  if (!fields.type && !fields.detail.trim()) return (error.value = 'Pick a type or write the activity.')
  if (!fields.from !== !fields.to) return (error.value = 'Fill in both the start and the end, or neither.')
  if (fields.from && fields.to && fields.to <= fields.from) return (error.value = 'The end must be after the start.')
  if (id) updateActivity(id, fields)
  else state.selectedId = addActivity(fields).id
  open.value = false
}

function remove() {
  removeActivity(form.value.id)
  open.value = false
}

function clearTime() {
  unschedule(form.value.id)
  open.value = false
}
</script>
