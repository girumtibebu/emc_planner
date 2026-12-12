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

// enabled desk users as Combobox options, loaded once per page
export const userOptions = ref([])
let usersLoading = null
export function loadUsers() {
  usersLoading ||= api.users().then((users) => {
    userOptions.value = users.map((u) => ({ label: u.full_name || u.name, value: u.name, description: u.name }))
  }).catch(() => { usersLoading = null })
  return usersLoading
}

export function loadDetails(plan) {
  if (plan !== shownPlan) details.value = null // never show another plan's people
  shownPlan = plan
  return runDetails(() => api.getDetails(plan))
}
