// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Inventory Overview (managers, approvers): totals, value, losses, lines in trouble, teams,
// approvals waiting (with Approve) and links to the reports.

frappe.pages["inventory-overview"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { $root } = ui.page(wrapper, __("Inventory Overview"));
	const REPORTS = ["Who Holds What", "Line Register", "eSIMs by Device", "Kit Gaps", "Losses and Write-offs", "Cost of Ownership",
		"Warranty and Age", "Spend by Month and Category", "Spend by Team and Person", "Repair History",
		"Airtime per Line", "Supplier Totals", "Weekly Accountability", "Item History"];

	const load = () => {
		if (!$root.children().length) $root.html(`<div class="vxi-card vxi-empty">${__("Loading the overview…")}</div>`);
		return ui.call("overview").then(render, () => $root.html(`<div class="vxi-card vxi-empty">${__("The overview could not be loaded.")}</div>`));
	};
	const stat = (label, value) => `<div class="vxi-card"><div class="vxi-muted">${esc(label)}</div><div class="vxi-stat">${esc(value)}</div></div>`;
	const counts = (obj) => ui.list(Object.entries(obj).sort(), ([k, v]) => `<li><span>${ui.pill(k)}</span><b>${v}</b></li>`);

	function render(d) {
		const rates = (d.missing_rates || []).length ? `<div class="vxi-card" style="border-left:4px solid var(--orange-500)">
			<b>${__("Exchange rates missing")}</b>
			${ui.list(d.missing_rates, (r) => `<li><span>${esc(__("{0} for {1}: {2} without a rate", [r.currency, moment(r.month).format("MMMM YYYY"), ui.plural(r.records, __("record"), __("records"))]))}</span>
				<a href="/app/inventory-exchange-rate/new?currency=${encodeURIComponent(r.currency)}&month=${r.month}">${__("Add the rate")}</a></li>`)}</div>` : "";
		const missing = `<div class="vxi-card" style="border-left:4px solid var(--red-500)">
			<h3>${__("Missing right now ({0})", [d.missing.length])}</h3>
			${ui.list(d.missing, (m) => `<li><span>${ui.link(m.item_type, m.name)} ${m.what ? `<span class="vxi-muted">${esc(m.what)}</span>` : ""}
				· ${esc(m.holder_name)}</span><span class="vxi-red">${esc(m.why)}</span></li>`, __("Everything is accounted for."))}</div>`;
		const kit = (p) => (p.phones_kit ? `<span class="${p.phones < p.phones_kit ? "vxi-red" : ""}">${__("{0} of {1}", [p.phones, p.phones_kit])}</span>` : p.phones);
		const people = `<div class="vxi-card"><h3>${__("People")}</h3><div class="vxi-scroll"><table class="vxi-table vxi-people">
			<tr><th>${__("Name")}</th><th>${__("Team")}</th><th>${__("Phones (kit)")}</th><th>${__("Laptops")}</th><th>${__("Other")}</th>
				<th>${__("Lines / blocked / at risk")}</th><th>${__("Lost or written off")}</th><th>${__("Last weekly check")}</th><th>${__("Missing")}</th></tr>
			${d.people.map((p, i) => `<tr data-person="${i}" style="cursor:pointer"><td><b>${esc(p.name)}</b></td><td>${esc(p.team || "")}</td>
				<td>${kit(p)}</td><td>${p.laptops}</td><td>${p.other}</td>
				<td>${p.lines} / <span class="${p.blocked ? "vxi-red" : ""}">${p.blocked}</span> / <span class="${p.at_risk ? "vxi-red" : ""}">${p.at_risk}</span></td>
				<td>${p.lost}</td><td>${p.check ? `${ui.pill(p.check)} <span class="vxi-muted">${esc(frappe.datetime.str_to_user(p.check_week))}</span>` : `<span class="vxi-muted">${__("None yet")}</span>`}</td>
				<td class="vxi-red">${esc(p.missing.join(", "))}</td></tr>`).join("") || `<tr><td colspan="9" class="vxi-empty">${__("Nobody holds anything yet.")}</td></tr>`}
		</table></div></div>`;
		$root.html(`${missing}${rates}${people}
			<div class="vxi-cols">
				${stat(__("Active assets value (UGX)"), format_number(d.active_value_ugx, null, 0))}
				${stat(__("Lost this month"), d.lost_this_month)}
				${stat(__("Retired / written off this month"), `${d.retired_this_month} / ${d.written_off_this_month}`)}
				${stat(__("Lines blocked / at risk"), `${d.lines_blocked} / ${d.lines_at_risk}`)}
			</div>
			<div class="vxi-grid">
				<div>
					<div class="vxi-card"><h3>${__("Teams")}</h3><div class="vxi-scroll"><table class="vxi-table">
						<tr><th>${__("Team")}</th><th>${__("Assets")}</th><th>${__("Lines")}</th><th>${__("Blocked / at risk")}</th><th>${__("Checks done / missed")}</th></tr>
						${d.teams.map((t) => `<tr><td><a href="/app/team-kit?team=${encodeURIComponent(t.team)}">${esc(t.label)}</a></td><td>${t.assets}</td>
							<td>${t.lines}</td><td>${t.blocked}</td><td>${t.checks_done} / ${t.checks_missed} <span class="vxi-muted">of ${t.checks_total}</span></td></tr>`).join("")}
					</table></div></div>
					<div class="vxi-card"><h3>${__("By category")}</h3><div class="vxi-scroll"><table class="vxi-table">
						<tr><th>${__("Category")}</th><th>${__("Total")}</th><th>${__("In store")}</th><th>${__("Issued")}</th></tr>
						${d.by_category.map((c) => `<tr><td>${esc(c.category)}</td><td>${c.total}</td><td>${c.in_store}</td><td>${c.issued}</td></tr>`).join("")}
					</table></div></div>
					<div class="vxi-card"><h3>${__("Waiting for approval")}</h3>
						${ui.list(d.approvals, (a, i) => `<li>${ui.approval_html(a)}
							${a.can_approve ? `<button class="vxi-btn primary" data-approve="${i}">${__("Approve")}</button>` : `<span class="vxi-muted">${__("Another approver")}</span>`}</li>`,
							__("Nothing waiting."))}</div>
				</div>
				<div>
					<div class="vxi-card"><h3>${__("Assets by status")}</h3>${counts(d.assets)}</div>
					<div class="vxi-card"><h3>${__("Lines by status")}</h3>${counts(d.lines)}</div>
					<div class="vxi-card"><h3>${__("Reports")}</h3>${ui.list(REPORTS, (r) => `<li><a href="/app/query-report/${encodeURIComponent(r)}">${esc(__(r))}</a></li>`)}</div>
				</div>
			</div>`);
		$root.off("click").on("click", "[data-person]", function () {
			const p = d.people[$(this).data("person")];
			ui.call("person_items", { user: p.user }).then((r) => {
				const d2 = new frappe.ui.Dialog({ title: __("{0}: {1}", [r.name, ui.items(r.items.length)]), size: "large" });
				d2.$body.addClass("vxi").html(ui.list(r.items, (it) => `<li><span>${ui.link(it.item_type, it.name)} <span class="vxi-muted">${esc(it.what)}</span>
					${it.missing ? `<span class="vxi-red">· ${esc(it.missing)}</span>` : ""}</span>${ui.pill(it.status)}</li>`, __("Holds nothing.")));
				d2.show();
			});
		}).on("click", "[data-approve]", function () {
			const a = d.approvals[$(this).data("approve")];
			vertex_inventory.ui.approve(a).then(load);
		});
	}
	load();
};
