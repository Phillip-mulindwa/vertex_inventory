// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.ui.form.on("Equipment Purchase", {
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frappe.user.has_role(["Inventory Clerk", "Inventory Manager"])) {
			frm.add_custom_button(__("Print labels for this purchase"), () =>
				vertex_inventory.labels.open({ purchase: frm.doc.name }));
		}
		if (frm.doc.docstatus !== 0 || frm.is_new() || frm.doc.approved_by) return;
		const call = (method, label) =>
			frappe
				.call({ method: "vertex_inventory.approval." + method, args: { doctype: frm.doctype, name: frm.doc.name } })
				.then(() => {
					frappe.show_alert({ message: label, indicator: "green" });
					frm.reload_doc();
				});
		frm.add_custom_button(__("Request approval"), () => call("request_approval", __("Approvers notified")));
		if (frappe.user.has_role("Inventory Approver") || frappe.user.has_role("Inventory Manager")) {
			frm.add_custom_button(__("Approve"), () => call("approve", __("Approved")));
		}
	},
});
