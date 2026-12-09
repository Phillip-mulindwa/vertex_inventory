// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Spend by Team and Person"] = {
	filters: [
		{"fieldname": "from_date", "label": __("From"), "fieldtype": "Date", "default": frappe.datetime.add_months(frappe.datetime.get_today(), -6)},
		{"fieldname": "to_date", "label": __("To"), "fieldtype": "Date", "default": frappe.datetime.get_today()},
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
	],
};
