import frappe

SETTINGS = "Commercial Planner Settings"
COMPANY = "Eternal Media and Communication"
DIVISION = "Studio Division"  # the internal division used by the sourcing tests
SIGNATURE = "Eternal Test Signature"


def ensure_planner_settings():
	"""Cost centers, accounts and items the billing and sourcing tests need. Each one is created only if missing."""
	conf = frappe.get_single(SETTINGS)
	values = {
		"lead_cost_center": existing(conf.lead_cost_center, "Cost Center") or ensure_cost_center("CP Test Lead"),
		"default_service_item": existing(conf.default_service_item, "Item") or ensure_item("CP-TEST-SERVICE"),
		"internal_charge_account": existing(conf.internal_charge_account, "Account") or ensure_account("CP Test Internal Charges", "Expense"),
		"internal_income_account": existing(conf.internal_income_account, "Account") or ensure_account("CP Test Internal Income", "Income"),
	}
	frappe.db.set_single_value(SETTINGS, values)
	ensure_item("CP-TEST-SERVICE-2")  # sourcing needs two non-stock items
	ensure_party_types()
	ensure_supplier(DIVISION)
	ensure_division(DIVISION, "CP Test Studio")
	ensure_signature(SIGNATURE)
	mute_quotation_approval()


def mute_quotation_approval():
	# The live approval workflow emails a print of each quotation, and a site print format can fail there.
	# Inside the test transaction only: the change rolls back after each test.
	frappe.db.set_value("Workflow", "Quotation for Approval 2", "is_active", 0)
	frappe.clear_cache(doctype="Workflow")


def existing(name, doctype):
	# A settings link can point at a record copied from another site; only keep it if it exists here.
	return name if name and frappe.db.exists(doctype, name) else None


def ensure_signature(name):
	# Quotations in the tests link to this signature; a restored production site does not have it.
	if not frappe.db.exists("Signature", name):
		frappe.get_doc({"doctype": "Signature", "signature_name": name}).insert(ignore_permissions=True)


def ensure_division(supplier, cost_center_name):
	# Settles its POs on this cost center. Only the settings row is missing, so nothing else changes.
	conf = frappe.get_single(SETTINGS)
	if any(row.supplier == supplier for row in conf.divisions):
		return
	conf.append("divisions", {"division_name": supplier, "supplier": supplier, "cost_center": ensure_cost_center(cost_center_name)})
	conf.save()


def ensure_party_types():
	# ERPNext's setup normally creates these; a dev site without them rejects every party ledger entry.
	for party_type, account_type in (("Customer", "Receivable"), ("Supplier", "Payable")):
		if not frappe.db.exists("Party Type", party_type):
			frappe.get_doc({"doctype": "Party Type", "party_type": party_type, "account_type": account_type}).insert()


def ensure_supplier(name):
	# An internal division buys from its own supplier record; its PO settles by Journal Entry.
	if not frappe.db.exists("Supplier", name):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": name, "supplier_group": frappe.get_all("Supplier Group", {"is_group": 0}, pluck="name", limit=1)[0]}).insert()
	return name


def ensure_cost_center(name):
	if frappe.db.exists("Cost Center", {"cost_center_name": name, "company": COMPANY}):
		return frappe.db.get_value("Cost Center", {"cost_center_name": name, "company": COMPANY}, "name")
	parent = frappe.get_all("Cost Center", {"company": COMPANY, "is_group": 1}, pluck="name", order_by="lft asc", limit=1)[0]
	return frappe.get_doc(
		{"doctype": "Cost Center", "cost_center_name": name, "company": COMPANY, "parent_cost_center": parent, "is_group": 0}
	).insert().name


def ensure_account(name, root_type):
	full = f"{name} - {frappe.get_cached_value('Company', COMPANY, 'abbr')}"
	if frappe.db.exists("Account", full):
		return full
	parent = frappe.get_all("Account", {"company": COMPANY, "is_group": 1, "root_type": root_type}, pluck="name", order_by="lft asc", limit=1)[0]
	return frappe.get_doc({"doctype": "Account", "account_name": name, "company": COMPANY, "parent_account": parent, "is_group": 0}).insert().name


def ensure_item(code):
	# Items may be named by a series, not the code, so look up by item_code and link the saved name.
	name = frappe.db.get_value("Item", {"item_code": code}, "name")
	if name:
		return name
	doc = frappe.get_doc({
		"doctype": "Item", "item_code": code, "item_name": code, "is_stock_item": 0, "stock_uom": "Nos",
		"item_group": frappe.get_all("Item Group", {"is_group": 0}, pluck="name", limit=1)[0],
	})
	doc.name = doc.item_code = code  # Items may be named by a series; the tests link by code
	doc.flags.name_set = True
	doc.insert()
	return code
