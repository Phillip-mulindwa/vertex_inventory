// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.query_reports["eSIMs by Device"] = {
	filters: [{ fieldname: "personal_only", label: __("Personal (BYOD) phones only"), fieldtype: "Check" }],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		return data && data.personal && column.fieldname === "device" ? `<b class="text-warning">${value}</b>` : value;
	},
};
