// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Team Kit (team leads; IT and approvers pick any team): one card per member, phones and other kit
// against what their kit says, gaps in red; this week's checks with Verify.

(function () {
	const vi = vertex_inventory.vi;
	const esc = vi.esc;
	const CHECK = "vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check.";

	vertex_inventory.pages.team_kit = function (wrapper) {
		const shell = vi.shell(wrapper, "team-kit", __("Team Kit"), "");
		const $body = shell.$body;
		let team = frappe.utils.get_url_arg("team") || null;
		let d = null;
		const ctx = { can_act: false, refresh: () => load() };
		$body.html(vi.skeleton(4));

		vi.call("team_choices").then((teams) => {
			if (teams.length > 1) {
				shell.$actions.html(`<label class="sr-only" for="vi-team">${__("Team")}</label>
					<select id="vi-team" class="vi-input" style="margin:0;min-width:220px">${teams.map((t) => `<option value="${esc(t.team)}">${esc(t.label)}</option>`).join("")}</select>`);
				team = team || teams[0].team;
				shell.$actions.find("select").val(team).on("change", function () { team = this.value; load(); });
			}
			load();
		});

		function load() {
			return vi.call("vertex_inventory.screens.team_kit", { team }).then((r) => { d = r; render(); },
				() => $body.html(vi.empty(__("This team could not be loaded."))));
		}

		function render() {
			if (!d.team) return $body.html(vi.empty(__("Pick a team.")));
			shell.set_title(d.label || d.team, __("Kit against what each person holds · check of {0}", [moment(d.check_day).format("dddd D MMMM")]));
			const cards = d.members.map((m) => {
				const cats = [...new Set([...Object.keys(m.want), ...Object.keys(m.held)])].sort();
				const chips = cats.map((c) => {
					const want = m.want[c] || 0, held = m.held[c] || 0;
					const short = held < want;
					return `<span class="vi-chip" style="${short ? "background:var(--vi-red-bg);color:var(--vi-red)" : ""}">${esc(c)} <b>${held}${want ? ` ${__("of")} ${want}` : ""}</b></span>`;
				}).join("");
				const gaps = Object.keys(m.gaps).length;
				return `<button type="button" class="vi-person ${gaps ? "alert" : ""}" data-person="${esc(m.user)}">
					<div class="vi-who"><div class="vi-av">${esc(vi.initials(m.name))}</div>
						<div><div class="vi-name">${esc(m.name)}</div><div class="vi-team">${esc(m.kit || __("No kit set"))}</div></div></div>
					<div class="vi-chips">${chips || `<span class="vi-muted">${__("Holds nothing")}</span>`}</div>
					<div class="vi-counts">${esc(vi.plural(m.lines, __("number")))}${gaps ? ` · <span class="bad">${esc(__("short of kit"))}</span>` : ""}</div></button>`;
			}).join("");
			const checks = d.checks.length ? `<ul class="vi-rows">${d.checks.map((c, i) => `<li><span><b>${esc(c.holder_name)}</b></span>
				<span class="vi-actions"><span class="vi-status ${({ Confirmed: "green", "Has issues": "amber", Missed: "red", Pending: "grey", "Submitted late": "amber" })[c.status] || "grey"}">${esc(__(c.status))}</span>
				${c.lead_verified_by ? `<span class="vi-status green">${__("Verified")}</span>` : ""}
				${c.can_verify ? `<button type="button" class="vi-btn pri sm" data-verify="${i}">${__("Verify")}</button>` : ""}</span></li>`).join("")}</ul>` : vi.empty(__("No checks this week yet."));
			$body.html(`<div class="vi-grid">${cards || vi.empty(__("No members."))}</div>
				<h2 class="vi-h">${__("Weekly checks")}</h2><div class="vi-card">${checks}</div>`);
		}

		$body.on("click", "[data-person]", function () { vi.open_person($(this).data("person"), ctx); });
		$body.on("click", "[data-verify]", function () {
			const btn = this;
			btn.disabled = true;
			vi.call(CHECK + "lead_verify", { name: d.checks[$(this).data("verify")].name }).then(() => {
				frappe.show_alert({ message: esc(__("Verified")), indicator: "green" });
				load();
			}, () => (btn.disabled = false));
		});
	};
})();
