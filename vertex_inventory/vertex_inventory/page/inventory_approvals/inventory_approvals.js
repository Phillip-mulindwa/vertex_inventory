// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Approvals: drafts that need an approver, each with Approve (the creator's own only for Managers).

frappe.pages["inventory-approvals"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { $root } = ui.page(wrapper, __("Approvals"));
	const load = () => ui.call("approvals").then((rows) => {
		$root.html(`<div class="vxi-card">${ui.list(rows, (a, i) => `<li><span>${ui.link(a.doctype, a.name, a.label)}
			<span class="vxi-muted">${esc(a.owner)} · ${esc(ui.when(a.created))}</span></span>
			${a.can_approve ? `<button class="vxi-btn primary" data-approve="${i}">${__("Approve")}</button>`
				: `<span class="vxi-muted">${__("You created this: another approver approves it.")}</span>`}</li>`,
			__("Nothing is waiting for approval."))}</div>`);
		$root.off("click").on("click", "[data-approve]", function () {
			ui.approve(rows[$(this).data("approve")]).then(load);
		});
	});
	load();
};
