import { beforeEach, expect, it } from 'vitest'
import {
  addActivity, blocksIn, laneKey, listRows, load, minutesFrom, removeLane, setTime, stampAt, state, toSave, undo, uses, unschedule, updateActivity, visibleLanes,
} from './state'

const row = (name, department, from, to, more = {}) => ({ name, event_activity: name, done_by: 'Internal', department, party_name: department, team: [], from_datetime: from, to_datetime: to, ...more })
const open = (time, more = {}) => load({ can_write: true, types: [{ id: 'Dry run', label: 'Dry run', duration: 90, skips: [] }, { id: 'Lunch', label: 'Lunch', duration: 60, skips: ['party', 'team'] }], people: {}, time, layout: { lanes: [], days: [] }, project_days: ['2026-12-11', '2026-12-12'], ...more })
const find = (detail) => state.activities.find((activity) => activity.detail === detail)

beforeEach(() =>
  open([
    row('Truss', 'Light', '2026-12-11 08:00:00', '2026-12-11 12:00:00', { tag: 'Ops' }),
    row('Cables', 'Light', '2026-12-11 11:00:00', '2026-12-11 13:00:00'),
    row('Night load', 'Sound', '2026-12-11 22:00:00', '2026-12-12 02:00:00'),
    row('Old row', '', '2026-12-13 09:00:00', '2026-12-13 10:00:00'),
    row('Later', 'Video', null, null),
  ]),
)

it('counts minutes across days', () => {
  expect(minutesFrom('2026-12-11', '2026-12-12 02:00')).toBe(26 * 60)
  expect(stampAt('2026-12-11', 26 * 60)).toBe('2026-12-12 02:00')
  expect(stampAt('2026-12-11', -30)).toBe('2026-12-10 23:30')
})

it('puts work that overlaps side by side, and work past midnight on both days', () => {
  expect(blocksIn('Internal:Light', '2026-12-11').map((b) => [b.column, b.columns])).toEqual([[0, 2], [1, 2]])
  expect(blocksIn('Internal:Sound', '2026-12-11')).toHaveLength(1)
  expect(blocksIn('Internal:Sound', '2026-12-12').map((b) => [b.start, b.end])).toEqual([[-120, 120]])
})

it('gives each department in use a column, and old rows one of their own', () => {
  expect(visibleLanes().map((lane) => lane.name)).toEqual(['Light', 'Sound', 'General', 'Video'])
  updateActivity(find('Old row').id, { kind: 'External', party: 'Police' })
  expect(visibleLanes().map((lane) => lane.name)).toEqual(['Light', 'Sound', 'Video', 'Police'])
})

it('removing a column unschedules its work, and using it again brings it back', () => {
  removeLane('Internal:Light')
  expect(visibleLanes().map(laneKey)).not.toContain('Internal:Light')
  expect(find('Truss').from).toBe('')
  setTime(find('Truss').id, 'from', '2026-12-12 08:00')
  expect(visibleLanes().map(laneKey)).toContain('Internal:Light')
})

it('another kind of party clears the team, another department keeps it', () => {
  const id = find('Truss').id
  updateActivity(id, { team: ['HR-1'] })
  updateActivity(id, { party: 'Sound' })
  expect(find('Truss').team).toEqual(['HR-1'])
  updateActivity(id, { kind: 'Vendor', party: 'V-1' })
  expect(find('Truss').team).toEqual([])
})

it('moves the end with the start, and refuses an end before the start', () => {
  const id = find('Truss').id
  setTime(id, 'from', '2026-12-11 23:00')
  expect(find('Truss').to).toBe('2026-12-12 03:00')
  expect(setTime(id, 'to', '2026-12-11 22:00')).toBe(false)
  setTime(id, 'to', '')
  expect([find('Truss').from, find('Truss').to]).toEqual(['', ''])
})

it('lists by start time, and what waits for one comes last', () => {
  expect(listRows().map((activity) => activity.detail)).toEqual(['Truss', 'Cables', 'Night load', 'Old row', 'Later'])
})

it('saves what the server needs, with the fields the page does not show', () => {
  addActivity({ detail: 'Guards', kind: 'External', party: 'Police' })
  const { time } = toSave()
  expect(time[0]).toMatchObject({ event_activity: 'Truss', tag: 'Ops', department: 'Light', vendor: '', from_datetime: '2026-12-11 08:00:00' })
  expect(time.at(-1)).toMatchObject({ company_name: 'Police', department: '', from_datetime: '' })
})

it('a type that needs no department empties it, and an activity that still has one shows it', () => {
  const id = find('Truss').id
  updateActivity(id, { team: ['HR-1'], remark: 'Hot food' })
  updateActivity(id, { type: 'Lunch' })
  expect(find('Truss')).toMatchObject({ party: '', team: [], remark: 'Hot food' })
  expect(uses(find('Truss'), 'party')).toBe(false)
  expect(laneKey(find('Truss'))).toBe('none')
  updateActivity(id, { party: 'Sound' })
  expect(uses(find('Truss'), 'party')).toBe(true)
})

it('undo puts the last change back', () => {
  unschedule(find('Truss').id)
  undo()
  expect(find('Truss').from).toBe('2026-12-11 08:00')
})
