import frappe
from erpnext.accounts.utils import get_fiscal_year
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.services import budget, billing_terms, closing, finance, sourcing, workspace
from emc_planner.commercial.tests import test_sourcing
from emc_planner.commercial.tests.planner_setup import ensure_planner_settings
from emc_planner.commercial.tests.test_billing_terms import ensure_template, quotation_in_lead_company
from emc_planner.commercial.tests.test_finance import cost_lines, latest_version
from emc_planner.commercial.tests.test_sourcing import DIVISION, PLAN


class TestOrderToInvoice(IntegrationTestCase):
	"""What a won Quotation hands on: its sections to the Sales Order, the order's taxes to each term's invoice."""

	won_with_suppliers = test_sourcing.TestSourcing.won_with_suppliers
	sourced_quotation = test_sourcing.TestSourcing.sourced_quotation

	def setUp(self):
		test_sourcing.TestSourcing.setUp(self)
		ensure_planner_settings()

	def draft_quotation(self):
		draft = frappe.copy_doc(quotation_in_lead_company())
		for row in [draft, *draft.get_all_children()]:
			row.docstatus = 0  # copy_doc keeps it in tests
		return draft

	def order(self, quotation, taxes=(), terms=True):
		from erpnext.selling.doctype.quotation.quotation import make_sales_order

		order = make_sales_order(quotation.name)
		if terms:
			order.payment_terms_template = ensure_template()
		order.set("taxes", list(taxes))
		order.delivery_date = add_days(nowdate(), 10)
		for item in order.items:
			item.delivery_date = order.delivery_date
		return order.insert()

	def tax(self, order_company, **values):
		# one account for each kind of tax: ERPNext keeps tax rates by account
		kind = {"root_type": "Expense"} if values.get("charge_type") == "Actual" else {"account_type": "Tax", "root_type": "Liability", "balance_must_be": ["!=", "Debit"]}
		account = frappe.db.get_value("Account", {"company": order_company, "is_group": 0, "disabled": 0, **kind})
		return {"charge_type": "On Net Total", "account_head": account, "description": "VAT", "rate": 15, **values}

	def first_invoice(self, *taxes):
		quotation = quotation_in_lead_company()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = self.order(quotation, [self.tax(quotation.company, **tax) for tax in taxes])
		order.submit()
		status = billing_terms.status(frappe.get_doc(PLAN, plan))
		return plan, order, frappe.get_doc("Sales Invoice", status["terms"][0]["sales_invoice"])

	def test_a_won_job_takes_work_before_its_delivery_date(self):
		from emc_planner.planner import requests

		plan, order, _invoice = self.first_invoice()
		project = frappe.db.get_value(PLAN, plan, "project")
		frappe.get_doc({"doctype": "Task", "subject": "Visit the venue", "project": project, "exp_start_date": add_days(order.delivery_date, -8), "exp_end_date": add_days(order.delivery_date, -7)}).insert()
		# the warehouse and the budget still go by the delivery date
		self.assertEqual(requests.header(project)["start_date"], frappe.utils.getdate(order.delivery_date))
		year = get_fiscal_year(order.delivery_date, company=order.company)[0]
		self.assertEqual(budget.fiscal_years(frappe.get_doc(PLAN, plan)), (year, year))

	def test_a_quotation_does_not_end_its_project(self):
		from emc_planner.commercial.services import job

		quotation = self.draft_quotation().insert()
		project = job.create_planner(quotation)["project"]
		self.assertIsNone(frappe.db.get_value("Project", project, "expected_end_date"))  # the event is after valid_till

	def test_vat_in_a_term_is_not_income(self):
		plan, order, invoice = self.first_invoice({})
		self.assertEqual(flt(invoice.grand_total, 2), flt(order.grand_total * 0.3, 2))
		self.assertAlmostEqual(invoice.net_total, order.net_total * 0.3, places=1)
		self.assertAlmostEqual(invoice.total_taxes_and_charges, order.total_taxes_and_charges * 0.3, places=1)
		billing_terms.approve_invoice(plan, invoice.name)
		order.reload()
		self.assertEqual(flt(closing.to_invoice(order), 2), flt(order.base_grand_total * 0.7, 2))  # what is left counts VAT too
		self.assertAlmostEqual(finance.billing(frappe.get_doc(PLAN, plan))["billed"], order.net_total * 0.3, places=1)

	def test_an_order_is_billed_by_its_terms_or_its_lines_never_both(self):
		plan, order, first = self.first_invoice()  # the first term, 30%, is a draft
		self.assertRaises(frappe.ValidationError, finance.draft_sales_invoice, plan, order.name)
		frappe.delete_doc("Sales Invoice", first.name)
		lines = frappe.get_doc("Sales Invoice", finance.draft_sales_invoice(plan, order.name))
		self.assertAlmostEqual(lines.net_total, order.net_total, places=1)
		self.assertEqual(billing_terms.invoice_due(plan), [])  # the daily job leaves the term out, without an error

	def test_lines_and_terms_may_share_an_order_within_its_total(self):
		plan, order, first = self.first_invoice()
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		rest = make_sales_invoice(order.name)
		for item in rest.items:
			item.rate = item.price_list_rate = item.rate * 0.7
		rest.insert()
		self.assertAlmostEqual(rest.net_total + first.net_total, order.net_total, places=0)

	def test_vendor_and_purchase_items_reach_the_cost_plan(self):
		from emc_planner.commercial.services import job

		quotation = self.draft_quotation().insert()
		made = job.create_planner(quotation)
		version = latest_version(made["plan"])
		code = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0, "name": ["not in", [row.item_code for row in quotation.items]]}, pluck="name", limit=1)[0]
		for item, qty, sourcing_type in ((code, 2, "Vendor"), (code, 3, "Vendor"), ("Red carpet", 1, "Purchase"), ("Own cable", 9, "Internal")):
			line = frappe.get_doc({"doctype": "EMC Planner List Line", "project": made["project"], "item": item, "qty": qty, "unit": "pcs", "sourcing": sourcing_type})
			line.db_insert()  # the request side only: list pages have their own tests
		asked = {row.key: (row.qty, row.sourcing) for row in sourcing.get_sourcing(version)["requested"]}
		self.assertEqual(asked, {code: (5, "Vendor"), "Red carpet": (1, "Purchase")})
		parent = next(row.row_key for row in frappe.get_doc("Commercial Planner Version", version).items if row.row_type == "Category")
		sourcing.add_requested(version, [code], parent)
		added = next(row for row in cost_lines(version) if row.item_code == code)
		self.assertEqual((added.parent_key, added.qty, added.pricing_basis, flt(added.unit_cost)), (parent, 5, "Requirement", 0))
		self.assertEqual([row.key for row in sourcing.get_sourcing(version)["requested"]], ["Red carpet"])
		self.assertRaises(frappe.ValidationError, sourcing.add_requested, version, [code], parent)

	def test_finance_approves_a_purchase_order_of_this_job(self):
		plan, _order, version = self.won_with_suppliers((self.supplier, DIVISION))
		mine = cost_lines(version)[0].purchase_order
		self.assertTrue(all(po.can_approve for po in finance.purchasing(frappe.get_doc(PLAN, plan))))  # a division's order too
		other, _other_order, _other_version = self.won_with_suppliers((self.supplier, self.supplier))
		self.assertRaises(frappe.ValidationError, finance.approve_purchase_order, other, mine)
		frappe.db.set_value("Commercial Planner Version", version, {"is_revision": 1, "revision_status": "Draft"})
		self.assertRaises(frappe.ValidationError, finance.approve_purchase_order, plan, mine)
		frappe.db.set_value("Commercial Planner Version", version, "revision_status", "Approved")
		finance.approve_purchase_order(plan, mine)
		self.assertEqual(frappe.db.get_value("Purchase Order", mine, "docstatus"), 1)
		self.assertRaises(frappe.ValidationError, finance.approve_purchase_order, plan, mine)

	def test_job_margin_compares_the_plan_with_the_result(self):
		from emc_planner.commercial_planner.report.job_margin import job_margin

		plan, order, invoice = self.first_invoice()
		billing_terms.approve_invoice(plan, invoice.name)
		frappe.db.set_value(PLAN, plan, "actual_cost", invoice.base_net_total / 4)
		found = lambda **filters: [row for row in job_margin.execute(filters)[1] if row["plan"] == plan]
		row = found()[0]
		self.assertAlmostEqual(row["price"], order.base_net_total, places=1)
		self.assertAlmostEqual(row["actual_margin"], 75, places=1)
		self.assertAlmostEqual(row["difference"], 75 - row["planned_margin"], places=1)
		self.assertEqual(found(closed_only=1), [])  # it still runs
		self.assertEqual(found(from_date=add_days(order.transaction_date, 1)), [])

	def test_both_planners_show_one_job_name(self):
		from emc_planner.commercial.services import version as version_service

		draft = self.draft_quotation()
		field = "custom_title" if draft.meta.has_field("custom_title") else "title"
		draft.set(field, "Partners conference")
		draft.insert()
		plan = planning_api.open_for("Quotation", draft.name)
		draft.reload()
		draft.submit()
		self.order(draft).submit()
		doc = frappe.get_doc(PLAN, plan)
		name = f"Partners conference - {draft.customer_name}"
		self.assertEqual((doc.title, frappe.db.get_value("Project", doc.project, "project_name")), (name, name))
		self.assertEqual(version_service.new_project_name(plan, draft, draft.customer_name), f"{name} - {draft.name}")  # the next job of that name
		frappe.db.set_value("Project", doc.project, "project_name", "Renamed job")
		self.assertEqual(workspace.plan_header(doc)["title"], "Renamed job")

	def test_a_fixed_charge_is_shared_over_the_terms(self):
		_plan, order, invoice = self.first_invoice({}, {"charge_type": "Actual", "rate": 0, "tax_amount": 100, "description": "Delivery"})
		self.assertEqual(flt(invoice.grand_total, 2), flt(order.grand_total * 0.3, 2))
		self.assertAlmostEqual(invoice.net_total, order.net_total * 0.3, places=1)

	def test_sections_reach_the_sales_order_and_the_agreed_budget(self):
		if not frappe.get_meta("Quotation Item").has_field("is_section"):
			self.skipTest("the site has no section rows")
		draft = self.draft_quotation()
		first, second = draft.items
		alternative = frappe.copy_doc(first)
		alternative.is_alternative = 1
		section = lambda title: draft.append("items", {"is_section": 1, "section_title": title, "item_name": title, "description": title})
		draft.items = [section("Stage"), first, section("Options"), alternative, section("Guests"), second, section("Empty")]
		for index, item in enumerate(draft.items, start=1):
			item.idx = index
		draft.insert()
		plan = planning_api.open_for("Quotation", draft.name)
		draft.reload()  # opening the plan linked it to the Quotation
		draft.submit()
		order = self.order(draft)
		self.assertEqual([item.section_title or item.item_code for item in order.items], ["Stage", first.item_code, "Guests", second.item_code])
		self.assertEqual(order.grand_total, draft.grand_total)
		order.submit()
		self.assertEqual(sorted(workspace.get_workspace(plan, [latest_version(plan)])["sections"].values()), ["Guests", "Stage"])
		self.assertEqual(len(cost_lines(latest_version(plan))), 2)

	def test_division_work_is_settled_or_billed_never_both(self):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

		plan, _order, version = self.won_with_suppliers((DIVISION, DIVISION))
		po = frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order)
		po.submit()
		self.assertTrue(finance.purchasing(frappe.get_doc(PLAN, plan))[0].division)
		self.assertRaises(frappe.ValidationError, finance.draft_purchase_invoice, plan, po.name)
		self.assertRaises(frappe.ValidationError, finance.draft_advance, plan, po.name)
		bill = make_purchase_invoice(po.name)  # made in Desk all the same
		bill.bill_no = "test"
		bill.insert().submit()
		self.assertRaises(frappe.ValidationError, sourcing.settle_internal, version)
		bill.cancel()
		self.assertEqual(len(sourcing.settle_internal(version)["settled"]), 1)

	def quotation_with_terms(self, edit=None):
		draft = self.draft_quotation()
		draft.payment_schedule = []
		draft.payment_terms_template = ensure_template()
		draft.insert()
		if edit:
			edit(draft.payment_schedule)
			draft.save()
		draft.submit()
		return draft

	def test_the_quotations_payment_terms_reach_the_sales_order(self):
		frappe.db.set_single_value("Accounts Settings", "automatically_fetch_payment_terms", 0)
		order = self.order(self.quotation_with_terms(), terms=False)
		self.assertEqual(order.payment_terms_template, ensure_template())
		self.assertEqual([(flt(row.invoice_portion), str(row.due_date)) for row in order.payment_schedule],
			[(30, nowdate()), (40, add_days(nowdate(), 20)), (30, add_days(nowdate(), 40))])
		self.assertEqual(flt(sum(row.payment_amount for row in order.payment_schedule), 2), flt(order.grand_total, 2))

	def test_terms_changed_by_hand_are_left_to_the_user(self):
		def edit(rows):
			rows[0].invoice_portion, rows[1].invoice_portion = 50, 20

		frappe.db.set_single_value("Accounts Settings", "automatically_fetch_payment_terms", 0)
		order = self.order(self.quotation_with_terms(edit), terms=False)
		self.assertFalse(order.payment_terms_template)
		self.assertEqual(len(order.payment_schedule), 1)
