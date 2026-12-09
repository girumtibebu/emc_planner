/** A copy of the set with key added, or removed if it is there: for reactive Set state. */
export function toggled(set, key) {
  const next = new Set(set)
  next.has(key) ? next.delete(key) : next.add(key)
  return next
}
