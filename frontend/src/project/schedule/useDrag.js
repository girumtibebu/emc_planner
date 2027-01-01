import { nextTick, reactive } from 'vue'
import { state, NO_PARTY, DAY_MINUTES, MIN_LENGTH, snap, clamp, findLane, stampAt, blankActivity, updateActivity, unschedule, findType, uses } from './state'

const THRESHOLD = 4
const EDGE = 56
const MAX_SCROLL_SPEED = 16
const LONG_PRESS_MS = 350
const TOUCH_SLOP = 8

// modes: move (a block), insert (a card from the left), resize-start, resize-end, create (drawn on empty space)
export const drag = reactive({
  mode: null, moved: false, id: null, activity: null, length: 0,
  lane: null, day: null, start: 0, end: 0, overPalette: false,
  pointer: { x: 0, y: 0 }, grab: { x: 0, y: 0 }, size: { width: 0, height: 0 },
})

let origin = { x: 0, y: 0 }
let originLane = null
let scroller = null
let grabMinutes = 0
let anchor = 0
let frame = 0
let pressTimer = 0
let isTouchGesture = false
let isWaitingForPress = false

// A lifted touch drag must not scroll the page under the finger.
document.addEventListener('touchmove', (event) => drag.moved && drag.mode && event.cancelable && event.preventDefault(), { passive: false })

function minuteAt(lane, x, y) {
  const rect = lane.getBoundingClientRect()
  return (lane.dataset.axis === 'x' ? x - rect.left : y - rect.top) / Number(lane.dataset.ppm)
}

function begin(event, fields) {
  if (event.button !== 0 || !state.canWrite) return
  isTouchGesture = event.pointerType === 'touch'
  isWaitingForPress = isTouchGesture && ['move', 'insert', 'create'].includes(fields.mode)
  if (!isWaitingForPress) event.preventDefault()
  if (isWaitingForPress && fields.mode !== 'create') pressTimer = window.setTimeout(lift, LONG_PRESS_MS)
  Object.assign(drag, { moved: false, overPalette: false, id: null, activity: null, ...fields })
  origin = { x: event.clientX, y: event.clientY }
  drag.pointer = { ...origin }
  scroller = event.target.closest('[data-scroller]')
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
  window.addEventListener('pointercancel', cancel)
  window.addEventListener('keydown', onKey)
}

function held(event, element) {
  const rect = element.getBoundingClientRect()
  return { grab: { x: event.clientX - rect.left, y: event.clientY - rect.top }, size: { width: rect.width, height: rect.height } }
}

export function startMove(event, block, element) {
  originLane = element.closest('[data-lane]')
  grabMinutes = minuteAt(originLane, event.clientX, event.clientY) - block.start
  begin(event, {
    mode: 'move', id: block.activity.id, activity: block.activity, lane: originLane.dataset.lane, day: originLane.dataset.day,
    start: block.start, end: block.end, length: block.end - block.start, ...held(event, element),
  })
}

export function startResize(event, block, edge) {
  event.stopPropagation()
  originLane = event.target.closest('[data-lane]')
  begin(event, { mode: `resize-${edge}`, id: block.activity.id, lane: originLane.dataset.lane, day: originLane.dataset.day, start: block.start, end: block.end })
}

export function startCreate(event, element) {
  originLane = element
  anchor = clamp(snap(minuteAt(element, event.clientX, event.clientY)), 0, DAY_MINUTES)
  begin(event, { mode: 'create', lane: element.dataset.lane, day: element.dataset.day, start: anchor, end: anchor })
}

// `activity` with an id is a row waiting for its time; without one it is a new activity from a type.
export function startInsert(event, activity, length, element) {
  grabMinutes = Math.min(10, length / 2)
  originLane = null
  begin(event, { mode: 'insert', id: activity.id || null, activity, lane: null, length, ...held(event, element) })
}

function lift() {
  isWaitingForPress = false
  navigator.vibrate?.(10)
  state.paletteOpen = false
  drag.moved = true
  frame = requestAnimationFrame(tick)
}

function onMove(event) {
  drag.pointer = { x: event.clientX, y: event.clientY }
  const distance = Math.hypot(event.clientX - origin.x, event.clientY - origin.y)
  if (isWaitingForPress) {
    if (distance > TOUCH_SLOP) stop()
    return
  }
  if (!drag.moved && distance < THRESHOLD) return
  if (!drag.moved) document.body.style.cursor = cursorFor(drag.mode)
  drag.moved = true
  if (!frame) frame = requestAnimationFrame(tick)
}

function cursorFor(mode) {
  if (mode === 'move' || mode === 'insert') return 'grabbing'
  return originLane?.dataset.axis === 'x' ? 'ew-resize' : 'ns-resize'
}

function tick() {
  frame = 0
  update()
  if (autoScroll()) frame = requestAnimationFrame(tick)
}

function update() {
  const { x, y } = drag.pointer
  if (drag.mode === 'move' || drag.mode === 'insert') return place(x, y)
  const minute = clamp(snap(minuteAt(originLane, x, y)), 0, DAY_MINUTES)
  if (drag.mode === 'create') {
    drag.start = Math.min(anchor, minute)
    drag.end = Math.max(anchor, minute)
  } else if (drag.mode === 'resize-end') drag.end = Math.max(minute, drag.start + MIN_LENGTH)
  else drag.start = Math.min(minute, drag.end - MIN_LENGTH)
}

function place(x, y) {
  const element = document.elementFromPoint(x, y)
  const lane = element?.closest('[data-lane]')
  drag.overPalette = Boolean(element?.closest('[data-palette]')) && drag.mode === 'move'
  scroller = element?.closest('[data-scroller]') ?? scroller
  // a type that needs no department goes to the general column, wherever it is dropped
  drag.lane = lane && !uses(drag.activity, 'party') ? NO_PARTY : (lane?.dataset.lane ?? null)
  if (!lane) return
  drag.day = lane.dataset.day
  drag.start = snap(minuteAt(lane, x, y) - grabMinutes)
  if (drag.mode === 'insert') drag.start = clamp(drag.start, 0, DAY_MINUTES - MIN_LENGTH)
  drag.end = drag.start + drag.length
}

function edgeSpeed(distance) {
  if (distance < 0 || distance > EDGE) return 0
  return Math.ceil(((EDGE - distance) / EDGE) * MAX_SCROLL_SPEED)
}

function autoScroll() {
  if (!scroller || !drag.moved) return false
  const rect = scroller.getBoundingClientRect()
  const { x, y } = drag.pointer
  const insideX = x >= rect.left && x <= rect.right
  const insideY = y >= rect.top && y <= rect.bottom
  const before = scroller.scrollLeft + scroller.scrollTop
  scroller.scrollBy(insideY ? edgeSpeed(rect.right - x) - edgeSpeed(x - rect.left) : 0, insideX ? edgeSpeed(rect.bottom - y) - edgeSpeed(y - rect.top) : 0)
  return scroller.scrollLeft + scroller.scrollTop !== before
}

function onUp() {
  const floating = document.querySelector('[data-drag-layer]')?.getBoundingClientRect()
  // the last move may still wait for its frame
  if (drag.moved) update()
  teardown()
  if (drag.moved) commit(floating)
  else click()
  reset()
}

function laneOf(key) {
  if (key === NO_PARTY) return { kind: 'Internal', party: '' }
  const { kind, party } = findLane(key)
  return { kind, party }
}
const openNew = (fields) => (state.dialog = blankActivity({ ...laneOf(drag.lane), ...fields }))

function click() {
  if (drag.mode === 'insert') {
    if (drag.id) state.dialog = { ...drag.activity }
    else if (findType(drag.activity.type).custom) state.typeDialog = { id: drag.activity.type }
    return
  }
  if (drag.mode === 'move') {
    if (isTouchGesture && state.selectedId === drag.id) state.dialog = { ...drag.activity }
    state.selectedId = drag.id
    return
  }
  if (drag.mode !== 'create') return
  if (!isTouchGesture || state.selectedId) return (state.selectedId = null)
  const start = Math.floor(anchor / 15) * 15
  openNew({ from: stampAt(drag.day, start), to: stampAt(drag.day, start + 60) })
}

function commit(floating) {
  const { mode, id, lane, day, start, end } = drag
  const times = { from: stampAt(day || state.day, start), to: stampAt(day || state.day, end) }
  if (mode === 'move') {
    if (drag.overPalette) return unschedule(id)
    if (lane) updateActivity(id, { ...laneOf(lane), ...times })
    return settle(id, floating)
  }
  if (mode === 'insert') {
    if (!lane) return
    // a type dropped on a column opens the form with the column and time filled in
    if (!id) return openNew({ type: drag.activity.type, ...times })
    updateActivity(id, { ...laneOf(lane), ...times })
    state.selectedId = id
    return settle(id, floating)
  }
  if (mode === 'create') return openNew({ from: times.from, to: end - start >= MIN_LENGTH ? times.to : stampAt(day, start + 60) })
  updateActivity(id, mode === 'resize-start' ? { from: times.from } : { to: times.to })
}

function settle(id, from) {
  if (!from) return
  nextTick(() => {
    const block = document.querySelector(`[data-activity="${id}"]`)
    if (!block) return
    const to = block.getBoundingClientRect()
    block.animate(
      [
        { transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`, transformOrigin: '0 0' },
        { transform: 'none', transformOrigin: '0 0' },
      ],
      { duration: 220, easing: 'cubic-bezier(0.2, 0, 0, 1)' },
    )
  })
}

const onKey = (event) => event.key === 'Escape' && cancel()

function cancel() {
  const floating = document.querySelector('[data-drag-layer]')?.getBoundingClientRect()
  if (drag.mode === 'move' && drag.moved) settle(drag.id, floating)
  stop()
}

function stop() {
  teardown()
  reset()
}

function teardown() {
  cancelAnimationFrame(frame)
  clearTimeout(pressTimer)
  frame = 0
  isWaitingForPress = false
  document.body.style.cursor = ''
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  window.removeEventListener('pointercancel', cancel)
  window.removeEventListener('keydown', onKey)
}

function reset() {
  Object.assign(drag, { mode: null, moved: false, id: null, activity: null, lane: null, day: null, overPalette: false })
}
