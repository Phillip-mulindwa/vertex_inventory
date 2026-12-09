// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Cost of Ownership"] = {
	filters: [
		{"fieldname": "category", "label": __("Category"), "fieldtype": "Link", "options": "Inventory Category"},
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
	],
};
