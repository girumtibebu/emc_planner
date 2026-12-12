import frappe
from frappe.tests import IntegrationTestCase

PLAN = "Commercial Planner"


class TestPlanOwner(IntegrationTestCase):
	"""The plan's owner is assigned it and can edit it, as a Frappe CRM Deal Owner is."""

	def test_owner_is_assigned_and_can_edit(self):
		frappe.set_user("Administrator")
		email = "_plan_owner@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({"doctype": "User", "email": email, "first_name": "Plan Owner", "send_welcome_email": 0}).insert()
		company = frappe.db.get_single_value("Global Defaults", "default_company") or "Eternal Media and Communication"
		plan = frappe.get_doc({"doctype": PLAN, "title": "_Owned plan", "company": company, "currency": "ETB", "created_from": "Manual"}).insert()
		plan.plan_owner = email
		plan.save()
		self.assertTrue(frappe.db.exists("ToDo", {"reference_type": PLAN, "reference_name": plan.name, "allocated_to": email, "status": "Open"}))
		self.assertTrue(frappe.has_permission(PLAN, "write", doc=plan.name, user=email))
		plan.save()  # saving again with the same owner adds no second assignment
		self.assertEqual(frappe.db.count("ToDo", {"reference_type": PLAN, "reference_name": plan.name, "allocated_to": email, "status": "Open"}), 1)
