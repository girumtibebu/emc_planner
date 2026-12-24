<template>
  <!-- Print preview: the site's own print formats and letterheads. Print works in any browser; a PDF needs the server's engine. -->
  <Dialog :model-value="modelValue" :options="{ title: 'Print preview', size: '5xl' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div class="flex flex-col gap-3">
        <div class="flex flex-wrap items-end gap-3">
          <label class="flex w-full flex-col gap-1.5 text-sm text-ink-gray-6 sm:w-52">
            Print format
            <Select v-model="format" size="sm" :options="formats" :disabled="!options" @update:model-value="load" />
          </label>
          <label class="flex w-full flex-col gap-1.5 text-sm text-ink-gray-6 sm:w-52">
            Letterhead
            <Select v-model="letterhead" size="sm" :options="letterheads" :disabled="!options" @update:model-value="load" />
          </label>
          <Button v-if="options?.can_design" size="sm" variant="ghost" icon-left="lucide-pencil" label="Manage formats" @click="manageFormats" />
          <div class="ml-auto flex gap-2">
            <Button size="sm" icon-left="lucide-printer" label="Print" :disabled="!html || loading" @click="print" />
            <Button size="sm" variant="solid" icon-left="lucide-file-down" label="Download PDF" :disabled="!html || loading" :loading="exporting" @click="download" />
          </div>
        </div>
        <div class="relative h-[65vh] overflow-hidden rounded-lg border border-outline-gray-2 bg-surface-gray-2">
          <iframe v-if="html" ref="frame" :srcdoc="html" title="Print preview" class="h-full w-full" />
          <div v-if="loading" class="absolute inset-0 flex items-center justify-center bg-surface-gray-2/70"><LoadingIndicator class="size-5" /></div>
          <div v-else-if="error" class="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-sm text-ink-gray-7">
            {{ error }}
            <Button size="sm" label="Try again" @click="options ? load() : open()" />
          </div>
        </div>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Dialog, LoadingIndicator, Select, toast } from 'frappe-ui'
import { api } from '../api'
import { ctx, errorText, fail } from '../store'

const props = defineProps({
  modelValue: Boolean,
  source: { type: String, default: 'Page' },
  sourceName: { type: String, default: '' },
  // Page only: the page names to print. Empty prints every page.
  pages: { type: Array, default: () => [] },
  // View only: its layout, filters, grouping and columns as they are on screen, saved or not
  view: { type: Function, default: null },
})
const emit = defineEmits(['update:modelValue'])

const NONE = 'No letterhead'
const options = ref(null)
const format = ref('')
const letterhead = ref(NONE)
const html = ref('')
const error = ref('')
const loading = ref(false)
const exporting = ref(false)
const frame = ref(null)
let request = 0

const asOptions = (names) => names.map((name) => ({ label: name, value: name }))
const formats = computed(() => asOptions(options.value?.formats || []))
const letterheads = computed(() => asOptions([NONE, ...(options.value?.letterheads || [])]))
const args = () => ({
  project: ctx.project.name,
  pages: JSON.stringify(props.pages),
  all_pages: props.source === 'Page' && !props.pages.length ? 1 : 0,
  source: props.source,
  source_name: props.sourceName,
  view_config: props.view ? JSON.stringify(props.view()) : null,
  print_format: format.value,
  letterhead: letterhead.value === NONE ? '' : letterhead.value,
})

async function open() {
  options.value = null
  html.value = error.value = ''
  loading.value = true
  try {
    const found = await api.printOptions(ctx.project.name, props.source, props.view?.().layout)
    options.value = found
    format.value = found.format
    letterhead.value = found.letterhead || NONE
    await load()
  } catch (err) {
    error.value = errorText(err)
    loading.value = false
  }
}

async function load() {
  const mine = ++request
  loading.value = true
  error.value = ''
  try {
    const found = await api.printPreview(args())
    // Frappe's own Print / Get PDF banner: the buttons above replace it
    if (mine === request) html.value = `${found}<style>.action-banner{display:none!important}</style>`
  } catch (err) {
    if (mine !== request) return
    html.value = ''
    error.value = errorText(err)
  } finally {
    if (mine === request) loading.value = false
  }
}

function print() {
  frame.value.contentWindow.focus()
  frame.value.contentWindow.print()
}

async function download() {
  exporting.value = true
  try {
    const { blob, filename } = await api.exportPdf(args())
    const url = URL.createObjectURL(blob)
    Object.assign(document.createElement('a'), { href: url, download: filename }).click()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
    toast.success('PDF downloaded')
  } catch (err) {
    fail(err)
  } finally {
    exporting.value = false
  }
}

function manageFormats() {
  window.open(`/app/print-format?doc_type=${encodeURIComponent(options.value.doctype)}`, '_blank')
}

watch(() => props.modelValue, (shown) => shown && open(), { immediate: true })
</script>
