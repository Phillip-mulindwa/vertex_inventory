// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Inventory Overview (managers, approvers): company gadgets per category, what is missing right
// now, gadgets by team, blocks per team, people, how complete the records are and the reports.
// Every count opens what it counts. Approvers see everything and change nothing.

(function () {
	const vi = vertex_inventory.vi;
	const esc = vi.esc;
	const REPORTS = ["Who Holds What", "Line Register", "eSIMs by Device", "Kit Gaps", "Losses and Write-offs", "Cost of Ownership",
		"Warranty and Age", "Spend by Month and Category", "Spend by Team and Person", "Repair History", "Airtime per Line",
		"Supplier Totals", "Weekly Accountability", "Item History"];

	vertex_inventory.pages.overview = function (wrapper) {
		const shell = vi.shell(wrapper, "inventory-overview", __("Overview"), __("Company gadgets, what is missing, and who has what"));
		const $body = shell.$body;
		let data = null;
		let category = null;
		const ctx = { can_act: false, refresh: () => load() };
		vi.wire($body, ctx);
		$body.html(vi.skeleton(6));

		function load() {
			return vi.call("vertex_inventory.insights.overview_page").then((d) => {
				data = d;
				ctx.can_act = d.can_act;
				render();
			}, () => $body.html(vi.empty(__("The overview could not be loaded."))));
		}

		const tile = (t) => {
			const pct = (n) => (t.total ? (100 * n) / t.total : 0);
			return `<button type="button" class="vi-tile" data-cat="${esc(t.category)}" aria-pressed="${category === t.category}">
				<span class="lbl">${esc(t.category)}</span><span class="big vi-n">${t.total}</span>
				<span class="vi-split" aria-hidden="true"><i class="p" style="width:${pct(t.with_people)}%"></i><i class="s" style="width:${pct(t.store)}%"></i><i class="m" style="width:${pct(t.missing)}%"></i></span>
				<span class="vi-tile-legend"><span><b>${t.with_people}</b> ${__("with people")}</span><span><b>${t.store}</b> ${__("office / store")}</span>
				<span class="${t.missing ? "m" : ""}"><b>${t.missing}</b> ${__("missing")}</span></span></button>`;
		};

		function render() {
			const d = data;
			const tiles = d.tiles.categories.filter((t) => t.total).map(tile).join("") +
				`<a class="vi-tile byod" href="/app/query-report/eSIMs by Device?personal_only=1"><span class="lbl">${__("Personal phones holding company eSIMs")}</span>
					<span class="big vi-n">${d.tiles.personal_phones_with_esims}</span><span class="vi-tile-legend">${__("Not company gadgets. Move the eSIMs before someone leaves.")}</span></a>`;
			const missing_count = d.missing.reduce((n, g) => n + g.items.length, 0);
			const missing = d.missing.length
				? d.missing.map((g) => `<div class="vi-mgroup"><div class="who">${g.person ? `<a href="#" data-person="${esc(g.person)}">${esc(g.name)}</a>` : esc(g.name)}</div>
					<ul>${g.items.map((m) => `<li class="${["takeout", "repair", "missed"].includes(m.kind) ? "amber" : ""}">${esc(m.text)}</li>`).join("")}</ul></div>`).join("")
				: vi.empty(__("Everything is accounted for."), true);
			const rates = (d.missing_rates || []).map((r) => `<div class="vi-warn">${esc(__("{0} spending in {1} has no exchange rate.", [r.currency, moment(r.month).format("MMMM YYYY")]))}
				<a href="/app/inventory-exchange-rate/new?currency=${encodeURIComponent(r.currency)}&month=${r.month}">${__("Add the rate")}</a></div>`).join("");
			$body.html(`
				${rates}
				<h2 class="vi-h" style="margin-top:0">${__("Company gadgets")}</h2>
				<div class="vi-tiles">${tiles}</div>

				<h2 class="vi-h">${__("Missing right now")}<small>${esc(missing_count ? vi.plural(missing_count, __("item")) : "")}</small></h2>
				<div class="vi-card vi-missing vi-missing-card ${missing_count ? "" : "ok"}">${missing}</div>

				<h2 class="vi-h">${__("Gadgets by team")}${category ? `<small>${esc(__("showing {0}", [category]))} · <a href="#" data-cat-clear>${__("show all")}</a></small>` : ""}</h2>
				<div class="vi-card">${teams_html()}</div>

				<h2 class="vi-h">${__("Blocked numbers")}<small>${esc(__("{0} against {1}", [d.blocks.this_month, d.blocks.last_month]))}</small></h2>
				<div class="vi-two">${blocks_html()}</div>

				<h2 class="vi-h">${__("People")}</h2>
				${d.people.length ? `<div class="vi-grid">${d.people.map(vi.person_card).join("")}</div>` : vi.empty(__("Nobody holds anything yet."))}

				<h2 class="vi-h">${__("Records")}</h2>
				${vi.quality_html(d.quality, d.can_act)}

				${d.approvals && d.approvals.length ? `<h2 class="vi-h">${__("Waiting for approval")}</h2><div class="vi-card"><ul class="vi-rows">${d.approvals.map((a, i) =>
					`<li>${vertex_inventory.ui.approval_html(a)}${a.can_approve ? `<button type="button" class="vi-btn pri sm" data-approve="${i}">${__("Approve")}</button>` : ""}</li>`).join("")}</ul></div>` : ""}

				<h2 class="vi-h">${__("Reports")}</h2>
				<div class="vi-chips">${REPORTS.map((r) => `<a class="vi-chip" href="/app/query-report/${encodeURIComponent(r)}">${esc(__(r))}</a>`).join("")}</div>`);
		}

		function teams_html() {
			const groups = data.teams.map((g) => {
				const rows = g.rows.map((r) => ({ ...r, items: category ? r.items.filter((it) => it.category === category) : r.items })).filter((r) => r.items.length);
				if (!rows.length) return "";
				return `<section class="vi-teamgroup"><header><h3>${esc(g.label)}</h3><span class="vi-muted vi-small">${esc(g.summary)}</span></header>
					${rows.map((r) => `<details><summary><span>${r.user ? `<b>${esc(r.name)}</b>` : esc(r.name)}</span>
						<span class="vi-chips">${(category ? [vi.plural(r.items.length, category.toLowerCase().replace(/s$/, ""))] : r.chips).map((c) => `<span class="vi-chip">${esc(c)}</span>`).join("")}</span></summary>
						<div class="items">${r.items.map((it) => `<div><span><b>${esc(it.title)}</b>${it.model && it.model !== it.title ? ` <span class="vi-muted">${esc(it.model)}</span>` : ""}</span>
							<span class="vi-muted">${esc([__(it.condition || ""), it.status !== "Issued" ? __(it.status) : "", it.note].filter(Boolean).join(" · "))}</span></div>`).join("")}</div></details>`).join("")}
				</section>`;
			}).join("");
			return groups || vi.empty(__("No gadgets here."));
		}

		function blocks_html() {
			const b = data.blocks;
			const max = Math.max(1, ...b.teams.map((t) => Math.max(t.this_month, t.last_month)));
			const bars = b.teams.length ? `<div class="vi-bars">${b.teams.map((t) => `<div class="vi-bar-row"><span><b>${esc(t.label)}</b><div class="vi-small vi-muted">${esc(vi.plural(t.lines, __("number")))}</div></span>
				<span class="vi-bar" role="img" aria-label="${esc(__("{0}: {1} this month, {2} last month", [t.label, t.this_month, t.last_month]))}">
					<i style="width:${(100 * t.this_month) / max}%"></i><i class="last" style="width:${(100 * t.last_month) / max}%"></i></span>
				<span class="vi-n"><b>${t.this_month}</b> <span class="vi-muted">/ ${t.last_month}</span></span></div>`).join("")}</div>
				<div class="vi-small vi-muted" style="margin-top:10px">${esc(__("Dark: {0} · light: {1}", [b.this_month, b.last_month]))}</div>` : vi.empty(__("No numbers blocked in the last two months."), true);
			const latest = b.latest.length ? `<ul class="vi-rows">${b.latest.map((x) => `<li><span><b class="vi-n">${esc(x.number)}</b> <span class="vi-muted">${esc(x.person)}</span>
				<div class="vi-small">${esc(x.reason)}</div></span><span class="vi-muted vi-small">${esc(x.day)}</span></li>`).join("")}</ul>` : vi.empty(__("None."));
			return `<div class="vi-card"><h3 style="margin-bottom:12px">${__("Per team")}</h3>${bars}</div><div class="vi-card"><h3 style="margin-bottom:6px">${__("Latest blocks")}</h3>${latest}</div>`;
		}

		$body.on("click", "[data-cat]", function () {
			const c = $(this).data("cat");
			category = category === c ? null : c;
			render();
			$body.find(".vi-teamgroup").first()[0]?.scrollIntoView({ behavior: "smooth", block: "start" });
		});
		$body.on("click", "[data-cat-clear]", (e) => { e.preventDefault(); category = null; render(); });
		$body.on("click", "[data-person]", function (e) { e.preventDefault(); vi.open_person($(this).data("person"), ctx); });
		$body.on("click", "[data-fix]", function () { vi.fix_gap(data.quality.gaps[$(this).data("fix")], ctx); });
		$body.on("click", "[data-approve]", function () { vertex_inventory.ui.approve(data.approvals[$(this).data("approve")]).then(load); });
		load();
	};
})();
