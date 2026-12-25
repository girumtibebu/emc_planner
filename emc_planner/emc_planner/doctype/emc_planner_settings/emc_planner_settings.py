import frappe
from frappe import _
from frappe.model.document import Document


class EMCPlannerSettings(Document):
	"""Where the planner sends team notifications (an n8n webhook that posts to Discord or Telegram)."""

	def validate(self):
		# the server sends requests to this address, so it takes the role that sets Frappe's own webhooks
		if self.has_value_changed("n8n_webhook_url") and "System Manager" not in frappe.get_roles():
			frappe.throw(_("Only a System Manager can change the webhook address."), frappe.PermissionError)
