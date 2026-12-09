// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Team Kit (team leads): one row per member, kit against what they hold, gaps highlighted; the
// team's weekly checks with Verify. Staff and approvers may pick any team.

frappe.pages["team-kit"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { page, $root } = ui.page(wrapper, __("Team Kit"));
	const CHECK = "vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check.";
	let team = frappe.utils.get_url_arg("team") || null;
	const picker = page.add_field({ fieldname: "team", fieldtype: "Link", options: "Team", label: __("Team"), only_select: 1,
		change: () => { team = picker.get_value() || null; load(); } });
	picker.$wrapper.toggle(frappe.user.has_role(["Inventory Manager", "Inventory Clerk", "Inventory Approver"]));

	const load = () => ui.call("team_kit", { team }).then(render);

	function render(d) {
		if (!d.team) return $root.html(`<div class="vxi-card vxi-empty">${__("Pick a team.")}</div>`);
		page.set_title(d.label || d.team);
		const cats = [...new Set(d.members.flatMap((m) => Object.keys(m.want).concat(Object.keys(m.held))))].sort();
		const rows = d.members.map((m) => `<tr><td><b>${esc(m.name)}</b><div class="vxi-muted">${esc(m.kit || __("No kit set"))}</div></td>
			${cats.map((c) => {
				const want = m.want[c] || 0, held = m.held[c] || 0;
				return `<td class="${held < want ? "gap" : ""}">${held}${want ? ` / ${want}` : ""}</td>`;
			}).join("")}<td>${m.lines}</td></tr>`).join("");
		const checks = ui.list(d.checks, (c, i) => `<li><span>${esc(c.holder_name)} ${ui.pill(c.status)}
			${c.lead_verified_by ? `<span class="vxi-pill green">${__("Verified")}</span>` : ""}</span>
			<span>${ui.link("Weekly Check", c.name, __("Open"))}
			${c.can_verify ? `<button class="vxi-btn primary" data-verify="${i}">${__("Verify")}</button>` : ""}</span></li>`,
			__("No checks this week yet."));
		$root.html(`
			<div class="vxi-card"><h3>${__("Kit")} <span class="vxi-muted">${__("held / kit; orange = short")}</span></h3>
				<div class="vxi-scroll"><table class="vxi-table"><tr><th>${__("Member")}</th>${cats.map((c) => `<th>${esc(c)}</th>`).join("")}<th>${__("Lines")}</th></tr>
				${rows || `<tr><td class="vxi-empty">${__("No members.")}</td></tr>`}</table></div></div>
			<div class="vxi-card"><h3>${__("Weekly checks")} · ${__("Check of {0}", [moment(d.check_day).format("ddd D MMM")])}</h3>${checks}</div>`);
		$root.off("click").on("click", "[data-verify]", function () {
			const btn = this;
			btn.disabled = true;
			ui.call(CHECK + "lead_verify", { name: d.checks[$(this).data("verify")].name }).then(() => {
				ui.toast(__("Verified."));
				load();
			}, () => (btn.disabled = false));
		});
	}
	load();
};
