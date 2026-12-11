import { describe, expect, it } from 'vitest'
import { DEFAULT_COMPACT_FIELDS, DEFAULT_LIST_FIELDS, fieldsFor, toggleField } from './cardFields'

describe('fields per layout', () => {
  it('starts each layout on its own defaults', () => {
    expect(fieldsFor({}, 'List')).toEqual(DEFAULT_LIST_FIELDS)
    expect(fieldsFor({}, 'Calendar')).toEqual(DEFAULT_COMPACT_FIELDS)
    expect(fieldsFor({}, 'Kanban', true)).toContain('properties')
    expect(fieldsFor({}, 'Kanban', false)).not.toContain('properties')
  })

  it('changes only the layout on screen', () => {
    const display = toggleField({}, 'List', 'estimate')
    expect(fieldsFor(display, 'List')).toContain('estimate')
    expect(fieldsFor(display, 'Kanban')).not.toContain('estimate')
    expect(fieldsFor(toggleField(display, 'List', 'estimate'), 'List')).not.toContain('estimate')
  })

  it('keeps an older shared choice for every layout until a layout gets its own', () => {
    const old = { card_fields: ['time', 'assignees'] }
    expect(fieldsFor(old, 'Kanban')).toEqual(['time', 'assignees'])
    expect(fieldsFor(old, 'Calendar')).toEqual(['time', 'assignees'])
    const changed = toggleField(old, 'Calendar', 'id')
    expect(fieldsFor(changed, 'Calendar')).toEqual(['time', 'assignees', 'id'])
    expect(fieldsFor(changed, 'Kanban')).toEqual(['time', 'assignees'])
  })
})
