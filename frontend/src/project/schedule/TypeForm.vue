<template>
  <!-- one activity type: in the schedule's dialog, and in the settings -->
  <form class="space-y-4" @submit.prevent="save">
    <div class="flex items-center gap-2">
      <IconField v-model="form.icon" fallback="lucide-calendar" v-model:color="form.color" />
      <TextInput v-model="form.label" class="min-w-0 flex-1" size="md" placeholder="Name, e.g. Setup" aria-label="Name" />
    </div>
    <FormControl v-model="form.duration" type="select" label="Usual length" :options="durations" />
    <div class="space-y-1.5">
      <p class="text-sm text-ink-gray-7">Fields</p>
      <div class="flex flex-wrap gap-x-5 gap-y-2">
        <Checkbox v-for="(label, field) in FIELDS" :key="field" :label="label" :model-value="!form.skips.includes(field)" @update:model-value="(on) => toggle(field, on)" />
      </div>
    </div>
    <p v-if="error" class="text-p-sm text-ink-red-5" role="alert">{{ error }}</p>
    <div class="flex items-center gap-2 pt-2">
      <slot />
      <Button type="button" class="ml-auto" label="Cancel" @click="emit('cancel')" />
      <Button type="submit" variant="solid" :loading="busy" :label="type ? 'Save' : 'Add'" />
    </div>
  </form>
</template>

<script setup>
import { defineAsyncComponent, reactive, ref } from 'vue'
import { Button, Checkbox, FormControl, TextInput } from 'frappe-ui'
import { api } from '../api'
import { errorText } from '../store'
import { formatDuration } from './state'

const IconField = defineAsyncComponent(() => import('../components/IconField.vue'))
const FIELDS = { party: 'Department', team: 'Team', remark: 'Remark' }

const props = defineProps({
  type: { type: Object, default: null }, // none: a new one
  project: { type: String, default: undefined }, // none: a type of all projects
})
const emit = defineEmits(['saved', 'cancel']) // saved: the types, and [old id, new id]

const { label, icon, color, duration, skips } = props.type ?? { label: '', icon: 'lucide-sparkles', color: '#3B82F6', duration: 60, skips: [] }
const form = reactive({ label, icon, color, duration, skips: [...skips] })
const error = ref('')
const busy = ref(false)
const durations = [15, 30, 45, 60, 90, 120, 180, 240, 480].map((minutes) => ({ label: formatDuration(minutes), value: minutes }))

const toggle = (field, on) => (form.skips = on ? form.skips.filter((name) => name !== field) : [...form.skips, field])

async function save() {
  const title = form.label.trim()
  if (!title) return (error.value = 'Give the type a name.')
  busy.value = true
  try {
    const types = await api.saveActivityType({ ...form, label: title, duration: Number(form.duration), project: props.project, name: props.type?.id })
    emit('saved', types, props.type && [props.type.id, types.find((type) => type.label === title && type.custom === props.type.custom).id])
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>
