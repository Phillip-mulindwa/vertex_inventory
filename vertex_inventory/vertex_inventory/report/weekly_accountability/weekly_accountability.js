// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Weekly Accountability"] = {
	filters: [
		{"fieldname": "weeks", "label": __("Weeks back"), "fieldtype": "Int", "default": 8},
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
	],
};
