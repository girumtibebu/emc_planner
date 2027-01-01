<template>
  <!-- the project's own activity types; the settings have the app's too -->
  <Dialog v-model="open" :options="{ title: type ? 'Edit activity type' : 'New activity type' }">
    <template #body-content>
      <TypeForm :type="type" :project="project" @saved="saved" @cancel="open = false">
        <Button v-if="type?.can_delete" type="button" theme="red" variant="subtle" label="Delete" :disabled="usage > 0" :title="usage ? `Used by ${usage} ${usage === 1 ? 'activity' : 'activities'}` : ''" @click="remove" />
      </TypeForm>
    </template>
  </Dialog>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Button, Dialog } from 'frappe-ui'
import { api } from '../api'
import { fail } from '../store'
import TypeForm from './TypeForm.vue'
import { state, findType, setTypes, typeUsage } from './state'

const project = useRoute().params.project
const open = computed({ get: () => Boolean(state.typeDialog), set: (value) => !value && (state.typeDialog = null) })
const type = computed(() => findType(state.typeDialog?.id))
const usage = computed(() => (type.value ? typeUsage(type.value.id) : 0))

function saved(types, renamed) {
  open.value = false
  setTypes(types, renamed)
}

async function remove() {
  try {
    saved(await api.deleteActivityType(type.value.id, project))
  } catch (err) {
    fail(err)
  }
}
</script>
