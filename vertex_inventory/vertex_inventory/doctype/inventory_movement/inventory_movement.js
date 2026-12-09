// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

const MOVEMENT = "vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement.";

frappe.ui.form.on("Inventory Movement", {
	refresh(frm) {
		const info = frm.doc.__onload || {};
		const call = (method, label) =>
			frappe.call({ method: MOVEMENT + method, args: { movement_name: frm.doc.name } }).then(() => {
				frappe.show_alert({ message: label, indicator: "green" });
				frm.reload_doc();
			});
		if (frm.doc.docstatus === 0 && !frm.is_new() && info.needs_approval) {
			if (!frm.doc.approved_by) {
				frm.add_custom_button(__("Request approval"), () => call("request_approval", __("Approvers notified")));
			}
			if (info.can_approve && !frm.doc.approved_by) {
				frm.add_custom_button(__("Approve"), () => call("approve", __("Approved")));
			}
		}
		if (info.can_acknowledge) {
			frm.add_custom_button(__("Acknowledge receipt"), () => call("acknowledge", __("Acknowledged")));
		}
	},
});
