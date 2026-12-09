// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["Line Register"] = {
	filters: [
		{"fieldname": "team", "label": __("Team"), "fieldtype": "Link", "options": "Team"},
		{"fieldname": "status", "label": __("Status"), "fieldtype": "Select", "options": "\nActive\nOff\nAt risk\nDisconnected\nBlocked\nLost\nRetired"},
		{"fieldname": "activated_using", "label": __("Activated using (person)"), "fieldtype": "Data"},
		{"fieldname": "registered_under", "label": __("Registered under"), "fieldtype": "Data"},
		{"fieldname": "sim_type", "label": __("SIM type"), "fieldtype": "Select", "options": "\nPhysical SIM\neSIM"},
	],
};
