// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Who Holds What"] = {
	filters: [
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
		{"fieldname": "holder", "label": __("Holder"), "fieldtype": "Link", "options": "User"},
		{"fieldname": "item_type", "label": __("Item type"), "fieldtype": "Select", "options": "\nInventory Asset\nPhone Line"},
	],
};
