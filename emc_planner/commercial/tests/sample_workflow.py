"""Dev sample: one job run end to end (quotation, planner, RFQ, bids, Sales Order, POs, division settlement).

Dev sites only. Each run creates a new sample. Run with:
    bin/pilot -b emc-dev frappe --site division.localhost execute emc_planner.commercial.tests.sample_workflow.create
"""

import frappe
from frappe import _
from frappe.utils import add_days, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.tests.erp_mapping import make_sales_order
from emc_planner.commercial.services import sourcing
from emc_planner.commercial.tests.test_finance import cost_lines, latest_version, make_supplier

VENDOR = "CP Sample Vendor"
DIVISION = "Studio Division"  # internal: its PO settles by Journal Entry


def service_items(count):
	items = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0}, pluck="name", limit=count)
	if len(items) < count:
		frappe.throw(_("Need {0} non-stock items for the sample").format(count))
	return items


def sample_quotation(items):
	"""A client quotation for an LED stage: two lines the planner will cost."""
	conf = frappe.get_single(sourcing.SETTINGS)
	company = frappe.db.get_value("Cost Center", conf.lead_cost_center, "company")
	return frappe.get_doc({
		"doctype": "Quotation", "print_signature": "Eternal Test Signature", "currency": "ETB", "quotation_to": "Customer", "party_name": frappe.get_all("Customer", pluck="name", limit=1)[0],
		"company": company, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
		"items": [{"item_code": code, "quantity": qty, "rate": rate} for code, qty, rate in zip(items, (1, 2), (1000, 500))],
	}).insert()


def create():
	items = service_items(2)
	vendor = make_supplier(VENDOR)

	# 1. the quotation and its plan
	quotation = sample_quotation(items)
	plan = planning_api.open_for("Quotation", quotation.name)
	version = latest_version(plan)
	first, second = cost_lines(version)

	# 2. RFQ to the vendor and the internal division, for both lines
	rfq = sourcing.send_rfq(version, [first.row_key, second.row_key], [vendor, DIVISION], "Sample job: LED stage and rigging")
	rfq_item = {row.row_key: row.rfq_item for row in cost_lines(version)}

	# 3. bids: the vendor quotes line 1, the division quotes line 2; Pull prices each line from its bid
	vendor_bid = sourcing.enter_bid(version, rfq, vendor, {rfq_item[first.row_key]: 620}, submit=1)
	division_bid = sourcing.enter_bid(version, rfq, DIVISION, {rfq_item[second.row_key]: 380}, submit=1)
	sourcing.pull_quotes(version)

	# 4. the client accepts: submitting the quotation locks the plan as Round 1
	quotation.submit()

	# 5. Sales Order: POs are raised per supplier as drafts
	order = make_sales_order(quotation.name)
	order.delivery_date = add_days(nowdate(), 10)
	for row in order.items:
		row.delivery_date = order.delivery_date
	order.insert()
	order.submit()

	# 6. the vendor PO is submitted; the division PO is submitted and settled by Journal Entry
	pos = {row.supplier: row.purchase_order for row in cost_lines(latest_version(plan))}
	for po in pos.values():
		frappe.get_doc("Purchase Order", po).submit()
	settled = sourcing.settle_internal(latest_version(plan))

	frappe.db.commit()
	return {
		"plan": plan,
		"quotation": quotation.name,
		"sales_order": order.name,
		"rfq": rfq,
		"vendor_bid": vendor_bid,
		"division_bid": division_bid,
		"purchase_orders": pos,
		"settled": settled["settled"],
	}
