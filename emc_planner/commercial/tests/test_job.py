import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from emc_planner.commercial.services import job
from emc_planner.commercial.tests.test_conversions import sales_order_from

PLAN = "Commercial Planner"
VERSION = "Commercial Planner Version"


def status_of(kind):
	return frappe.get_all("CRM Deal Status", {"type": kind}, pluck="name", order_by="position asc", limit=1)[0]


def make_deal():
	# CRM names the Customer from the organization or the lead, so one of them must be set.
	return frappe.get_doc({"doctype": "CRM Deal", "organization_name": "_Job Test Org", "lead_name": "_Job Test Org", "status": status_of("Open")}).insert()


def move(deal, kind, **values):
	deal.reload()
	deal.update({"status": status_of(kind), **values})
	deal.save()
	return deal


def deal_quotation(deal, submit=True):
	# The dev site may have no default company: fall back to the company its test data uses.
	company = frappe.db.get_single_value("Global Defaults", "default_company") or "Eternal Media and Communication"
	customer = frappe.get_all("Customer", pluck="name", limit=1)[0]
	item = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0}, pluck="name", limit=1)[0]
	quotation = frappe.get_doc(
		{
			"doctype": "Quotation", "print_signature": "Eternal Test Signature", "currency": "ETB",
			"quotation_to": "Customer",
			"party_name": customer,
			"company": company,
			"crm_deal": deal and deal.name,
			"transaction_date": nowdate(),
			"valid_till": add_days(nowdate(), 30),
			"items": [{"item_code": item, "qty": 1, "rate": 1000}],
		}
	).insert()
	if submit:
		quotation.submit()
	return quotation


@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
class TestJob(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		job.ensure_custom_fields()
		if not frappe.db.exists("CRM Lost Reason", "_Job test reason"):
			frappe.get_doc({"doctype": "CRM Lost Reason", "lost_reason": "_Job test reason"}).insert()

	def open_deal(self):
		"""An Ongoing Deal whose quotation is turned into a planner (Project and plan)."""
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		result = job.create_planner(quotation)
		return deal, result["project"], result["plan"], quotation

	def test_new_deal_has_no_job_until_it_moves(self):
		deal = make_deal()
		self.assertFalse(job.job_project(deal.name))

	def test_ongoing_deal_alone_opens_no_job(self):
		deal = move(make_deal(), "Ongoing")
		self.assertFalse(job.job_project(deal.name))

	def test_quotation_creates_a_bid_project_and_plan_together(self):
		deal, project, plan, quotation = self.open_deal()
		self.assertEqual(frappe.db.get_value("Project", project, ["project_type", "status"]), ("Bid", "Open"))
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["crm_deal", "created_from", "current_stage", "project"]), (deal.name, "CRM Deal", "Quotation", project))
		self.assertEqual(frappe.db.count("Project", {"crm_deal": deal.name}), 1)
		self.assertEqual(job.create_planner(quotation)["plan"], plan)  # a second press changes nothing

	def test_quotation_without_a_deal_makes_a_project_for_its_customer(self):
		quotation = deal_quotation(None, submit=False)
		self.assertFalse(quotation.cp_plan)  # outside CRM: no plan until Create planner
		result = job.create_planner(quotation)
		self.assertEqual(frappe.db.get_value("Project", result["project"], "customer"), quotation.party_name)
		self.assertEqual(frappe.db.get_value(PLAN, result["plan"], "project"), result["project"])

	def flow_on(self):
		"""Deal -> Quotation -> Project: the first quotation of a Deal makes the Project and plan by itself."""
		before = frappe.conf.get("project_flow")
		frappe.conf.project_flow = 1
		self.addCleanup(lambda: frappe.conf.update(project_flow=before))

	def test_first_quotation_of_a_deal_makes_project_and_plan(self):
		self.flow_on()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		plan = frappe.db.get_value(PLAN, {"quotation": quotation.name}, "name")
		project = job.job_project(deal.name)
		self.assertTrue(plan and project)
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["project", "crm_deal"]), (project, deal.name))

	def test_second_quotation_of_a_deal_is_the_next_round_of_its_plan(self):
		self.flow_on()
		deal = move(make_deal(), "Ongoing")
		first = deal_quotation(deal, submit=False)
		plan = frappe.db.get_value(PLAN, {"quotation": first.name}, "name")
		second = deal_quotation(deal, submit=False)
		self.assertEqual(frappe.db.get_value(PLAN, {"crm_deal": deal.name}, "quotation"), second.name)
		self.assertEqual(frappe.db.count(PLAN, {"crm_deal": deal.name}), 1)
		self.assertEqual(frappe.db.count("Project", {"crm_deal": deal.name}), 1)
		self.assertEqual(job.create_planner(frappe.get_doc("Quotation", first.name))["plan"], plan)  # no second plan

	def test_lost_deal_cancels_both_sides_and_reopening_restores_them(self):
		deal, project, plan, quotation = self.open_deal()
		move(deal, "Lost", lost_reason="_Job test reason")
		self.assertEqual(frappe.db.get_value("Project", project, "status"), "Cancelled")
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["status", "current_stage"]), ("Cancelled", "Cancelled"))
		move(deal, "Ongoing")
		self.assertEqual(frappe.db.get_value("Project", project, "status"), "Open")
		self.assertEqual(frappe.db.get_value(PLAN, plan, "status"), "Open")

	def test_quotation_and_sales_order_join_the_bid_job(self):
		deal, project, plan, quotation = self.open_deal()
		quotation.submit()
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["quotation", "current_stage"]), (quotation.name, "Quotation"))
		self.assertEqual(frappe.db.count(PLAN, {"crm_deal": deal.name}), 1)
		self.assertTrue(frappe.db.exists(VERSION, {"planning": plan, "source_doctype": "Quotation", "source_name": quotation.name}))
		order = sales_order_from(quotation)
		order.submit()
		self.assertEqual(frappe.db.get_value(PLAN, plan, "sales_order"), order.name)
		self.assertEqual(frappe.db.get_value("Sales Order", order.name, "project"), project)
		self.assertEqual(frappe.db.get_value("Project", project, ["sales_order", "project_type"]), (order.name, "External"))
		self.assertEqual(frappe.db.count("Project", {"sales_order": order.name}), 1)  # no second Project
		move(deal, "Lost", lost_reason="_Job test reason")  # a won job is not cancelled by a late "lost"
		self.assertEqual(frappe.db.get_value("Project", project, "status"), "Open")

	def test_plan_and_project_share_one_status(self):
		_deal, project, plan, quotation = self.open_deal()
		doc = frappe.get_doc(PLAN, plan)
		doc.status = "Cancelled"
		doc.save()
		self.assertEqual(frappe.db.get_value("Project", project, "status"), "Cancelled")
		project_doc = frappe.get_doc("Project", project)
		project_doc.status = "Open"
		project_doc.save()
		self.assertEqual(frappe.db.get_value(PLAN, plan, "status"), "Open")

	def test_close_job_lists_blockers_then_closes_both(self):
		_deal, project, plan, quotation = self.open_deal()
		quotation.submit()
		order = sales_order_from(quotation)
		order.submit()
		problems = job.blockers(project)
		self.assertTrue(any(order.name in line for line in problems))
		self.assertRaises(frappe.ValidationError, job.close_job, project)
		order.reload()
		order.update_status("Closed")  # nothing left to bill
		if frappe.db.exists("DocType", "EMC Planner Page"):
			frappe.get_doc({"doctype": "EMC Planner Page", "title": "Debrief", "project": project, "page_kind": "Debrief"}).insert()
		self.assertEqual(job.blockers(project), [])
		job.close_job(project)
		self.assertEqual(frappe.db.get_value("Project", project, "status"), "Completed")
		self.assertEqual(frappe.db.get_value(PLAN, plan, ["status", "current_stage"]), ("Closed", "Completed"))
