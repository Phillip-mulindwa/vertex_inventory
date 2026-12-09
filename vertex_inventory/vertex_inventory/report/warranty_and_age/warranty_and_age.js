// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Warranty and Age"] = {
	filters: [
		{"fieldname": "days", "label": __("Warranty ends within (days)"), "fieldtype": "Int", "default": 60},
		{"fieldname": "category", "label": __("Category"), "fieldtype": "Link", "options": "Inventory Category"},
	],
};
