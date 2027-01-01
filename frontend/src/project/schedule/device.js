import { ref } from 'vue'

function media(query) {
  const list = window.matchMedia(query)
  const matches = ref(list.matches)
  list.addEventListener('change', (event) => (matches.value = event.matches))
  return matches
}

export const isMobile = media('(max-width: 767px)')
export const isTouch = media('(pointer: coarse)')
