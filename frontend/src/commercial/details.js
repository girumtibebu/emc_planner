import { ref } from 'vue'
import { toast } from 'frappe-ui'
import { api } from './api'
import { readError } from './useWorkspace'

/** The plan's owner, assignees and attachments: shared by the header's assign button and the Activity panel. */
export const details = ref(null)
let shownPlan = null

export async function runDetails(request) {
  try {
    details.value = await request()
  } catch (err) {
    toast.error(readError(err))
  }
}

export function loadDetails(plan) {
  if (plan !== shownPlan) details.value = null // never show another plan's people
  shownPlan = plan
  return runDetails(() => api.getDetails(plan))
}
