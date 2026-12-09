// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.ui.form.on("Inventory Asset", {
	onload(frm) {
		if (frm.is_new()) {
			frappe.db.get_single_value("Inventory Settings", "default_currency").then((c) => {
				if (c) frm.set_value("currency", c);
			});
		}
	},
});
