import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.commercial.api import job as job_api
from emc_planner.commercial.services import billing_terms, closing, job, sourcing
from emc_planner.commercial.tests import test_sourcing  # the module, so that its own tests do not run here again
from emc_planner.commercial.tests.test_finance import cost_lines
from emc_planner.commercial.tests.test_sourcing import DIVISION, PLAN


class TestClosing(IntegrationTestCase):
	"""Completed is the delivered work, Closed is the work and the money."""

	won_with_suppliers = test_sourcing.TestSourcing.won_with_suppliers
	sourced_quotation = test_sourcing.TestSourcing.sourced_quotation

	def setUp(self):
		test_sourcing.TestSourcing.setUp(self)

	def won_job(self, suppliers=()):
		plan, order, version = self.won_with_suppliers(suppliers)
		return plan, order, version, frappe.db.get_value(PLAN, plan, "project")

	def task(self, project, status="Open"):
		return frappe.get_doc({"doctype": "Task", "subject": "Work", "project": project, "status": status}).insert()

	def finish(self, task, status="Completed"):
		task.reload()
		task.status = status
		task.save()

	def stored(self, project):
		return frappe.db.get_value("Project", project, ["status", "ep_closing_status", "ep_closing_progress"])

	def check(self, project, key):
		return next((row for row in closing.get_state(project)["checks"] if row["key"] == key), None)

	def pay(self, doctype, name):
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		entry = get_payment_entry(doctype, name)
		entry.reference_no, entry.reference_date = "test", frappe.utils.nowdate()
		entry.insert().submit()

	def test_finishing_the_work_starts_settling_and_leaves_the_plan_open(self):
		plan, _order, _version, project = self.won_job()
		task = self.task(project)
		self.assertEqual(closing.get_state(project)["stage"], "In progress")
		self.finish(task)
		self.assertEqual(self.stored(project), ("Completed", "Settling", "1 of 2"))
		self.assertEqual(frappe.db.get_value(PLAN, plan, "status"), "Open")
		self.finish(task, "Open")  # more work turned up
		self.assertEqual(self.stored(project), ("Open", None, None))

	def test_a_job_is_ready_when_the_client_has_paid(self):
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		plan, order, _version, project = self.won_job()
		self.finish(self.task(project))
		self.assertIn(order.name, " ".join(job.blockers(project)))
		self.assertIsNone(self.check(project, "collected"))  # nothing to collect yet
		invoice = make_sales_invoice(order.name)
		invoice.insert()
		self.assertIn("1 draft invoice", self.check(project, "invoiced")["detail"])
		invoice.submit()
		self.assertTrue(self.check(project, "invoiced")["done"])
		self.assertFalse(self.check(project, "collected")["done"])
		self.assertRaises(frappe.ValidationError, job.close_job, project)
		self.pay("Sales Invoice", invoice.name)
		closing.refresh_all()
		self.assertEqual(self.stored(project), ("Completed", "Ready to close", "3 of 3"))
		job.close_job(project)
		self.assertEqual(self.stored(project), ("Completed", "Closed", "3 of 3"))
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["status", "current_stage"]), ("Closed", "Completed"))

	def test_payment_term_invoices_count_as_invoiced(self):
		plan, order, _version, project = self.won_job()
		term = frappe.get_doc("Payment Schedule", {"parent": order.name, "parenttype": "Sales Order"})
		half = order.grand_total / 2
		for description, done in (("Advance", False), ("Balance", True)):
			term.db_set({"description": description, "payment_amount": half, "due_date": frappe.utils.nowdate()})
			invoice = billing_terms.invoice_due(plan)[0]
			self.assertFalse(self.check(project, "invoiced")["done"])  # a draft does not count
			billing_terms.approve_invoice(plan, invoice)
			self.assertEqual(self.check(project, "invoiced")["done"], done)
		self.assertEqual(frappe.db.get_value("Sales Order", order.name, "per_billed"), 0)  # ERPNext does not see them

	def test_vendors_must_be_billed_and_paid(self):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

		_plan, _order, version, project = self.won_job((self.supplier, self.supplier))
		po = frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order)
		self.assertEqual(self.check(project, "vendors")["detail"], "1 order not billed")  # a draft counts: never ordered
		po.submit()
		bill = make_purchase_invoice(po.name)
		bill.bill_no = "test"
		bill.insert().submit()
		self.assertIn("1 unpaid bill", self.check(project, "vendors")["detail"])
		self.assertIn("200", self.check(project, "vendors")["detail"])
		self.pay("Purchase Invoice", bill.name)
		self.assertTrue(self.check(project, "vendors")["done"])
		self.assertIsNone(self.check(project, "divisions"))  # no division on this job

	def test_division_work_must_be_settled(self):
		_plan, _order, version, project = self.won_job((DIVISION, DIVISION))
		self.assertIsNone(self.check(project, "vendors"))  # a division is not a vendor
		frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order).submit()
		self.assertFalse(self.check(project, "divisions")["done"])
		sourcing.settle_internal(version)
		self.assertTrue(self.check(project, "divisions")["done"])

	def test_reminders_do_not_stop_closing(self):
		project = frappe.get_doc({"doctype": "Project", "project_name": "Closing reminders", "company": self.company()}).insert().name
		frappe.get_doc({"doctype": "EMC Planner Page", "title": "Audio", "project": project}).insert().db_set("list_status", "Checked out")
		state = closing.get_state(project)
		self.assertEqual({row["key"] for row in state["reminders"]}, {"equipment", "debrief"})
		self.assertEqual(state["checks"], [])
		job.close_job(project)
		self.assertEqual(self.stored(project)[:2], ("Completed", "Closed"))

	def test_a_debrief_counts_once_something_is_written_in_it(self):
		from emc_planner.planner.api import create_page

		project = frappe.get_doc({"doctype": "Project", "project_name": "Closing debrief", "company": self.company()}).insert().name
		waiting = lambda: "debrief" in {row["key"] for row in closing.get_state(project)["reminders"]}
		blank = frappe.get_doc("EMC Planner Page", create_page(project, "Debrief", page_kind="Debrief")["name"])
		self.assertTrue(waiting())
		blank.content = "<p>&nbsp;</p><p><br></p>"  # what an emptied editor leaves
		blank.save()
		self.assertTrue(waiting())
		template = frappe.get_doc({"doctype": "EMC Page Template", "template_name": "Closing test debrief", "kind": "debrief", "content": "# What went well\n\n- **Stage & AV:**"}).insert()
		page = frappe.get_doc("EMC Planner Page", create_page(project, template=template.name)["name"])
		self.assertTrue(waiting())  # the template as it came
		page.content = page.content.replace("</strong>", "</strong> on time")
		page.save()
		self.assertFalse(waiting())

	def test_a_reason_closes_with_money_open_but_not_with_work_open(self):
		plan, _order, _version, project = self.won_job()
		task = self.task(project)
		self.assertRaises(frappe.ValidationError, job.close_job, project, "client went away")
		self.finish(task)
		self.assertRaises(frappe.ValidationError, job.close_job, project, "  ")
		job.close_job(project, "client <b>went</b> away")
		self.assertEqual(self.stored(project), ("Completed", "Closed", "1 of 2"))
		note = frappe.get_all("Comment", {"reference_doctype": "Project", "reference_name": project, "content": ["like", "%Job closed%"]}, pluck="content")[0]
		self.assertIn("Orders fully invoiced", note)  # what was still open is on record
		self.assertNotIn("<b>went", note)
		self.assertRaises(frappe.ValidationError, job.reopen_job, project, "")
		job.reopen_job(project, "client paid after all")
		self.assertEqual(self.stored(project), ("Completed", "Settling", "1 of 2"))
		self.assertEqual(frappe.db.get_value(PLAN, plan, "status"), "Open")

	def test_only_the_closing_panel_closes_a_plan(self):
		plan, _order, _version, project = self.won_job()
		doc = frappe.get_doc(PLAN, plan)
		doc.status = "Closed"
		self.assertRaises(frappe.ValidationError, doc.save)
		self.assertFalse(frappe.db.get_value("Project", project, "ep_closing_status"))

	def test_an_older_copy_of_the_form_does_not_undo_closing(self):
		_plan, _order, _version, project = self.won_job()
		self.finish(self.task(project))
		form = frappe.get_doc("Project", project)
		job.close_job(project, "written off")
		form.save()  # loaded while it was Settling
		self.assertEqual(self.stored(project)[1], "Closed")
		form.ep_closing_status = None
		form.save()
		self.assertEqual(self.stored(project)[1], "Closed")

	def test_reopening_a_project_reopens_a_plan_closed_before_the_panel_existed(self):
		plan, _order, _version, project = self.won_job()
		frappe.db.set_value("Project", project, "status", "Completed")
		frappe.db.set_value(PLAN, plan, "status", "Closed")
		doc = frappe.get_doc("Project", project)
		doc.status = "Open"
		doc.save()
		self.assertEqual(frappe.db.get_value(PLAN, plan, "status"), "Open")

	def test_only_an_accounts_manager_closes_and_others_see_no_amounts(self):
		_plan, _order, _version, project = self.won_job()
		self.finish(self.task(project))
		user = frappe.get_doc({"doctype": "User", "email": f"{frappe.generate_hash(length=8)}@example.com", "first_name": "Tech", "send_welcome_email": 0}).insert(ignore_permissions=True)
		user.add_roles("Projects User")
		self.assertIn("left", closing.get_visible_state(project)["checks"][1]["detail"])
		with self.set_user(user.name):
			state = closing.get_visible_state(project)
			self.assertFalse(state["can_close"])
			self.assertEqual([(row["detail"], row["links"]) for row in state["checks"]], [("Completed", []), ("Open", [])])
			self.assertRaises(frappe.PermissionError, job.close_job, project, "reason")
			self.assertRaises(frappe.PermissionError, job.reopen_job, project, "reason")

	def company(self):
		return frappe.db.get_value("Cost Center", frappe.db.get_single_value("Commercial Planner Settings", "lead_cost_center"), "company")
