<template>
  <PageFrame subtitle="Discuss this plan, follow what changed, and see who works on it.">
    <div class="flex flex-col gap-8 lg:flex-row lg:items-start">
    <div class="flex min-w-0 max-w-3xl flex-1 flex-col gap-7 pb-8">

      <!-- Comments: the composer; the posts themselves sit in the timeline, as in Desk -->
      <section>
        <h2 class="mb-3 flex items-baseline gap-1.5 text-base font-semibold text-ink-gray-9">
          Comments
          <span v-if="comments.length" class="text-sm font-normal text-ink-gray-6">({{ comments.length }})</span>
        </h2>

        <div class="flex items-start gap-3">
          <Avatar :label="me.full_name || me.user || ''" size="md" />
          <div class="min-w-0 flex-1">
            <textarea
              v-model="draft"
              :rows="draft.includes('\n') ? 3 : 1"
              class="block w-full resize-none rounded-md border-0 bg-surface-gray-2 px-3 py-2 text-sm text-ink-gray-9 placeholder:text-ink-gray-6 focus:bg-surface-base focus:ring-1 focus:ring-outline-gray-3 focus:outline-none"
              placeholder="Type a reply / comment"
              @keydown.ctrl.enter.prevent="post"
              @keydown.meta.enter.prevent="post"
            />
            <div v-if="draft.trim()" class="mt-2 flex justify-end">
              <Button variant="solid" size="sm" :loading="posting" @click="post">Comment</Button>
            </div>
          </div>
        </div>
      </section>

      <!-- Activity: one rail with comments and changes, newest first -->
      <section>
        <div class="mb-4 flex items-center justify-between">
          <h2 class="text-base font-semibold text-ink-gray-9">Activity</h2>
          <select v-model="scope" class="rounded-md border border-outline-gray-2 bg-surface-base px-2 py-1 text-sm text-ink-gray-7" @change="load">
            <option value="">Whole plan</option>
            <option v-for="ver in ws.versions" :key="ver.name" :value="ver.name">V{{ ver.version_no }} {{ ver.version_name }}</option>
          </select>
        </div>

        <div v-if="failure" class="text-sm text-ink-red-6">{{ failure }}</div>
        <p v-else-if="!timeline.length && !loading" class="text-sm text-ink-gray-6">No activity yet.</p>

        <ol v-else class="flex flex-col">
          <li v-for="(item, index) in timeline" :key="item.id" class="relative pb-5 pl-10">
            <div v-if="index < timeline.length - 1" class="absolute bottom-0 left-[13px] top-7 w-px bg-outline-gray-2" />

            <!-- a comment: a speech bubble on the rail, then the post as a card -->
            <template v-if="item.type === 'comment'">
              <span class="absolute left-0 top-0 flex size-7 items-center justify-center rounded-full border border-outline-gray-2 bg-surface-base text-ink-gray-6">
                <Icon name="message" :size="13" />
              </span>
              <div class="group rounded-lg border border-outline-gray-2 bg-surface-base">
                <div class="flex items-center gap-2 px-3 py-2 text-sm">
                  <Avatar :label="item.owner_full_name" size="sm" />
                  <span class="font-medium text-ink-gray-9">{{ whoOf(item) }}</span>
                  <span class="text-ink-gray-6">commented</span>
                  <span class="text-ink-gray-6" :title="fullDate(item.creation)">· {{ timeAgo(item.creation) }}</span>
                  <button
                    v-if="item.mine"
                    class="ml-auto text-ink-gray-5 opacity-0 hover:text-ink-red-6 group-hover:opacity-100 focus:opacity-100"
                    title="Delete comment"
                    @click="remove(item)"
                  >
                    <Icon name="trash" :size="13" />
                  </button>
                </div>
                <div class="border-t border-outline-gray-2 px-3 py-2.5 text-sm leading-relaxed text-ink-gray-8" v-html="item.summary" />
              </div>
            </template>

            <!-- a change: a dot on the rail and one line of text -->
            <template v-else>
              <span class="absolute left-[11px] top-[9px] size-1.5 rounded-full bg-ink-gray-7" />
              <div class="text-sm leading-relaxed text-ink-gray-6">
                <span class="font-medium text-ink-gray-9">{{ whoOf(item) }}</span>
                <span v-if="item.version" class="ml-1.5 rounded bg-surface-gray-2 px-1.5 text-2xs text-ink-gray-6">{{ item.version }}</span>
                <span v-if="item.html" class="ml-1" v-html="item.summary" />
                <span v-else class="ml-1">{{ item.summary }}</span>
                <span class="ml-1 text-ink-gray-6" :title="fullDate(item.creation)">· {{ timeAgo(item.creation) }}</span>
              </div>
              <div v-if="item.detail" class="mt-0.5 text-xs italic text-ink-gray-6">“{{ item.detail }}”</div>

              <template v-if="item.changes?.length > 1 || (item.changes?.length === 1 && expanded.has(item.id))">
                <button class="mt-1 text-xs text-ink-blue-6 hover:underline" @click="toggle(item.id)">
                  {{ expanded.has(item.id) ? 'Hide changes' : `View ${item.changes.length} changes` }}
                </button>
                <ul v-if="expanded.has(item.id)" class="mt-1.5 rounded-md border border-outline-gray-2 bg-surface-gray-1 px-3 py-2 font-mono text-2xs leading-relaxed text-ink-gray-7">
                  <li v-for="(line, i) in item.changes" :key="i">{{ line }}</li>
                </ul>
              </template>
            </template>
          </li>
        </ol>
      </section>
    </div>
    <aside class="border-t border-outline-gray-2 pt-6 lg:sticky lg:top-0 lg:w-80 lg:shrink-0 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
      <PlanDetailsPanel />
    </aside>
    </div>
  </PageFrame>
</template>

<script setup>
import PageFrame from '../components/PageFrame.vue'
import Icon from '../components/Icon.vue'
import PlanDetailsPanel from '../components/PlanDetailsPanel.vue'
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { Avatar, Button, toast } from 'frappe-ui'
import { api } from '../api'
import { fullDate, timeAgo } from '../format'
import { readError } from '../useWorkspace'
import { toggled } from '../sets'

const { ws, planName } = inject('cp')

const me = ref({})
const comments = ref([])
const events = ref([])
const scope = ref('')
const draft = ref('')
const posting = ref(false)
const loading = ref(true)
const failure = ref('')
const expanded = ref(new Set())
let timer

/** Comments and changes on one rail, newest first. A comment is shaped like the other entries, with its text. */
const timeline = computed(() => {
  const posts = comments.value.map((c) => ({
    id: `comment:${c.name}`,
    type: 'comment',
    name: c.name,
    owner: c.owner,
    owner_full_name: c.owner_full_name,
    creation: c.creation,
    ts: c.ts,
    summary: c.content,
    mine: c.mine,
  }))
  const changes = events.value.filter((event) => event.type !== 'comment')
  return [...posts, ...changes].sort((a, b) => b.ts - a.ts)
})

const whoOf = (item) => (item.owner === me.value.user ? 'You' : item.owner_full_name)

async function load() {
  failure.value = ''
  try {
    const [list, feed] = await Promise.all([api.getComments(planName), api.getActivity(planName, scope.value)])
    comments.value = list
    events.value = feed
  } catch (err) {
    failure.value = err?.messages?.[0] || err?.message || 'Could not load activity'
  } finally {
    loading.value = false
  }
}

async function post() {
  if (!draft.value.trim() || posting.value) return
  posting.value = true
  try {
    await api.addComment(planName, draft.value)
    draft.value = ''
    await load()
  } catch (err) {
    toast.error(readError(err))
  } finally {
    posting.value = false
  }
}

async function remove(item) {
  if (!window.confirm('Delete this comment?')) return
  try {
    await api.deleteComment(planName, item.name)
    await load()
  } catch (err) {
    toast.error(readError(err))
  }
}

const toggle = (id) => {
  expanded.value = toggled(expanded.value, id)
}

onMounted(async () => {
  me.value = await api.me().catch(() => ({}))
  load()
  timer = setInterval(load, 30000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
