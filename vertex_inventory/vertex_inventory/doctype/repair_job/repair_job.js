// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

const REPAIR = "vertex_inventory.vertex_inventory.doctype.repair_job.repair_job.";

frappe.ui.form.on("Repair Job", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (!frm.doc.send_movement) {
			frm.add_custom_button(__("Send to repairer"), () =>
				frappe.call({ method: REPAIR + "send", args: { job_name: frm.doc.name } }).then(() => frm.reload_doc())
			);
		} else if (!frm.doc.returned_on) {
			frm.add_custom_button(__("Mark returned"), () =>
				frappe.prompt(
					[
						{ fieldname: "outcome", fieldtype: "Select", label: __("Outcome"), options: "Fixed\nNot fixable", reqd: 1 },
						{ fieldname: "cost", fieldtype: "Currency", label: __("Cost"), default: 0 },
						{ fieldname: "to_location", fieldtype: "Link", options: "Inventory Location", label: __("Back to"),
							depends_on: "eval:doc.outcome=='Fixed'" },
					],
					(v) =>
						frappe
							.call({ method: REPAIR + "mark_returned", args: { job_name: frm.doc.name, ...v } })
							.then(() => frm.reload_doc()),
					__("Mark returned")
				)
			);
		}
	},
});
