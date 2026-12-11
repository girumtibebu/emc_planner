import { describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'
import { tabletRail } from './appearance'

describe('tabletRail', () => {
  it('follows the window in and out of the tablet range, and stops listening when its scope ends', () => {
    let follow
    const query = { matches: false, addEventListener: (_, f) => (follow = f), removeEventListener: vi.fn() }
    window.matchMedia = () => query
    const scope = effectScope()
    const collapsed = scope.run(() => tabletRail())
    expect(collapsed.value).toBe(false)
    follow({ matches: true })
    expect(collapsed.value).toBe(true)
    follow({ matches: false })
    expect(collapsed.value).toBe(false)
    scope.stop()
    expect(query.removeEventListener).toHaveBeenCalledWith('change', follow)
  })
})
