<template>
  <!-- Share: a private link for people with access, a public link that expires, or a PDF -->
  <Dialog :model-value="modelValue" :options="{ title: 'Share' }" @update:model-value="(v) => emit('update:modelValue', v)">
    <template #body-content>
      <div class="flex flex-col gap-5">
        <section class="flex flex-col gap-2">
          <TabButtons v-model="access" :options="ACCESS" class="self-start" />
          <p class="text-sm text-ink-gray-6">{{ ACCESS_TEXT[access] }}</p>
          <div v-if="access === 'private'" class="flex gap-2">
            <TextInput :model-value="teamUrl" readonly size="sm" class="flex-1" aria-label="Private link" />
            <Button label="Copy" @click="copy(teamUrl)" />
          </div>
        </section>

        <section v-if="isPage" class="flex flex-col gap-3 border-t border-outline-gray-1 pt-4">
          <div class="text-sm font-medium text-ink-gray-8">{{ access === 'public' ? 'Pages to share' : 'Pages to export' }}</div>
          <Checkbox v-model="allPages" label="All pages" />
          <div v-if="!allPages" class="grid max-h-40 grid-cols-2 gap-x-4 gap-y-1 overflow-y-auto">
            <Checkbox
              v-for="p in ctx.pages"
              :key="p.name"
              :model-value="picked.includes(p.name)"
              :label="p.title"
              @update:model-value="(v) => togglePage(p.name, v)"
            />
          </div>
        </section>

        <section v-if="access === 'public'" class="flex flex-col gap-2" :class="isPage && 'border-t border-outline-gray-1 pt-4'">
          <div class="flex items-end gap-2">
            <TextInput v-model="days" type="number" size="sm" placeholder="Days" aria-label="Days until the link expires" class="w-28" />
            <span class="pb-1.5 text-sm text-ink-gray-6">days</span>
            <Button variant="solid" label="Create link" :loading="busy" @click="createPublic" />
          </div>
          <div v-for="link in links" :key="link.name" class="flex items-center gap-2 text-sm">
            <span class="min-w-0 flex-1 truncate text-ink-gray-7">{{ link.url }}</span>
            <span class="shrink-0 text-ink-gray-6">{{ link.revoked ? 'Revoked' : link.expires_on ? `until ${link.expires_on}` : '' }}</span>
            <Button v-if="!link.revoked" size="sm" variant="ghost" label="Copy" @click="copy(absolute(link.url))" />
            <Button v-if="!link.revoked" size="sm" variant="ghost" label="Revoke" @click="revoke(link)" />
          </div>
        </section>

        <section class="flex flex-col gap-2 border-t border-outline-gray-1 pt-4">
          <div class="text-sm font-medium text-ink-gray-8">Export</div>
          <div>
            <Button icon-left="lucide-printer" label="Print or export PDF" @click="openPrint" />
          </div>
        </section>
      </div>
    </template>
  </Dialog>
  <PrintDialog v-model="printOpen" :source="source" :source-name="sourceName" :pages="chosenPages()" :view="view" />
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Checkbox, Dialog, TabButtons, TextInput, toast } from 'frappe-ui'
import { api } from '../api'
import { ctx, fail } from '../store'
import PrintDialog from './PrintDialog.vue'

const props = defineProps({
  modelValue: Boolean,
  source: { type: String, default: 'Page' },
  sourceName: { type: String, default: '' },
  page: { type: String, default: '' }, // the open page: the only one ticked at first
  // View only: its layout, filters, grouping and columns as they are on screen, saved or not
  view: { type: Function, default: null },
})
const emit = defineEmits(['update:modelValue'])

const ACCESS = [
  { label: 'Private', value: 'private', iconLeft: 'lucide-lock' },
  { label: 'Public', value: 'public', iconLeft: 'lucide-globe' },
]
const ACCESS_TEXT = {
  private: 'Only people with access to this project can open it, after they sign in.',
  public: 'Anyone with the link can view it without signing in, until it expires.',
}

const route = useRoute()
const router = useRouter()
const access = ref('private')
const allPages = ref(false)
const picked = reactive([])
const days = ref('30')
const links = ref([])
const busy = ref(false)
const printOpen = ref(false)

// this screen: a view is named in the query, and an open task is not part of the link
const teamUrl = computed(() => props.source === 'Schedule' ? absolute(`/schedule-view/${props.sourceName}`) : absolute(router.resolve({ path: route.path, query: route.query.view ? { view: route.query.view } : {} }).href))
const isPage = computed(() => props.source === 'Page')
const absolute = (url) => `${window.location.origin}${url}`

function togglePage(name, on) {
  const i = picked.indexOf(name)
  if (on && i < 0) picked.push(name)
  if (!on && i >= 0) picked.splice(i, 1)
}

function chosenPages() {
  return allPages.value ? [] : [...picked]
}

async function loadLinks() {
  try {
    links.value = await api.listShares(ctx.project.name)
  } catch (err) {
    fail(err)
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    access.value = 'private'
    allPages.value = !isPage.value // a view or datasheet has no pages to choose
    picked.splice(0, picked.length, ...(props.page ? [props.page] : []))
    loadLinks()
  },
)

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    toast.success('Copied')
  } catch (err) {
    fail(err)
  }
}

async function createPublic() {
  const n = Number(days.value)
  if (!n || n < 1) return toast.error('Set how many days the link lasts')
  if (!allPages.value && !picked.length) return toast.error('Choose the pages to share')
  busy.value = true
  try {
    const made = await api.createShare(ctx.project.name, 'Public link', JSON.stringify(chosenPages()), allPages.value, n, props.source, props.sourceName)
    await copy(absolute(made.url))
    await loadLinks()
  } catch (err) {
    fail(err)
  } finally {
    busy.value = false
  }
}

async function revoke(link) {
  try {
    await api.revokeShare(link.name)
    await loadLinks()
  } catch (err) {
    fail(err)
  }
}

function openPrint() {
  if (!allPages.value && !picked.length) return toast.error('Choose the pages to export')
  emit('update:modelValue', false)
  printOpen.value = true
}
</script>
