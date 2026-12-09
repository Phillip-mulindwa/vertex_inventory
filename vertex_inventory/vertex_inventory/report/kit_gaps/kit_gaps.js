// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Kit Gaps"] = {
	filters: [
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
	],
};
