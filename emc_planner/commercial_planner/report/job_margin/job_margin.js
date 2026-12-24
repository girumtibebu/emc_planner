frappe.query_reports["Job Margin"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
		{ fieldname: "from_date", label: __("Ordered from"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("Ordered to"), fieldtype: "Date" },
		// a job that still runs has costs and invoices to come, so its margin says little
		{ fieldname: "closed_only", label: __("Closed jobs only"), fieldtype: "Check", default: 1 },
	],
};
