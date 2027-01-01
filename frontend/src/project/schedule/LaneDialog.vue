<template>
  <Dialog v-model="open" :options="{ title: 'Add to the schedule' }">
    <template #body-content>
      <form v-if="state.laneDialog" class="space-y-4" @submit.prevent="save">
        <PartyFields v-model="state.laneDialog" />
        <div class="flex justify-end gap-2 pt-2">
          <Button type="button" label="Cancel" @click="open = false" />
          <Button type="submit" variant="solid" label="Add" :disabled="!state.laneDialog.party" />
        </div>
      </form>
    </template>
  </Dialog>
</template>

<script setup>
import { computed } from 'vue'
import { Button, Dialog } from 'frappe-ui'
import { state, addLane } from './state'
import PartyFields from './PartyFields.vue'

const open = computed({ get: () => Boolean(state.laneDialog), set: (value) => !value && (state.laneDialog = null) })

function save() {
  const { kind, party } = state.laneDialog
  if (!party.trim()) return
  addLane({ kind, party: party.trim() })
  open.value = false
}
</script>
