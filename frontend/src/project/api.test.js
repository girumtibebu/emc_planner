import { expect, it } from 'vitest'
import source from './api.js?raw'

// a second key with the same name silently replaces the first: the project screen once called the wrong delete
it('every call in api.js has its own name', () => {
  const names = [...source.matchAll(/^ {2}(\w+): (?:async )?\(/gm)].map((m) => m[1])
  expect(names.length).toBeGreaterThan(20)
  expect(names.filter((n, i) => names.indexOf(n) !== i)).toEqual([])
})
