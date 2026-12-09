import frappe
from frappe.model.mapper import get_mapped_doc


def make_sales_order(quotation_name):
	"""Map a submitted Quotation to a draft Sales Order.

	ERPNext 16 no longer ships this helper, so the tests keep their own copy.
	"""
	order = get_mapped_doc(
		"Quotation",
		quotation_name,
		{
			"Quotation": {
				"doctype": "Sales Order",
				"field_map": {"name": "quotation"},
				"validation": {"docstatus": ["=", 1]},
			},
			"Quotation Item": {
				"doctype": "Sales Order Item",
				"field_map": {"name": "quotation_item", "parent": "prevdoc_docname"},
				"add_if_empty": True,
			},
		},
	)
	# The mapper skips the party, so copy it over as ERPNext's own helper did.
	quotation = frappe.get_doc("Quotation", quotation_name)
	order.customer = quotation.party_name
	return order
