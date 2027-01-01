<template>
  <!-- a text editor. The note is kept as Markdown, so typing or pasting # heading, - list and **bold** works too -->
  <Editor v-model="note" format="markdown" :extensions="EXTENSIONS" :editable="editable" placeholder="Anything the team should know…" @change="emit('change')">
    <div class="overflow-hidden rounded-lg border border-outline-gray-2 focus-within:border-outline-gray-4">
      <EditorFixedMenu v-if="editable" :items="MENU" class="overflow-x-auto border-b border-outline-gray-1 px-2 py-1" />
      <EditorContent class="prose-sm px-3 py-2" :class="editable && 'min-h-40'" aria-label="Note" />
    </div>
  </Editor>
</template>

<script setup>
import {
  Bold, BulletList, ContentPaste, Editor, EditorFixedMenu, EditorContent, H2, H3, InsertLink, Italic, Link, Markdown, OrderedList, Placeholder, StarterKit, Strike, TaskItem, TaskList,
} from 'frappe-ui/editor'

const note = defineModel({ type: String, default: '' })
defineProps({ editable: Boolean })
const emit = defineEmits(['change'])

const EXTENSIONS = [
  StarterKit.configure({ underline: false }), // Markdown has no underline
  Link,
  TaskList,
  TaskItem,
  Placeholder,
  ContentPaste,
  Markdown.configure({ markedOptions: { gfm: true, breaks: true } }), // older notes are plain text: keep their line breaks
]
const SEPARATOR = { type: 'separator' }
const MENU = [Bold, Italic, Strike, SEPARATOR, H2, H3, SEPARATOR, BulletList, OrderedList, SEPARATOR, InsertLink]
</script>
