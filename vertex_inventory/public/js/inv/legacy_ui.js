// Shared helpers for the inventory Desk pages (IT Desk, My Items, Team Kit, Overview, Approvals).
frappe.provide("vertex_inventory.ui");

(function (ui) {
	const S = "vertex_inventory.screens.";
	ui.esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	// frappe.call returns a jQuery deferred (no .finally): wrap it in a real Promise. A server error
	// rejects with a "shown" error (frappe has already shown the message), so callers can re-enable
	// their buttons; unhandled ones are silenced below instead of filling the console.
	const SHOWN = "vxi-shown";
	ui.call = (method, args = {}, opts = {}) =>
		new Promise((resolve, reject) => {
			frappe.call({ method: method.includes(".") ? method : S + method, args, freeze: !!opts.freeze,
				freeze_message: opts.freeze_message }).then(
				(r) => resolve(r && r.message),
				(xhr) => reject(Object.assign(new Error(SHOWN), { xhr, [SHOWN]: true })));
		});
	window.addEventListener("unhandledrejection", (e) => e.reason && e.reason[SHOWN] && e.preventDefault());

	// Every action dialog: Confirm is disabled while sending; success closes it and runs done();
	// an error leaves it open with Confirm enabled again.
	ui.dialog = ({ title, fields, label, send, done, size }) => {
		const d = new frappe.ui.Dialog({
			title, size, fields,
			primary_action_label: label || __("Confirm"),
			primary_action(values) {
				d.disable_primary_action();
				Promise.resolve()
					.then(() => send(values, d))
					.then((r) => {
						if (r === false) return d.enable_primary_action(); // the sender kept the dialog open
						d.hide();
						done && done(r);
					})
					.catch(() => d.enable_primary_action());
			},
		});
		d.show();
		return d;
	};
	ui.plural = (n, one, many) => (Number(n) === 1 ? __("1 {0}", [one]) : __("{0} {1}", [n, many]));
	ui.items = (n) => ui.plural(n, __("item"), __("items"));
	ui.datetime = (dt) => (dt ? frappe.datetime.str_to_user(dt) : "");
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
	// plain text (comment_when returns HTML, which showed up raw once escaped): "10-12-2026 14:05 · 2 hours ago"
	ui.when = (dt) => (dt ? `${frappe.datetime.str_to_user(dt)} · ${frappe.datetime.prettyDate(dt)}` : "");
	// one approval (or approved draft): items with tag, label, make/model and holder, the reason, who and when
	ui.approval_html = (a) => {
		const items = (a.items || []).map((it) => `<div>${ui.esc(it.tag)}${it.label ? ` <b>${ui.esc(it.label)}</b>` : ""}
			${it.what ? ` · ${ui.esc(it.what)}` : ""}${it.holder ? ` · <span class="vxi-muted">${__("held by {0}", [ui.esc(it.holder)])}</span>` : ""}</div>`).join("");
		return `<div style="flex:1;min-width:0">
			<div>${ui.link(a.doctype, a.name, `${a.label} · ${a.name}`)}</div>
			${items ? `<div class="vxi-small">${items}</div>` : ""}
			${a.reason ? `<div class="vxi-small">${__("Reason")}: ${ui.esc(a.reason)}</div>` : ""}
			<div class="vxi-muted vxi-small">${__("Created by {0}", [ui.esc(a.owner_name || a.owner)])} · ${ui.esc(ui.when(a.created))}
				${a.approved_by ? ` · ${__("approved by {0}", [ui.esc(a.approved_by)])} ${ui.esc(ui.when(a.approved_at))}` : ""}</div></div>`;
	};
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
	const values_to_person = (r) => !!r.movement;
	ui.action_dialog = (card, action, done) =>
		ui.dialog({
			title: `${action.label || __(action.type)} · ${card.label || card.name}`,
			fields: [
				...(action.description ? [{ fieldtype: "HTML", options: `<p class="vxi-muted">${ui.esc(__(action.description))}</p>` }] : []),
				...(action.warning ? [{ fieldtype: "HTML", options: `<p class="text-warning">${ui.esc(action.warning)}</p>` }] : []),
				...action.fields,
				...(action.approval ? [{ fieldtype: "HTML", options: `<p class="vxi-muted">${__("This needs an approver: it is saved as a draft and sent for approval.")}</p>` }] : []),
			],
			label: action.approval ? __("Send for approval") : __(action.label || "Confirm"),
			send: (values) => ui.call("act", { movement_type: action.type, item_type: card.item_type, item: card.name, values }),
			done: (r) => {
				ui.toast(r.docstatus ? __("{0} done ({1}).", [__(action.type), r.movement]) : __("{0} sent for approval.", [r.movement]));
				// a handover to a person: offer the printable slip
				if (r.docstatus && ["Issue", "Transfer"].includes(action.type) && values_to_person(r)) vertex_inventory.vi.offer_slip(r.movement);
				done && done(r);
			},
		});
})(vertex_inventory.ui);

vertex_inventory.ui.approve = (row) =>
	new Promise((resolve) => {
		frappe.confirm(__("Approve {0}?", [frappe.utils.escape_html(row.label)]), () =>
			vertex_inventory.ui.call("vertex_inventory.approval.approve", { doctype: row.doctype, name: row.name }).then(() => {
				vertex_inventory.ui.toast(__("Approved. The creator can now submit it."));
				resolve();
			}, () => resolve()));
	});

frappe.provide("vertex_inventory.labels");
vertex_inventory.labels.open = (args) => {
	const query = new URLSearchParams(args).toString();
	window.open(`/api/method/vertex_inventory.labels.label_sheet?${query}`, "_blank");
};
