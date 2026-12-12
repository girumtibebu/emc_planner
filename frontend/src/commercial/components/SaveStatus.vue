<template>
  <!-- edits save as you type: say so only while it happens -->
  <span v-if="saving" class="flex items-center gap-1.5 text-sm text-ink-gray-6" role="status">
    <span class="lucide-loader-circle size-3.5 animate-spin" />
    <span class="max-sm:sr-only">Saving…</span>
  </span>
</template>

<script setup>
import { inject, onBeforeUnmount, onMounted } from 'vue'
import { toast } from 'frappe-ui'

const { saving, flush } = inject('cp')

// Ctrl+S: wait for pending edits (and keep the browser's own Save page dialog away)
async function onKey(event) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    await flush()
    toast.success('All changes saved')
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>
