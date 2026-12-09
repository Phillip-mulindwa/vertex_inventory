// Shared helpers for the inventory Desk pages (IT Desk, My Items, Team Kit, Overview, Approvals).
frappe.provide("vertex_inventory.ui");

(function (ui) {
	const S = "vertex_inventory.screens.";
	ui.esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	ui.call = (method, args = {}) =>
		frappe.call({ method: method.includes(".") ? method : S + method, args, freeze: false }).then((r) => r && r.message);
	ui.toast = (message, ok = true) => frappe.show_alert({ message: ui.esc(message), indicator: ok ? "green" : "orange" }, 5);
	ui.page = (wrapper, title) => {
		const page = frappe.ui.make_app_page({ parent: wrapper, title, single_column: true });
		const $root = $('<div class="vxi"></div>').appendTo(page.main);
		return { page, $root };
	};
	ui.link = (doctype, name, label) =>
		`<a href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${ui.esc(label || name)}</a>`;
	const COLOURS = { Issued: "green", Active: "green", "In store": "", Confirmed: "green", "Needs check": "orange",
		"In repair": "orange", "At risk": "orange", Blocked: "red", Pending: "orange", "Has issues": "orange",
		Missed: "red", "Lost or stolen": "red", Lost: "red", Retired: "", Off: "", "Submitted late": "orange" };
	ui.pill = (status) => `<span class="vxi-pill ${COLOURS[status] || ""}">${ui.esc(__(status))}</span>`;
	ui.when = (dt) => (dt ? frappe.datetime.comment_when(dt) : "");
	ui.list = (rows, render, empty) =>
		rows && rows.length ? `<ul class="vxi-list">${rows.map(render).join("")}</ul>` : `<div class="vxi-empty">${ui.esc(empty || __("Nothing here."))}</div>`;

	// a QR on our labels holds the asset URL: take the last part of it
	ui.code_from_scan = (text) => {
		text = (text || "").trim();
		const m = text.match(/\/(?:app\/inventory-asset|inventory-asset)\/([^/?#]+)/i);
		return m ? decodeURIComponent(m[1]) : text;
	};
	ui.camera = (on_code) => {
		if (!frappe.ui.Scanner) return ui.toast(__("Camera scanning is not available here."), false);
		new frappe.ui.Scanner({ dialog: true, multiple: false, on_scan: (r) => on_code(ui.code_from_scan(r.decodedText)) });
	};

	// one dialog per movement: the server says what to ask
	ui.action_dialog = (card, action, done) => {
		const d = new frappe.ui.Dialog({
			title: `${__(action.type)} · ${card.name}`,
			fields: [
				...(action.description ? [{ fieldtype: "HTML", options: `<p class="vxi-muted">${ui.esc(__(action.description))}</p>` }] : []),
				...action.fields,
				...(action.approval ? [{ fieldtype: "HTML", options: `<p class="vxi-muted">${__("This needs an approver: it is saved as a draft and sent for approval.")}</p>` }] : []),
			],
			primary_action_label: action.approval ? __("Send for approval") : __("Confirm"),
			primary_action(values) {
				d.disable_primary_action();
				ui.call("act", { movement_type: action.type, item_type: card.item_type, item: card.name, values })
					.then((r) => {
						d.hide();
						ui.toast(r.docstatus ? __("{0} done ({1}).", [__(action.type), r.movement]) : __("{0} sent for approval.", [r.movement]));
						done && done(r);
					})
					.finally(() => d.enable_primary_action());
			},
		});
		d.show();
	};
})(vertex_inventory.ui);

vertex_inventory.ui.approve = (row) =>
	new Promise((resolve) => {
		frappe.confirm(__("Approve {0}?", [frappe.utils.escape_html(row.label)]), () =>
			vertex_inventory.ui.call("vertex_inventory.approval.approve", { doctype: row.doctype, name: row.name }).then(() => {
				vertex_inventory.ui.toast(__("Approved. The creator can now submit it."));
				resolve();
			}));
	});

frappe.provide("vertex_inventory.labels");
vertex_inventory.labels.open = (args) => {
	const query = new URLSearchParams(args).toString();
	window.open(`/api/method/vertex_inventory.labels.label_sheet?${query}`, "_blank");
};
