"""A job made by mistake can be deleted: delete its plan, then its quotation, project and deal."""

import unittest

import frappe
from frappe.desk.form import linked_with
from frappe.tests import IntegrationTestCase

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.api import version as version_api
from emc_planner.commercial.services import job
from emc_planner.commercial.tests.test_conversions import sales_order_from, submitted_quotation
from emc_planner.commercial.tests.test_job import deal_quotation, make_deal, move

PLAN = "Commercial Planner"
VERSION = "Commercial Planner Version"


def cancel_plan(name):
	plan = frappe.get_doc(PLAN, name)
	plan.status = "Cancelled"
	plan.save()


def desk_delete(doctype, name):
	"""Desk's Delete: it lists the linked documents and deletes them all with the document, or nothing."""
	docs = linked_with.get_linked_docs_to_delete(doctype, name)["docs"]
	linked_with.delete_all_linked_docs(docs=docs, root_doctype=doctype, root_name=name)
	return {doc["doctype"] for doc in docs}


def delete_all(deal):
	"""The "Delete All" button in CRM's delete dialog."""
	from crm.api.doc import get_linked_docs_of_document, remove_linked_doc_reference

	linked = get_linked_docs_of_document("CRM Deal", deal)
	remove_linked_doc_reference([{"doctype": d["reference_doctype"], "docname": d["reference_docname"]} for d in linked], delete=True)


class TestDeletePlan(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def frozen_plan(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		frappe.db.set_value(VERSION, {"planning": plan}, "status", "Frozen")
		return quotation, plan

	def refused(self, plan, message):
		with self.assertRaisesRegex(frappe.ValidationError, message):
			frappe.delete_doc(PLAN, plan)
		self.assertTrue(frappe.db.exists(VERSION, {"planning": plan}))

	def test_a_frozen_plan_is_cancelled_first_and_its_quotation_too(self):
		quotation, plan = self.frozen_plan()
		self.refused(plan, "Cancelled first")
		cancel_plan(plan)
		self.refused(plan, quotation.name)  # the client still has this offer
		quotation.reload()
		quotation.cancel()
		frappe.delete_doc(PLAN, plan)
		self.assertFalse(frappe.db.exists(VERSION, {"planning": plan}))
		frappe.delete_doc("Quotation", quotation.name)
		self.assertFalse(frappe.db.exists("Quotation", quotation.name))

	def test_a_plan_with_a_submitted_order_stays(self):
		quotation, plan = self.frozen_plan()
		order = sales_order_from(quotation)
		order.submit()
		frappe.db.set_value(PLAN, plan, "status", "Cancelled")
		self.refused(plan, order.name)

	def test_a_plan_with_actual_costs_stays(self):
		quotation, plan = self.frozen_plan()
		quotation.reload()
		quotation.cancel()
		cancel_plan(plan)
		frappe.get_doc({"doctype": "Commercial Planner Actual", "planning": plan}).insert(ignore_mandatory=True)
		self.refused(plan, "actual costs")

	def test_a_plan_with_an_open_expense_stays(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		quotation.reload()
		quotation.cancel()
		entry = frappe.get_doc({"doctype": "Journal Entry", "name": frappe.generate_hash(length=10), "docstatus": 0})
		entry.db_insert()
		frappe.get_doc({"doctype": "Commercial Planner Expense", "planning": plan, "journal_entry": entry.name}).db_insert()
		cancel_plan(plan)
		self.refused(plan, entry.name)
		frappe.db.set_value("Journal Entry", entry.name, "docstatus", 2)
		frappe.delete_doc(PLAN, plan)
		self.assertFalse(frappe.db.exists("Commercial Planner Expense", {"planning": plan}))

	def test_a_frozen_version_alone_still_stays(self):
		_quotation, plan = self.frozen_plan()
		version = frappe.db.get_value(VERSION, {"planning": plan}, "name")
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, VERSION, version)

	@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
	def test_a_whole_mistaken_job_can_go(self):
		job.ensure_custom_fields()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		made = job.create_planner(quotation)
		frappe.db.set_value(VERSION, {"planning": made["plan"]}, "status", "Frozen")
		cancel_plan(made["plan"])
		for doctype, name in ((PLAN, made["plan"]), ("Quotation", quotation.name), ("Project", made["project"]), ("CRM Deal", deal.name)):
			frappe.delete_doc(doctype, name)
			self.assertFalse(frappe.db.exists(doctype, name))

	@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
	def test_delete_all_in_crm_clears_a_mistaken_job(self):
		job.ensure_custom_fields()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		made = job.create_planner(quotation)
		frappe.db.set_value(VERSION, {"planning": made["plan"]}, "status", "Frozen")
		delete_all(deal.name)
		self.assertTrue(frappe.db.exists(PLAN, made["plan"]))  # locked and not cancelled
		cancel_plan(made["plan"])
		delete_all(deal.name)
		delete_all(deal.name)  # what the plan held goes the second time
		self.assertFalse(frappe.db.exists(PLAN, made["plan"]))
		self.assertFalse(frappe.db.exists("Project", made["project"]))
		frappe.delete_doc_if_exists("Quotation", quotation.name)  # its deal field is a link only on some sites
		frappe.delete_doc("CRM Deal", deal.name)

	@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
	def test_delete_all_in_crm_leaves_the_plan_of_a_real_job_whole(self):
		job.ensure_custom_fields()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		made = job.create_planner(quotation)
		quotation.reload()
		quotation.submit()
		order = sales_order_from(quotation)
		order.submit()

		def state():
			return (
				frappe.db.get_value(PLAN, made["plan"], ["quotation", "sales_order", "project", "crm_deal"]),
				frappe.db.get_value("CRM Deal", deal.name, "bid_project"),
				frappe.db.get_value("Quotation", quotation.name, "cp_plan"),
				frappe.get_all(VERSION, {"planning": made["plan"]}, ["name", "status"], order_by="name"),
			)

		before = state()
		self.assertTrue(all(before[0]) and all(before[1:]))
		delete_all(deal.name)
		self.assertEqual(state(), before)

	@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
	def test_desk_delete_clears_a_mistaken_job_once_its_plan_is_cancelled(self):
		job.ensure_custom_fields()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		made = job.create_planner(quotation)
		frappe.db.set_value(VERSION, {"planning": made["plan"]}, "status", "Frozen")
		self.assertRaises(frappe.ValidationError, desk_delete, "CRM Deal", deal.name)
		self.assertTrue(frappe.db.exists("Quotation", quotation.name))
		cancel_plan(made["plan"])
		listed = desk_delete("CRM Deal", deal.name)
		self.assertNotIn(VERSION, listed)
		for doctype, name in ((PLAN, made["plan"]), ("Project", made["project"]), ("CRM Deal", deal.name)):
			self.assertFalse(frappe.db.exists(doctype, name))
		self.assertFalse(frappe.db.exists(VERSION, {"planning": made["plan"]}))

	@unittest.skipUnless(frappe.db.exists("DocType", "CRM Deal"), "Frappe CRM is not installed")
	def test_desk_delete_never_takes_what_the_document_belongs_to(self):
		job.ensure_custom_fields()
		deal = move(make_deal(), "Ongoing")
		quotation = deal_quotation(deal, submit=False)
		made = job.create_planner(quotation)
		cancel_plan(made["plan"])  # the bid costing before the quotation is a locked version
		self.assertEqual(desk_delete(PLAN, made["plan"]), set())  # its quotation stays
		self.assertFalse(frappe.db.get_value("Quotation", quotation.name, "cp_plan"))
		self.assertEqual(desk_delete("Project", made["project"]), set())  # and its deal
		self.assertFalse(frappe.db.get_value("CRM Deal", deal.name, "bid_project"))

	def test_a_draft_order_made_by_mistake_can_go_and_the_job_goes_on(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		version = frappe.db.get_value(VERSION, {"planning": plan, "source_name": order.name})
		doc = frappe.get_doc(PLAN, plan)
		doc.sales_order = None
		doc.save()
		self.assertEqual(desk_delete("Sales Order", order.name), set())
		planning_api.get_workspace(plan)
		version_api.delete(version)
		first = frappe.db.get_value(VERSION, {"planning": plan}, "name")
		new = version_api.create(plan, reason="Go on", from_version=first, version_name="Next")["version"]
		self.assertEqual(frappe.db.get_value(VERSION, new, "status"), "Working")

	def test_desk_delete_of_a_draft_version_keeps_the_newer_one(self):
		quotation = submitted_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		a = version_api.create(plan, reason="t", from_version=f"{plan}-V01", version_name="A")["version"]
		b = version_api.create(plan, reason="t", from_version=a, version_name="B")["version"]
		frappe.db.set_value(PLAN, plan, "forecast_version", a)
		self.assertEqual(desk_delete(VERSION, a), set())
		self.assertTrue(frappe.db.exists(VERSION, b))
