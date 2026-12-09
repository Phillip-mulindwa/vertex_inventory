// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Item History"] = {
	filters: [
		{"fieldname": "item_type", "label": __("Item type"), "fieldtype": "Select", "options": "Inventory Asset\nPhone Line\nBulk Item", "reqd": 1, "default": "Inventory Asset"},
		{"fieldname": "item", "label": __("Item"), "fieldtype": "Dynamic Link", "options": "item_type", "reqd": 1},
	],
};
