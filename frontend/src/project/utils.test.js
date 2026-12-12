import { describe, expect, it } from 'vitest'
import { addDays, calendarColor, clampSpan, dateBounds, dayKey, diffDays, groupItems, toDate, treeOrder, withDay } from './utils'

describe('treeOrder', () => {
  const t = (name, parent_task = null) => ({ name, parent_task })
  it('puts sub-items under their own parent, in sibling order', () => {
    // as in the bug: subs of abcd and of work item 2 were listed after the last parent
    const { items, depth } = treeOrder([t('abcd'), t('desos'), t('wi2'), t('4567', 'abcd'), t('adb', 'abcd'), t('789', 'wi2')])
    expect(items.map((i) => i.name)).toEqual(['abcd', '4567', 'adb', 'desos', 'wi2', '789'])
    expect(depth.get('adb')).toBe(1)
    expect(depth.get('desos')).toBe(0)
  })
  it('nests deeper levels and keeps orphans in place', () => {
    const { items, depth } = treeOrder([t('c', 'b'), t('a'), t('x', 'gone'), t('b', 'a')])
    expect(items.map((i) => i.name)).toEqual(['a', 'b', 'c', 'x'])
    expect(depth.get('c')).toBe(2)
  })
  it('survives a parent loop', () => {
    expect(treeOrder([t('a', 'b'), t('b', 'a')]).items.map((i) => i.name).sort()).toEqual(['a', 'b'])
  })
})

describe('dates', () => {
  it('reads ERPNext datetimes, date strings and Date objects', () => {
    expect(dayKey('2026-11-06 18:00:00')).toBe('2026-11-06')
    expect(dayKey('2026-11-06')).toBe('2026-11-06')
    expect(dayKey(new Date(2026, 10, 6, 23, 30))).toBe('2026-11-06')
    expect(toDate('')).toBe(null)
  })

  it('counts days across months', () => {
    expect(diffDays(new Date(2026, 10, 28), '2026-12-03')).toBe(5)
    expect(dayKey(addDays('2026-11-30', 1))).toBe('2026-12-01')
  })

  it('keeps the time of day when moving a datetime', () => {
    expect(withDay('2026-11-10', '2026-11-06 18:00:00')).toBe('2026-11-10 18:00:00')
    expect(withDay(new Date(2026, 10, 10))).toBe('2026-11-10 00:00:00')
  })
})

describe('groupItems', () => {
  it('keeps key order and puts multi-valued items in each group', () => {
    const groups = groupItems([{ a: ['x', 'y'] }, { a: [] }], (i) => i.a, ['y', 'x'])
    expect([...groups.keys()]).toEqual(['y', 'x', ''])
    expect(groups.get('x')).toHaveLength(1)
  })
})

describe('dateBounds', () => {
  const project = { expected_start_date: '2026-12-01', expected_end_date: '2026-12-20' }
  it('holds dates to the project, each other, the parent and the sub-items', () => {
    const item = { exp_start_date: '2026-12-03 09:00:00', exp_end_date: '2026-12-10 00:00:00', parent_end: '2026-12-15 00:00:00', children_end: '2026-12-08 00:00:00' }
    expect(dateBounds(item, project)).toEqual({
      start: { min: '2026-12-01', max: '2026-12-10' },
      end: { min: '2026-12-08', max: '2026-12-15' },
    })
  })
  it('has no limits without dates', () => {
    expect(dateBounds({}, {})).toEqual({ start: { min: undefined, max: undefined }, end: { min: undefined, max: undefined } })
  })
})

describe('clampSpan', () => {
  const project = { expected_start_date: '2026-12-01', expected_end_date: '2026-12-20' }
  const sub = { parent_end: '2026-12-15 00:00:00' }
  const days = ({ start, end }) => [dayKey(start), dayKey(end)]
  it('stops a moved span at the project start and the parent end, keeping its length', () => {
    expect(days(clampSpan(sub, project, toDate('2026-11-28'), toDate('2026-12-02'), 'move'))).toEqual(['2026-12-01', '2026-12-05'])
    expect(days(clampSpan(sub, project, toDate('2026-12-13'), toDate('2026-12-18'), 'move'))).toEqual(['2026-12-10', '2026-12-15'])
  })
  it('stops a resized end at the parent end and at its own start', () => {
    expect(days(clampSpan(sub, project, toDate('2026-12-05'), toDate('2026-12-19'), 'end'))).toEqual(['2026-12-05', '2026-12-15'])
    expect(days(clampSpan(sub, project, toDate('2026-12-05'), toDate('2026-12-03'), 'end'))).toEqual(['2026-12-05', '2026-12-05'])
  })
  it("keeps a parent's end on or after its sub-items' end", () => {
    const parent = { children_end: '2026-12-10 00:00:00' }
    expect(days(clampSpan(parent, project, toDate('2026-12-02'), toDate('2026-12-06'), 'end'))).toEqual(['2026-12-02', '2026-12-10'])
  })
  it('keeps the time of day', () => {
    expect(clampSpan(sub, project, toDate('2026-11-30 09:30:00'), toDate('2026-11-30 10:30:00'), 'move').start.getHours()).toBe(9)
  })
})

describe('calendarColor', () => {
  it('picks the nearest frappe-ui calendar colour', () => {
    expect(calendarColor('#EF4444')).toBe('orange') // red has no own colour: nearest hue
    expect(calendarColor('#F59E0B')).toBe('amber')
    expect(calendarColor('#22C55E')).toBe('green')
    expect(calendarColor('#3B82F6')).toBe('blue')
    expect(calendarColor('#8B5CF6')).toBe('violet')
    expect(calendarColor('#EC4899')).toBe('pink')
  })
  it('makes greys and bad values blue', () => {
    expect(calendarColor('#6B7280')).toBe('blue')
    expect(calendarColor(null)).toBe('blue')
  })
})
