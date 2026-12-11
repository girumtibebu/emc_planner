import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.commercial.api import linking
from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.tests.test_conversions import sales_order_from, submitted_quotation
from emc_planner.commercial.tests.test_planning import make_quotation
from emc_planner.commercial.tests import test_projects

PLAN = "Commercial Planner"
VERSION = "Commercial Planner Version"


def make_project(name):
	"""A project with no plan: as one made before the planner, or whose plan was unlinked."""
	frappe.flags.in_job_planner = True  # project_created would give it an empty plan
	try:
		return test_projects.make_project(name=f"{name} {frappe.generate_hash(length=6)}")
	finally:
		frappe.flags.in_job_planner = False


class TestLinking(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_project_takes_the_plan_of_a_quotation(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		project = make_project(name="Linked later")
		options = linking.project_link_options(project.name, "Quotation", quotation.name)
		self.assertEqual([(o.name, o.plan) for o in options], [(quotation.name, plan)])
		self.assertEqual(linking.link_project(project.name, "Quotation", quotation.name), plan)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "project"), project.name)
		self.assertEqual(frappe.db.count(VERSION, {"planning": plan}), 1)  # joining adds no version

	def test_a_project_starts_a_plan_from_a_quotation_with_none(self):
		quotation = submitted_quotation()
		project = make_project(name="Linked later")
		plan = linking.link_project(project.name, "Quotation", quotation.name)
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["quotation", "project"]), (quotation.name, project.name))

	def test_a_project_starts_an_empty_plan(self):
		project = make_project(name="No quotation")
		plan = linking.link_project(project.name)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "created_from"), "Project")

	def test_a_plan_of_another_project_is_refused(self):
		quotation = submitted_quotation()
		plan = linking.link_project(make_project(name="First").name, "Quotation", quotation.name)
		second = make_project(name="Second")
		self.assertRaises(frappe.ValidationError, linking.link_project, second.name, "Quotation", quotation.name)
		self.assertNotEqual(frappe.db.get_value(PLAN, plan, "project"), second.name)

	def test_changing_the_quotation_starts_a_version_from_it(self):
		first = submitted_quotation()
		plan = planning_api.open_for("Quotation", first.name)
		other = make_quotation(((3, 200),))
		details = linking.change_link(plan, "Quotation", other.name)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "quotation"), other.name)
		self.assertTrue(frappe.db.get_value(PLAN, plan, "title").endswith(other.name))  # the made-up title follows
		self.assertEqual(frappe.db.get_value("Quotation", other.name, "cp_plan"), plan)
		self.assertFalse(frappe.db.get_value("Quotation", first.name, "cp_plan"))
		newest = frappe.get_all(VERSION, {"planning": plan}, ["source_name", "status"], order_by="version_no desc")
		self.assertEqual(len(newest), 2)
		self.assertEqual(newest[0].source_name, other.name)
		self.assertNotEqual(newest[1].status, "Working")  # kept as history
		self.assertIn((other.name, "Quotation"), [(r["name"], r["doctype"]) for r in details["links"]])
		notes = frappe.get_all("Comment", {"reference_name": plan, "comment_type": "Info"}, pluck="content")
		self.assertTrue(any(first.name in n and other.name in n for n in notes))

	def test_a_quotation_of_another_plan_is_refused(self):
		plan = planning_api.open_for("Quotation", submitted_quotation().name)
		taken = submitted_quotation()
		planning_api.open_for("Quotation", taken.name)
		self.assertRaises(frappe.ValidationError, linking.change_link, plan, "Quotation", taken.name)

	def test_unlink_and_relink_a_quotation(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		linking.change_link(plan, "Quotation", "")
		self.assertFalse(frappe.db.get_value(PLAN, plan, "quotation"))
		self.assertFalse(frappe.db.get_value("Quotation", quotation.name, "cp_plan"))
		linking.change_link(plan, "Quotation", quotation.name)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "quotation"), quotation.name)
		self.assertEqual(frappe.db.count(VERSION, {"planning": plan}), 2)  # relinking starts a version from it

	def test_a_submitted_sales_order_stays(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		order.submit()
		self.assertRaises(frappe.ValidationError, linking.change_link, plan, "Sales Order", "")
		locked = [r for r in linking.details(plan)["links"] if r["doctype"] == "Sales Order"][0]
		self.assertTrue(locked["locked"])

	def test_a_draft_sales_order_can_be_unlinked(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		sales_order_from(quotation)  # the draft joins the plan
		self.assertTrue(frappe.db.get_value(PLAN, plan, "sales_order"))
		linking.change_link(plan, "Sales Order", "")
		self.assertFalse(frappe.db.get_value(PLAN, plan, "sales_order"))

	def test_project_changes_freely(self):
		plan = planning_api.open_for("Quotation", submitted_quotation().name)
		project = make_project(name="Swap in")
		linking.change_link(plan, "Project", project.name)
		self.assertEqual(frappe.db.get_value(PLAN, plan, "project"), project.name)
		linking.change_link(plan, "Project", None)
		self.assertFalse(frappe.db.get_value(PLAN, plan, "project"))
