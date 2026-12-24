import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.services import job, lifecycle
from emc_planner.commercial.tests.planner_setup import ensure_cost_center
from emc_planner.commercial.tests.test_conversions import make_quotation, sales_order_from, submitted_quotation
from emc_planner.planner import parts

VERSION = "Commercial Planner Version"
PLAN = "Commercial Planner"


def make_project(order=None, name="Planning test project"):
	company = frappe.get_all("Company", pluck="name", limit=1)[0]
	data = {"doctype": "Project", "project_name": name, "company": company}
	if order:
		data.update({"sales_order": order.name, "customer": order.customer})
	return frappe.get_doc(data).insert()


class TestProjects(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def planned_order(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		return plan, order

	def test_project_joins_the_plan_without_a_new_version(self):
		plan, order = self.planned_order()
		project = make_project(order)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "project"), project.name)
		self.assertEqual(frappe.db.count(VERSION, {"planning": plan}), 2)  # the Sales Order version stays the budget
		self.assertEqual(planning_api.open_for("Project", project.name), plan)

	def test_submitting_the_sales_order_makes_the_agreed_budget_and_project(self):
		plan, order = self.planned_order()
		order.submit()
		agreed = frappe.get_doc(VERSION, f"{plan}-V02")
		self.assertEqual((agreed.status, agreed.lock_kind, agreed.version_name), ("Frozen", "Agreed", "Agreed budget"))
		project = frappe.db.get_value("Project", {"sales_order": order.name})
		self.assertTrue(project)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "project"), project)
		self.assertEqual(flt(agreed.total_selling), flt(order.net_total))

	def test_project_without_a_sales_order_starts_an_empty_plan(self):
		project = make_project(name="Standalone project")
		plan = planning_api.open_for("Project", project.name)
		plan_doc = frappe.get_doc(PLAN, plan)
		version = frappe.get_doc(VERSION, f"{plan}-V01")
		self.assertEqual((plan_doc.created_from, plan_doc.project), ("Project", project.name))
		self.assertEqual((version.stage, version.purpose, len(version.items)), ("Project", "Budget", 0))

	def test_a_second_project_is_not_attached(self):
		plan, order = self.planned_order()
		first = make_project(order, "First")
		make_project(order, "Second")
		self.assertEqual(frappe.db.get_value(PLAN, plan, "project"), first.name)
		self.assertEqual(frappe.db.count(VERSION, {"planning": plan}), 2)


class TestProjectCostCenter(IntegrationTestCase):
	"""A won order's Project starts on its department's cost center; after that the field is the user's."""

	def setUp(self):
		frappe.set_user("Administrator")
		if not (frappe.get_meta("Sales Order").has_field("department") and frappe.get_meta("Department").has_field("payroll_cost_center")):
			self.skipTest("Needs a department on Sales Order and HRMS's Payroll Cost Center")
		self.center, self.other = ensure_cost_center("CP Test Lead"), ensure_cost_center("CP Test Studio")

	def department(self, company, center):
		return frappe.get_doc({"doctype": "Department", "department_name": f"CP {frappe.generate_hash(length=6)}", "company": company, "payroll_cost_center": center}).insert().name

	def order(self, quotation, center):
		order = sales_order_from(quotation)
		order.department = self.department(order.company, center)
		return order.save()

	def cost_center(self, order):
		return frappe.db.get_value("Project", {"sales_order": order.name}, "cost_center")

	def test_new_project_and_its_invoice_use_the_departments_cost_center(self):
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		order = self.order(submitted_quotation(), self.center)
		order.submit()
		self.assertEqual(self.cost_center(order), self.center)
		self.assertEqual({row.cost_center for row in make_sales_invoice(order.name).items}, {self.center})

	def bid_order(self):
		"""An order whose Project was already made with its quotation."""
		quotation = make_quotation(((1, 1000),))
		project = job.create_planner(quotation)["project"]
		quotation.reload()
		quotation.submit()
		return project, self.order(quotation, self.center)

	def test_a_bid_project_gets_it_when_the_order_is_won(self):
		project, order = self.bid_order()
		order.submit()
		self.assertEqual(frappe.db.get_value("Project", project, ["sales_order", "cost_center"]), (order.name, self.center))

	def test_a_cost_center_the_user_chose_is_kept(self):
		project, order = self.bid_order()
		frappe.db.set_value("Project", project, "cost_center", self.other)  # chosen before the order is won
		order.submit()
		self.assertEqual(self.cost_center(order), self.other)

	def test_the_user_can_change_it_later(self):
		order = self.order(submitted_quotation(), self.center)
		order.submit()
		project = frappe.get_doc("Project", {"sales_order": order.name})
		project.cost_center = self.other
		project.save()
		lifecycle.catch_up("Sales Order", order.name)  # the planner looks at the order again
		project.reload()
		project.save()
		self.assertEqual(self.cost_center(order), self.other)

	def test_project_made_in_the_planner_from_an_order(self):
		order = self.order(submitted_quotation(), self.center)
		order.submit()
		made = parts.create_project({"project_name": f"CP {order.name}", "sales_order": order.name}, parts=[])
		self.assertEqual(frappe.db.get_value("Project", made["name"], "cost_center"), self.center)

	def test_left_empty_without_a_usable_cost_center(self):
		order = frappe._dict(company="Eternal Media and Communication")
		self.assertIsNone(job.order_cost_center(order))  # no department
		order.department = self.department(order.company, None)
		self.assertFalse(job.order_cost_center(order))  # department without one
		order.department = self.department(order.company, self.center)
		order.company = "Another company"
		self.assertFalse(job.order_cost_center(order))  # another company's
