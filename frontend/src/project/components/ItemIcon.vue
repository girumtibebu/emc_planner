<template>
  <!-- one icon for a sidebar item, a page or a group: a Lucide icon in its colour, or an emoji saved before -->
  <span v-if="isLucide(shown)" :class="[splitIcon(shown).name, splitIcon(shown).color || fallbackColor]" class="inline-block shrink-0" />
  <span v-else-if="shown" class="inline-flex shrink-0 items-center leading-none">{{ shown }}</span>
</template>

<script setup>
import { computed } from 'vue'
import { isLucide, lucideOf, splitIcon } from '../icons'

const props = defineProps({
  icon: { type: String, default: '' },
  fallbackColor: { type: String, default: '' }, // the row's own colour, when the icon has none
})
const shown = computed(() => lucideOf(props.icon))
</script>
